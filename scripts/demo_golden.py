"""黄金演示任务：一条命令把完整链路跑到 COMPLETED，并打印演示动线与关键证据。

用法（后端已启动）：
    py -3.11 scripts/demo_golden.py
    YF_DEMO_BASE=http://127.0.0.1:8010 YF_DEMO_USER=admin YF_DEMO_PASSWORD=... py -3.11 scripts/demo_golden.py

做的事：
1. 用 fixture 数据建一条 Amazon US 新任务，跑到 G1；
2. G1 优先采用「模型建议」里的机会卡，G2/G3/G4 逐个人工确认（素材先逐 need 标合格）；
3. 校验任务到达 COMPLETED，并汇总 Gate 建议来源、Agent 工具调用、素材与审核结论；
4. 打印任务链接和演示动线，面试时照着点即可。
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any

import httpx

BASE = os.environ.get("YF_DEMO_BASE", "http://127.0.0.1:8010")
USER = os.environ.get("YF_DEMO_USER", "admin")
PASSWORD = os.environ.get("YF_DEMO_PASSWORD", "qingyi123")
TASK_NAME = os.environ.get("YF_DEMO_TASK_NAME", "黄金演示 · 3-Tier Closet Organizer")
GATES = ("G1", "G2", "G3", "G4")


class DemoError(RuntimeError):
    pass


def _client() -> httpx.Client:
    return httpx.Client(base_url=BASE, timeout=240)


def _get(client: httpx.Client, path: str, **params: Any) -> dict:
    response = client.get(path, params=params)
    if response.status_code >= 400:
        raise DemoError(f"GET {path} -> {response.status_code}: {response.text[:300]}")
    return response.json()


def _post(client: httpx.Client, path: str, body: dict | None = None) -> dict:
    response = client.post(path, json=body or {})
    if response.status_code >= 400:
        raise DemoError(f"POST {path} -> {response.status_code}: {response.text[:300]}")
    return response.json()


def _gate(state: dict) -> str | None:
    return (state.get("gate") or {}).get("code")


def _resume(client: httpx.Client, task_id: str, gate: str, payload: dict, reason: str, action: str = "APPROVE") -> dict:
    return _post(
        client,
        f"/api/tasks/{task_id}/gates/{gate}/resume",
        {
            "gate_code": gate,
            "action": action,
            "operator": USER,
            "reason": reason,
            "payload": payload,
        },
    )


def _login(client: httpx.Client) -> None:
    response = client.post("/api/auth/login", json={"username": USER, "password": PASSWORD})
    if response.status_code != 200:
        raise DemoError(f"登录失败 {response.status_code}: {response.text[:200]}")


def _pick_opportunity(client: httpx.Client, task_id: str, state: dict) -> tuple[str, str]:
    """优先用「模型建议 → 采用」这条链路，模型不可用时回退综合分最高。"""

    advice = _get(client, f"/api/tasks/{task_id}/gate-advice")
    for item in advice.get("items") or []:
        opportunity_id = (item.get("apply") or {}).get("opportunity_id")
        if opportunity_id:
            return opportunity_id, f"{advice.get('source')} · {item.get('title')}"
    candidates = state["state"].get("opportunity_candidates") or []
    if not candidates:
        raise DemoError("G1 没有机会卡，检查 fixtures 是否已 seed")
    top = max(candidates, key=lambda row: float((row.get("score") or {}).get("overall") or 0))
    return top["opportunity_id"], f"fallback · {top.get('product_name')}"


def _approve_materials(client: httpx.Client, task_id: str, state: dict) -> tuple[int, int]:
    approved = 0
    fallback = 0
    for match in state["state"].get("material_matches") or []:
        need_id = match.get("need_id")
        if not need_id:
            continue
        candidates = match.get("candidates") or []
        material_id = match.get("material_id") or (candidates[0].get("material_id") if candidates else None)
        if not material_id:
            raise DemoError(f"need {need_id} 没有可确认的素材")
        if match.get("status") != "MATCHED":
            fallback += 1
        _post(
            client,
            f"/api/tasks/{task_id}/materials/{need_id}/decision",
            {
                "status": "approved",
                "material_id": material_id,
                "note": "黄金演示：素材与方案一致，确认合格",
                "reviewer": USER,
            },
        )
        approved += 1
    return approved, fallback


def _summarize_events(client: httpx.Client, task_id: str) -> dict[str, Any]:
    events = _get(client, f"/api/tasks/{task_id}/events", limit=300).get("events") or []
    tools: dict[str, list[str]] = {}
    gates: list[str] = []
    for event in events:
        node = event.get("node") or "unknown"
        if event.get("event_type") in {"TOOL_DECISION", "TOOL_CALL"}:
            tools.setdefault(node, []).append(f"{event.get('event_type')} {event.get('output_summary')}")
        elif event.get("event_type") == "GATE_RESUMED":
            gates.append(f"{node}:{event.get('output_summary')}")
    return {"events": len(events), "tools": tools, "gates": gates}


def _paused(task_id: str, gate: str, sources: dict[str, str]) -> int:
    print(f"\n=== 演示任务已停在 {gate} ===")
    print(f"任务：{task_id}")
    print(f"页面：http://localhost:5173/tasks/{task_id}")
    print("建议来源：" + "；".join(f"{key}={value}" for key, value in sources.items()))
    hints = {
        "G1": "从「Gate 建议（G1）」卡的「采用」按钮开始，展示模型选机会 + 人工确认。",
        "G2": "G2 概览会出现「Agent 建议」，演示采纳建议改价后再确认方案。",
        "G3": "素材已全部确认，G3 建议卡显示可推进；可先讲选片建议再通过。",
        "G4": "G4 建议卡给出终审结论，讲完审核问题清单再完成终审。",
    }
    print(hints.get(gate, ""))
    return 0


def main(stop_at: str = "DONE") -> int:
    """stop_at 取 G1/G2/G3/G4 时停在对应 Gate（现场从该步开始讲），DONE 则跑到完成。"""

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    sources: dict[str, str] = {}
    with _client() as client:
        _login(client)

        task = _post(
            client,
            "/api/tasks",
            {
                "platform": "amazon",
                "site": "US",
                "locale": "en-US",
                "category": "home",
                "mode": "NEW_PRODUCT",
                "data_source": "FIXTURE",
                "product_name": TASK_NAME,
            },
        )
        task_id = task["id"]
        print(f"✓ 任务已创建：{task_id}")

        state = _post(client, f"/api/tasks/{task_id}/run")
        if _gate(state) != "G1":
            raise DemoError(f"预期停在 G1，实际 {_gate(state)}（{state.get('status')}）")

        opportunity_id, sources["G1"] = _pick_opportunity(client, task_id, state)
        print(f"  G1 建议来源：{sources['G1']}")
        if stop_at == "G1":
            return _paused(task_id, "G1", sources)
        state = _resume(client, task_id, "G1", {"opportunity_id": opportunity_id}, "采用建议：综合分最高，风险可接受")

        brief = (state.get("state") or {}).get("product_brief") or {}
        if _gate(state) != "G2" or not brief:
            raise DemoError(f"G1 后续预期 G2，实际 {_gate(state)}")
        brief_advice = _get(client, f"/api/tasks/{task_id}/brief/advice")
        sources["G2"] = f"{brief_advice.get('source')} · {len(brief_advice.get('items') or [])} 条建议"
        print(f"  G2 建议来源：{sources['G2']}")
        if stop_at == "G2":
            return _paused(task_id, "G2", sources)
        state = _resume(
            client,
            task_id,
            "G2",
            {"brief_id": brief.get("brief_id")},
            "毛利与到岸成本已核对，确认方案",
        )

        if _gate(state) != "G3":
            raise DemoError(f"G2 后续预期 G3，实际 {_gate(state)}")
        materials = _get(client, f"/api/tasks/{task_id}/materials")
        sources["素材"] = f"{materials.get('advice', {}).get('source')} · {len(materials.get('matches') or [])} 个 need"
        print(f"  素材建议来源：{sources['素材']}")
        approved, fallback = _approve_materials(client, task_id, state)
        print(f"  素材确认：{approved} 个 need（兜底 {fallback} 个）")
        if stop_at == "G3":
            return _paused(task_id, "G3", sources)
        state = _resume(
            client,
            task_id,
            "G3",
            {"material_task_id": (state.get("state") or {}).get("material_task_id")},
            "素材已逐个确认，主图/场景/规格与方案一致",
        )

        report = (state.get("state") or {}).get("compliance_report") or {}
        if _gate(state) != "G4":
            raise DemoError(f"G3 后续预期 G4，实际 {_gate(state)}")
        g4_advice = _get(client, f"/api/tasks/{task_id}/gate-advice")
        sources["G4"] = f"{g4_advice.get('source')} · {len(g4_advice.get('items') or [])} 条建议"
        print(f"  G4 建议来源：{sources['G4']}")
        if stop_at == "G4":
            return _paused(task_id, "G4", sources)
        errors = int(report.get("error_count") or 0)
        if errors:
            state = _resume(
                client,
                task_id,
                "G4",
                {},
                f"知情忽略：{errors} 条 ERROR 已逐条核对，接受剩余风险",
                action="IGNORE",
            )
        else:
            state = _resume(client, task_id, "G4", {}, "审核无 ERROR，完成终审")

        if state.get("status") != "COMPLETED":
            raise DemoError(f"任务未完成：{state.get('status')} / {state.get('current_node')}")

        package = _get(client, f"/api/tasks/{task_id}/package", format="json")
        evidence = _summarize_events(client, task_id)
        listing = (state.get("state") or {}).get("listing_draft") or {}
        self_check = (state.get("state") or {}).get("listing_self_check") or {}

    print("\n=== 黄金演示任务就绪 ===")
    print(f"任务：{task_id}（{TASK_NAME}）")
    print(f"页面：http://localhost:5173/tasks/{task_id}")
    print(f"状态：COMPLETED · 内容包字段 {len(package.keys())} 个")
    print(
        "方案：毛利 {:.0%}，目标价 {}，五点 {} 条，标题 {} 字符".format(
            float(brief.get("target_margin") or 0),
            brief.get("target_price"),
            len(listing.get("bullet_points") or []),
            len(listing.get("title") or ""),
        )
    )
    print(
        "审核：{} · ERROR {} / WARNING {} · 重写 {} 轮".format(
            report.get("status"), report.get("error_count"), report.get("warning_count"), report.get("rewrite_rounds")
        )
    )
    print(
        "Listing 自查：{} 轮，工具 {}".format(
            self_check.get("rounds", 0), " / ".join(self_check.get("tools") or []) or "—"
        )
    )
    print(f"事件：{evidence['events']} 条，Gate 记录 {len(evidence['gates'])} 条")
    for node, rows in evidence["tools"].items():
        print(f"  工具 · {node}")
        for row in rows[:6]:
            print(f"    {row[:140]}")
    if not evidence["tools"]:
        print("  工具 · 无（模型未启用或未触发工具调用）")
    print("建议来源：" + "；".join(f"{key}={value}" for key, value in sources.items()))

    print("\n=== 演示动线（约 10 分钟）===")
    print("1. 概览：机会卡评分 + Gate 建议卡（看右上角来源是模型还是规则）")
    print("2. 方案：成本拆解 / 供应商比价 / 采纳建议 / 编辑历史")
    print("3. 素材：选片建议、每个 need 的候选与确认记录")
    print("4. Listing：五点文案、lint 结果、审核问题清单与重写轮次")
    print("5. 复盘 → Agent 轨迹：按 Agent 聚合、模型选工具、Gate 人工记录")
    print("6. 导出：内容包 JSON / Markdown / CSV")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="准备黄金演示任务")
    parser.add_argument(
        "--stop-at",
        default="DONE",
        choices=["G1", "G2", "G3", "G4", "DONE"],
        help="停在指定 Gate，便于现场从该步开始讲；DONE 表示跑到完成",
    )
    try:
        raise SystemExit(main(parser.parse_args().stop_at))
    except DemoError as exc:
        print(f"✗ 演示任务准备失败：{exc}")
        raise SystemExit(1)
