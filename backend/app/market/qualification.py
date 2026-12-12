"""合格判定：三关（选品准入 → 素材合格 → 上架合规）由后端确定性计算。

原则：
- 真实的字段（价格、标题、图片）就真算；
- 没采集的字段（月销、评分）标 `pending`，不假装通过；
- 成本/毛利用假设的采购价与重量，检查项里明确写「假设」；
- 判定结论落 `candidate_decision` 表，可人工撤销。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from ..db import get_conn
from ..pricing.landed_cost import estimate
from ..pricing.profile import load_profile
from .candidates import (
    count_forbidden,
    get_candidate,
    load_candidates,
    median_price,
    price_band,
    to_frontend,
)

# 选品阶段的采购/重量假设：只用于「能不能做」的初筛，不替代供应商报价
SUPPLY_RATIO_OF_PRICE = 0.35
DEFAULT_WEIGHT_G = {"家居收纳": 1500, "家居家具": 4000}
DEFAULT_VOLUME_CM3 = {"家居收纳": 12000, "家居家具": 30000}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _check(name: str, req: str, actual: str, status: str, source: str) -> dict[str, Any]:
    return {"name": name, "req": req, "actual": str(actual), "status": status, "source": source}


def _stage_status(checks: list[dict[str, Any]]) -> str:
    if any(check["status"] == "fail" for check in checks):
        return "fail"
    if any(check["status"] == "pending" for check in checks):
        return "pending"
    return "pass"


def _price_band_status(band: str) -> str:
    if band == "合适":
        return "pass"
    if band in {"中低", "中高"}:
        return "pending"
    return "fail"


def _margin_probe(item: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    """按「采购=售价 35%」的假设跑一遍成本引擎，返回毛利率和拆解。"""

    price = float(item["price_thb"])
    profile = load_profile("TH", "tiktok_shop")
    supply_cny = price / profile.fx_local_per_cny * SUPPLY_RATIO_OF_PRICE
    category = str(item.get("category") or "家居收纳")
    breakdown = estimate(
        profile,
        product_cost_cny=supply_cny,
        weight_g=float(DEFAULT_WEIGHT_G.get(category, 2000)),
        volume_cm3=float(DEFAULT_VOLUME_CM3.get(category, 15000)),
        selling_price_local=price,
    )
    return breakdown.margin, breakdown.as_dict()


# ---------- 主线联动：候选 → 任务 → 素材库 / Listing 草稿 ----------

NEED_LABEL = {
    "need_hero": "主图",
    "need_scene": "场景图",
    "need_spec": "卖点图",
    "need_detail": "细节图",
    "need_video": "短视频",
}


def task_for_candidate(candidate_id: str) -> dict[str, Any] | None:
    """反查候选对应的任务；一个候选可能建过多次任务，取最近一次。"""

    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT id, status, current_node, created_at
            FROM listing_task
            WHERE json_extract(candidate_json, '$.id') = ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (str(candidate_id),),
        ).fetchone()
    return dict(row) if row else None


def _material_checks_from_task(task_id: str) -> list[dict[str, Any]] | None:
    """素材关：读任务的素材 need 与人工确认结论；没有 need 时返回 None 走兜底。"""

    with get_conn() as conn:
        needs = conn.execute(
            "SELECT need_id FROM material_need WHERE task_id = ? ORDER BY need_id",
            (task_id,),
        ).fetchall()
        if not needs:
            return None
        reviews = {
            str(row["need_id"]): str(row["status"])
            for row in conn.execute(
                "SELECT need_id, status FROM material_review WHERE task_id = ?",
                (task_id,),
            )
        }
    checks: list[dict[str, Any]] = []
    source = f"素材库 · {task_id}"
    for row in needs[:8]:
        need_id = str(row["need_id"])
        label = NEED_LABEL.get(need_id, need_id)
        status = reviews.get(need_id)
        if status == "APPROVED":
            checks.append(_check(label, "已确认合格", "已在素材库确认", "pass", source))
        elif status == "REJECTED":
            checks.append(_check(label, "已确认合格", "已驳回，需重新匹配", "fail", source))
        else:
            checks.append(_check(label, "已确认合格", "待人工确认", "pending", source))
    return checks


def _listing_checks_from_task(
    task_id: str,
    margin: float,
    margin_status: str,
) -> list[dict[str, Any]] | None:
    """上架关：读任务最新 Listing 草稿；没有草稿时返回 None 走兜底。"""

    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT draft_json, content_revision
            FROM listing_draft
            WHERE task_id = ?
            ORDER BY content_revision DESC
            LIMIT 1
            """,
            (task_id,),
        ).fetchone()
    if not row:
        return None
    try:
        draft = json.loads(row["draft_json"] or "{}")
    except json.JSONDecodeError:
        return None
    if not draft:
        return None

    title = str(draft.get("title") or "")
    bullets = [str(item) for item in draft.get("bullet_points") or []]
    search_terms = str(draft.get("search_terms") or "")
    forbidden = count_forbidden(" ".join([title, *bullets, search_terms]))
    search_bytes = len(search_terms.encode("utf-8"))
    lint_errors = sorted(
        {
            str(issue.get("code"))
            for issue in draft.get("lint_issues") or []
            if str(issue.get("level")) == "ERROR"
        }
    )
    source = f"Listing 草稿 r{row['content_revision']} · {task_id}"

    return [
        _check("标题长度", "≤ 200 字符", f"{len(title)} 字符", "pass" if len(title) <= 200 else "fail", source),
        _check("五点数量", "固定 5 条", f"{len(bullets)} 条", "pass" if len(bullets) == 5 else "fail", source),
        _check("Search Terms", "≤ 250 字节", f"{search_bytes} 字节", "pass" if search_bytes <= 250 else "fail", source),
        _check(
            "禁用词",
            "0 命中",
            f"命中 {forbidden} 个" if forbidden else "未命中",
            "fail" if forbidden else "pass",
            source,
        ),
        _check(
            "Lint 结果",
            "无 ERROR",
            "、".join(lint_errors) if lint_errors else "无 ERROR",
            "fail" if lint_errors else "pass",
            source,
        ),
        _check("类目认证", "必需认证已提交", "未核实", "pending", "认证清单"),
        _check(
            "毛利（假设）",
            "≥ 15%",
            f"{margin:.1%}（采购=售价 {SUPPLY_RATIO_OF_PRICE:.0%} 假设）",
            margin_status,
            "成本引擎 + 假设",
        ),
    ]


def build_qualification(candidate_id: str) -> dict[str, Any] | None:
    item = get_candidate(candidate_id)
    if not item:
        return None
    product = to_frontend(item)
    all_rows = load_candidates()
    median = median_price(all_rows)
    price = float(item["price_thb"])
    band = price_band(price)
    margin, breakdown = _margin_probe(item)

    # 01 选品准入
    price_ratio = price / median if median else 1.0
    selection_checks = [
        _check("价格带", "450–800 THB", f"{price:,.0f} THB（{band}）", _price_band_status(band), "Priceza/市场画像"),
        _check(
            "同类中位价",
            "0.4–2.5 倍中位价",
            f"{price_ratio:.2f} 倍（中位 {median:,.0f} THB）",
            "pass" if 0.4 <= price_ratio <= 2.5 else "pending",
            "Priceza 候选池",
        ),
        _check(
            "品牌词/IP",
            "无品牌词",
            f"命中 {item['brand_word_hit']}" if item.get("brand_word_hit") else "未命中",
            "fail" if item.get("brand_word_hit") else "pass",
            "标题扫描",
        ),
        _check("月销", "≥ 300 件/月", "未采集", "pending", "待接数据源"),
        _check("评分", "≥ 4.5", "未采集", "pending", "待接数据源"),
    ]

    # 02 素材合格：有候选任务就读任务的素材确认结论，没有才回落成「未制作」
    material_checks = [
        _check("主图", "≥1200×1200，白底", "已采集商品图" if item.get("image") else "未采集", "pass" if item.get("image") else "pending", "Priceza 图片"),
        _check("场景图", "生活场景，无水印", "未制作", "pending", "素材库"),
        _check("卖点图", "3 个核心卖点", "未制作", "pending", "素材库"),
        _check("A+ 图", "≥3 个模块", "未制作", "pending", "素材库"),
        _check("短视频", "1080×1920，有字幕", "未制作", "pending", "素材库"),
    ]
    task = task_for_candidate(item["id"])
    material_from_task = _material_checks_from_task(task["id"]) if task else None
    if material_from_task:
        material_checks = material_from_task

    # 03 上架合规
    title_len = len(str(item["title"]))
    forbidden = int(product["forbidden_hits"])
    if margin >= 0.15:
        margin_status = "pass"
    elif margin >= 0.05:
        margin_status = "pending"
    else:
        margin_status = "fail"
    listing_checks = [
        _check("标题长度", "≤ 200 字符", f"{title_len} 字符", "pass" if title_len <= 200 else "fail", "规则库"),
        _check("五点数量", "固定 5 条", "未生成 Listing", "pending", "Listing 创作"),
        _check("Search Terms", "≤ 250 字节", "未生成 Listing", "pending", "Listing 创作"),
        _check("禁用词", "0 命中", f"命中 {forbidden} 个" if forbidden else "未命中", "fail" if forbidden else "pass", "规则库"),
        _check("类目认证", "必需认证已提交", "未核实", "pending", "认证清单"),
        _check(
            "毛利（假设）",
            "≥ 15%",
            f"{margin:.1%}（采购=售价 {SUPPLY_RATIO_OF_PRICE:.0%} 假设）",
            margin_status,
            "成本引擎 + 假设",
        ),
    ]
    listing_from_task = _listing_checks_from_task(task["id"], margin, margin_status) if task else None
    if listing_from_task:
        listing_checks = listing_from_task

    stages = [
        {
            "key": "selection",
            "index": "01",
            "name": "选品准入",
            "desc": "价格带、同类中位价、品牌词与市场表现",
            "source": "候选池",
            "checks": selection_checks,
        },
        {
            "key": "material",
            "index": "02",
            "name": "素材合格",
            "desc": "Listing 素材完整度与规范",
            "source": f"任务 {task['id']}" if material_from_task else "素材库（该候选还没有任务）",
            "checks": material_checks,
        },
        {
            "key": "listing",
            "index": "03",
            "name": "上架合规",
            "desc": "标题、五点、Search Terms、认证与毛利",
            "source": f"任务 {task['id']}" if listing_from_task else "Listing 创作（该候选还没有草稿）",
            "checks": listing_checks,
        },
    ]
    for stage in stages:
        stage["status"] = _stage_status(stage["checks"])

    fail_count = sum(1 for stage in stages for check in stage["checks"] if check["status"] == "fail")
    pending_count = sum(1 for stage in stages for check in stage["checks"] if check["status"] == "pending")
    total = sum(len(stage["checks"]) for stage in stages)
    passed = sum(1 for stage in stages for check in stage["checks"] if check["status"] == "pass")
    overall = "fail" if fail_count else ("pending" if pending_count else "pass")

    return {
        "candidate_id": item["id"],
        "product": product,
        "stages": stages,
        "overall": overall,
        "score": round(passed / total * 100) if total else 0,
        "decision": get_decision(item["id"]),
        "task": {
            "id": task["id"],
            "status": task["status"],
            "current_node": task["current_node"],
        } if task else None,
        "pendingCount": pending_count,
        "failCount": fail_count,
        "generated_at": _now(),
        "assumptions": [
            f"采购价 = 售价 × {SUPPLY_RATIO_OF_PRICE:.0%}",
            f"重量 = {DEFAULT_WEIGHT_G.get(str(item.get('category')), 2000)} g（按类目假设）",
            "月销/评分未采集，标 pending 而不是通过",
        ],
        "economics": {
            "margin": round(margin, 4),
            "break_even_local": round(breakdown["break_even_local"], 2) if breakdown.get("break_even_local") else None,
            "total_cost_local": breakdown["total_cost_local"],
            "currency": breakdown["currency"],
        },
    }


def build_scorecard(candidate_id: str) -> dict[str, Any] | None:
    """七维选品评分卡：有数据的维度真算，没采集的维度标 pending。"""

    item = get_candidate(candidate_id)
    if not item:
        return None
    product = to_frontend(item)
    price = float(item["price_thb"])
    band = price_band(price)
    margin, _ = _margin_probe(item)
    sales = item.get("monthly_sales")
    reviews = item.get("review_count")
    if reviews is None:
        reviews = item.get("reviews")
    brand_hit = item.get("brand_word_hit")
    forbidden = int(product.get("forbidden_hits") or 0)

    dimensions: list[dict[str, Any]] = []

    def add(
        key: str,
        name: str,
        weight: float,
        status: str,
        score: float | None,
        value: str,
        source: str,
        note: str = "",
    ) -> None:
        dimensions.append(
            {
                "key": key,
                "name": name,
                "weight": weight,
                "status": status,
                "score": None if score is None else round(score, 1),
                "value": value,
                "source": source,
                "note": note,
            }
        )

    if sales is None:
        add("market_size", "市场容量", 0.20, "pending", None, "未采集", "待接销量数据", "知虾类目采集后可用")
    else:
        sales_value = int(float(sales))
        if sales_value >= 1000:
            add("market_size", "市场容量", 0.20, "pass", 90, f"{sales_value:,} 件/月", "知虾 Shopee")
        elif sales_value >= 300:
            add("market_size", "市场容量", 0.20, "pass", 75, f"{sales_value:,} 件/月", "知虾 Shopee")
        elif sales_value >= 100:
            add("market_size", "市场容量", 0.20, "pending", 60, f"{sales_value:,} 件/月", "知虾 Shopee", "低于 300 件/月门槛")
        else:
            add("market_size", "市场容量", 0.20, "fail", 40, f"{sales_value:,} 件/月", "知虾 Shopee")

    add("growth", "增长趋势", 0.10, "pending", None, "未采集", "待接趋势数据", "需要 30/90 天销量或热搜词趋势")

    if reviews is None:
        add("competition", "竞争度", 0.15, "pending", None, "未采集", "待接评论数据", "评论门槛未采集")
    else:
        review_count = int(float(reviews))
        if review_count <= 500:
            add("competition", "竞争度", 0.15, "pass", 85, f"{review_count:,} 条评论", "知虾 Shopee", "评论门槛低")
        elif review_count <= 2000:
            add("competition", "竞争度", 0.15, "pass", 65, f"{review_count:,} 条评论", "知虾 Shopee", "中等竞争")
        elif review_count <= 5000:
            add("competition", "竞争度", 0.15, "pending", 45, f"{review_count:,} 条评论", "知虾 Shopee", "竞争偏高")
        else:
            add("competition", "竞争度", 0.15, "fail", 30, f"{review_count:,} 条评论", "知虾 Shopee", "头部评论门槛过高")

    if band == "合适":
        add("price_band", "价格带", 0.15, "pass", 90, f"{price:,.0f} THB（{band}）", "价格带画像")
    elif band in {"中低", "中高"}:
        add("price_band", "价格带", 0.15, "pending", 70, f"{price:,.0f} THB（{band}）", "价格带画像", "接近目标带边缘")
    else:
        add("price_band", "价格带", 0.15, "fail", 40, f"{price:,.0f} THB（{band}）", "价格带画像", "目标带 450–800 THB")

    if price < 100:
        add("margin", "毛利空间", 0.25, "fail", 20, "成本倒挂（售价过低）", "成本引擎", "售价低于履约成本，需重新选品")
    elif margin >= 0.30:
        add("margin", "毛利空间", 0.25, "pass", 90, f"{margin:.1%}", "成本引擎", "采购=售价 35% 假设")
    elif margin >= 0.20:
        add("margin", "毛利空间", 0.25, "pass", 75, f"{margin:.1%}", "成本引擎", "采购=售价 35% 假设")
    elif margin >= 0.15:
        add("margin", "毛利空间", 0.25, "pass", 60, f"{margin:.1%}", "成本引擎", "采购=售价 35% 假设")
    elif margin >= 0.05:
        add("margin", "毛利空间", 0.25, "pending", 45, f"{margin:.1%}", "成本引擎", "需要真实采购价复核")
    else:
        add("margin", "毛利空间", 0.25, "fail", 30, f"{margin:.1%}", "成本引擎", "低于 5% 毛利")

    add("supply", "供应链", 0.10, "pending", None, "未询价 / 未打样", "供应商模块", "需要至少 3 家报价和样品结论")

    if brand_hit or forbidden:
        add("compliance", "合规 / IP", 0.05, "fail", 25, f"品牌词 {brand_hit or '—'} / 禁词 {forbidden}", "标题扫描", "需要改标题或换品")
    else:
        add("compliance", "合规 / IP", 0.05, "pass", 85, "未命中品牌词与禁词", "标题扫描")

    available = [dim for dim in dimensions if dim["score"] is not None]
    total_weight = sum(float(dim["weight"]) for dim in available) or 1.0
    weighted = round(sum(float(dim["score"]) * float(dim["weight"]) for dim in available) / total_weight, 1)
    pending_count = sum(1 for dim in dimensions if dim["status"] == "pending")
    hard_fail = any(
        dim["status"] == "fail" and dim["key"] in {"price_band", "margin", "compliance"}
        for dim in dimensions
    )
    if hard_fail:
        action = "NO_GO"
    elif pending_count >= 3:
        action = "WATCH"
    elif weighted >= 78:
        action = "GO"
    elif weighted >= 60:
        action = "WATCH"
    else:
        action = "NO_GO"

    return {
        "candidate_id": item["id"],
        "product": product,
        "dimensions": dimensions,
        "weighted_score": weighted,
        "available_weight": round(total_weight, 2),
        "pending_count": pending_count,
        "action": action,
        "action_label": {"GO": "建议进入打样", "WATCH": "观察 / 补数据", "NO_GO": "不建议"}[action],
        "generated_at": _now(),
    }


def get_decision(candidate_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT candidate_id, decision, reason, operator, decided_at "
            "FROM candidate_decision WHERE candidate_id = ?",
            (str(candidate_id),),
        ).fetchone()
    return dict(row) if row else None


def save_decision(candidate_id: str, decision: str, reason: str, operator: str = "operator") -> dict[str, Any]:
    if decision not in {"approved", "rejected"}:
        raise ValueError("decision 只能是 approved / rejected")
    decided_at = _now()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO candidate_decision (candidate_id, decision, reason, operator, decided_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(candidate_id) DO UPDATE SET
                decision = excluded.decision,
                reason = excluded.reason,
                operator = excluded.operator,
                decided_at = excluded.decided_at
            """,
            (str(candidate_id), decision, reason, operator, decided_at),
        )
    return {"candidate_id": candidate_id, "decision": decision, "reason": reason, "operator": operator, "decided_at": decided_at}


def delete_decision(candidate_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute("DELETE FROM candidate_decision WHERE candidate_id = ?", (str(candidate_id),))
    return {"candidate_id": candidate_id, "deleted": True}


# ---------- 准入队列：跨端共享，替代浏览器 localStorage ----------


def list_queue() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT q.candidate_id, q.source, q.queued_by, q.queued_at,
                   d.decision, d.reason, d.operator, d.decided_at
            FROM candidate_queue q
            LEFT JOIN candidate_decision d ON d.candidate_id = q.candidate_id
            ORDER BY q.queued_at DESC, q.candidate_id
            """
        ).fetchall()
    return [dict(row) for row in rows]


def enqueue(
    candidate_ids: list[str],
    source: str = "选品池",
    operator: str = "operator",
) -> dict[str, Any]:
    added = 0
    skipped: list[str] = []
    missing: list[str] = []
    queued_at = _now()
    with get_conn() as conn:
        for candidate_id in candidate_ids:
            if not get_candidate(candidate_id):
                missing.append(str(candidate_id))
                continue
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO candidate_queue (candidate_id, source, queued_by, queued_at)
                VALUES (?, ?, ?, ?)
                """,
                (str(candidate_id), source, operator, queued_at),
            )
            if cursor.rowcount:
                added += 1
            else:
                skipped.append(str(candidate_id))
    return {"added": added, "skipped": skipped, "missing": missing, "total": len(list_queue())}


def dequeue(candidate_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute("DELETE FROM candidate_queue WHERE candidate_id = ?", (str(candidate_id),))
    return {"candidate_id": candidate_id, "deleted": True}


def attach_links(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """给候选列表补判定 / 队列 / 任务状态，让选品页和判定页读同一份事实。"""

    ids = [str(item.get("id")) for item in products if item.get("id")]
    if not ids:
        return products
    decisions: dict[str, dict[str, Any]] = {}
    queued: set[str] = set()
    tasks: dict[str, dict[str, Any]] = {}
    with get_conn() as conn:
        for start in range(0, len(ids), 400):
            chunk = ids[start:start + 400]
            marks = ",".join("?" * len(chunk))
            for row in conn.execute(
                f"SELECT candidate_id, decision, reason FROM candidate_decision WHERE candidate_id IN ({marks})",
                chunk,
            ):
                decisions[str(row["candidate_id"])] = dict(row)
            for row in conn.execute(
                f"SELECT candidate_id FROM candidate_queue WHERE candidate_id IN ({marks})",
                chunk,
            ):
                queued.add(str(row["candidate_id"]))
            for row in conn.execute(
                f"""
                SELECT json_extract(candidate_json, '$.id') AS cid, id, status, current_node
                FROM listing_task
                WHERE json_extract(candidate_json, '$.id') IN ({marks})
                ORDER BY created_at DESC
                """,
                chunk,
            ):
                tasks.setdefault(
                    str(row["cid"]),
                    {"id": row["id"], "status": row["status"], "current_node": row["current_node"]},
                )
    for product in products:
        key = str(product.get("id"))
        decision = decisions.get(key)
        task = tasks.get(key)
        product["decision_status"] = decision["decision"] if decision else None
        product["decision_reason"] = decision["reason"] if decision else ""
        product["queued"] = key in queued
        product["task_id"] = task["id"] if task else None
        product["task_status"] = task["status"] if task else None
    return products
