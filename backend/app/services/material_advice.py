"""素材选片建议：解释每个 need 为什么选这张，以及哪些地方需要人工复核。"""

from __future__ import annotations

from typing import Any

MIN_COMFORT_SCORE = 0.8
MAX_ITEMS = 6


def advise(state: dict[str, Any]) -> list[dict[str, Any]]:
    matches = state.get("material_matches") or []
    if not matches:
        return [
            {
                "code": "no_material",
                "level": "info",
                "title": "还没有素材匹配结果",
                "detail": "Listing 生成后会自动跑素材匹配；也可以先去素材库手动选图。",
            }
        ]

    items: list[dict[str, Any]] = []
    fallback = [match for match in matches if match.get("status") != "MATCHED"]
    if fallback:
        items.append(
            {
                "code": "fallback_used",
                "level": "warning",
                "title": f"{len(fallback)} 个 need 用了兜底图",
                "detail": "兜底图是示意占位，G3 通过前建议重做或换成真实素材："
                + "、".join(str(item.get("need_id")) for item in fallback[:4]),
            }
        )

    for match in matches[:MAX_ITEMS]:
        candidates = match.get("candidates") or []
        top = candidates[0] if candidates else None
        if not top:
            continue
        score = float(top.get("score") or 0)
        runner_up = float(candidates[1].get("score") or 0) if len(candidates) > 1 else None
        gap = f"，领先次选 {score - runner_up:.2f}" if runner_up is not None else "，无备选"
        items.append(
            {
                "code": f"pick_{match.get('need_id')}",
                "level": "warning" if score < MIN_COMFORT_SCORE else "info",
                "title": f"{match.get('need_id')}：选 {top.get('material_id')}（精排 {score:.2f}）",
                "detail": (
                    f"类型 {top.get('asset_type')}，标签 {'/'.join(top.get('tags') or []) or '—'}{gap}。"
                    + (" 分数偏低，建议人工确认是否换图。" if score < MIN_COMFORT_SCORE else "")
                ),
            }
        )

    if len(matches) > MAX_ITEMS:
        items.append(
            {
                "code": "truncated",
                "level": "info",
                "title": f"其余 {len(matches) - MAX_ITEMS} 个 need 未展开",
                "detail": "完整候选可在素材库逐条查看。",
            }
        )
    return items
