"""卖点生成：产品基线 + 差评痛点 / 竞品弱点，并记录每条的生成依据。

规则是确定性的：痛点按次数降序取前两条，文案来自固定映射表；
映射表里没有的标签直接跳过，不编造卖点。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .competitor_analysis import CompetitorAnalysisResult
from .review_insight import ReviewInsightResult

MAX_SECONDARY = 5
MAX_PAIN_POINTS = 2
MAX_BASIS = 4

# 痛点标签 → 对客卖点。标签来自 common.PAIN_PATTERNS 的分类结果。
PAIN_TO_POINT: dict[str, str] = {
    "结构不稳": "加强框架与承重设计，减少晃动与变形",
    "拉链/提手": "加固拉链与提手，反复开合不掉件",
    "气味": "低气味材质，开箱通风即可使用",
    "尺寸不符": "标注实测尺寸与容量，减少预期偏差",
    "包装/配件": "配件清单逐项核对，避免漏发",
    "材质不符": "材质与工艺如实标注，可提供检测依据",
    "组装困难": "免工具安装，附图示说明",
    "价格": "同价位更高配置，性价比可对比",
}


@dataclass
class SellingPointPlan:
    core: str
    secondary: list[str]
    basis: list[str] = field(default_factory=list)
    pains: list[str] = field(default_factory=list)


def _ranked_pains(
    review: ReviewInsightResult,
    competitor: CompetitorAnalysisResult,
) -> list[tuple[str, int, str]]:
    """差评痛点与竞品弱点合并计数，按次数降序、标签升序返回。"""

    merged: dict[str, list] = {}
    for label, count in (review.pain_counts or {}).items():
        merged.setdefault(label, [0, "review"])[0] += int(count)
    for label, count in (competitor.weakness_counts or {}).items():
        merged.setdefault(label, [0, "competitor"])[0] += int(count)
    ranked = sorted(merged.items(), key=lambda item: (-item[1][0], item[0]))
    return [(label, count, source) for label, (count, source) in ranked if count > 0]


def _competitor_baseline(competitor: CompetitorAnalysisResult) -> dict[str, int]:
    """竞品卖点里有多少是品类共性（≥2 家重复），多少是单家卖点。"""

    counts: dict[str, int] = {}
    for row in competitor.competitors or []:
        seen: set[str] = set()
        for bullet in row.get("bullets") or []:
            key = str(bullet).strip().lower()
            if key and key not in seen:
                seen.add(key)
                counts[key] = counts.get(key, 0) + 1
    total = len(counts)
    shared = sum(1 for value in counts.values() if value >= 2)
    return {"total": total, "shared": shared, "unique": total - shared}


def build(
    base_core: str,
    base_secondary: list[str],
    review: ReviewInsightResult,
    competitor: CompetitorAnalysisResult,
) -> SellingPointPlan:
    """在基线卖点上插入痛点应对卖点，并写清每条的依据。"""

    ranked = _ranked_pains(review, competitor)
    secondary = list(base_secondary)
    basis: list[str] = []
    pains: list[str] = []
    used = 0

    for label, count, source in ranked:
        if used >= MAX_PAIN_POINTS:
            break
        point = PAIN_TO_POINT.get(label)
        if not point or point in secondary:
            continue
        # 插在基线首位之后，再逐条后移，保证 Listing 前三条能带上痛点应对
        insert_at = min(1 + used * 2, len(secondary))
        secondary.insert(insert_at, point)
        origin = "差评" if source == "review" else "竞品弱点"
        basis.append(f"{origin}「{label}」{count} 次 → 副卖点：{point}")
        pains.append(label)
        used += 1

    if used == 0:
        basis.append("评论与竞品均无集中痛点，副卖点沿用产品基线")

    praise = review.top_praise
    praise_count = (review.praise_counts or {}).get(praise, 0) if praise else 0
    if praise and praise_count:
        basis.append(f"好评集中在「{praise}」（{praise_count} 次），核心卖点未改动")

    baseline = _competitor_baseline(competitor)
    if baseline["total"]:
        basis.append(
            f"竞品卖点 {baseline['total']} 条：{baseline['shared']} 条品类共性、"
            f"{baseline['unique']} 条单家卖点，未直接复用"
        )

    return SellingPointPlan(
        core=base_core,
        secondary=secondary[:MAX_SECONDARY],
        basis=basis[:MAX_BASIS],
        pains=pains,
    )
