"""本地精排：检索分 + 类型匹配 + Dedup + MMR。"""

from __future__ import annotations

from ...config import settings
from ...domain.schemas import MaterialCandidate
from ...services.retrieval.base import RetrievalHit


def _type_match(asset_type: str, preferred: list[str]) -> float:
    if asset_type in preferred:
        return 1.0
    if "IMAGE_SCENE" in preferred and asset_type == "VIDEO_SCENE":
        return 0.8
    if "IMAGE_DETAIL" in preferred and asset_type == "VIDEO_CLIP":
        return 0.7
    return 0.0


def _tag_similarity(left: list[str], right: list[str]) -> float:
    left_set = {tag.lower() for tag in left}
    right_set = {tag.lower() for tag in right}
    if not left_set or not right_set:
        return 0.0
    return len(left_set & right_set) / len(left_set | right_set)


def _dedup(candidates: list[MaterialCandidate], threshold: float) -> list[MaterialCandidate]:
    """相同 material_id 或 tag 高度相似的候选只保留分数最高的一个。"""

    kept: list[MaterialCandidate] = []
    seen_ids: set[str] = set()
    for candidate in sorted(candidates, key=lambda item: item.score, reverse=True):
        if candidate.material_id in seen_ids:
            continue
        if any(_tag_similarity(candidate.tags, other.tags) >= threshold for other in kept):
            continue
        kept.append(candidate)
        seen_ids.add(candidate.material_id)
    return kept


def _mmr(candidates: list[MaterialCandidate], top_k: int, lambda_: float) -> list[MaterialCandidate]:
    """相关性 + 多样性；lambda 越大越重相关性。"""

    if not candidates:
        return []
    remaining = list(candidates)
    selected: list[MaterialCandidate] = []
    while remaining and len(selected) < top_k:
        if not selected:
            best = max(remaining, key=lambda item: item.score)
        else:
            def mmr_score(item: MaterialCandidate) -> float:
                max_sim = max(_tag_similarity(item.tags, chosen.tags) for chosen in selected)
                return lambda_ * item.score - (1 - lambda_) * max_sim

            best = max(remaining, key=mmr_score)
        selected.append(best)
        remaining.remove(best)
    return selected


def rerank(hits: list[RetrievalHit], preferred: list[str], top_k: int = 5) -> list[MaterialCandidate]:
    """0.65 检索分 + 0.35 类型匹配，再做 Dedup + MMR，取 Top5。"""

    candidates = [
        MaterialCandidate(
            material_id=hit.material_id,
            asset_type=hit.asset_type,
            score=round(0.65 * hit.score + 0.35 * _type_match(hit.asset_type, preferred), 4),
            tags=hit.tags,
        )
        for hit in hits
    ]
    candidates.sort(key=lambda item: item.score, reverse=True)
    deduped = _dedup(candidates, settings.dedup_tag_threshold)
    return _mmr(deduped, top_k, settings.mmr_lambda)
