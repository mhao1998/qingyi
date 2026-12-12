"""素材匹配主流程：需求分析 → 混合召回 → 精排 → 阈值 → 兜底。"""

from __future__ import annotations

from ...domain.schemas import ListingDraft, MaterialMatch, MaterialNeed
from ...graph import repository as repo
from ...services.retrieval.local import LocalHybridBackend
from . import image_fallback, need_analysis, rerank

RECALL_TOP_K = 20
RERANK_TOP_K = 5
MIN_SCORE = 0.75


def match_one(
    task_id: str,
    product_id: str | None,
    need: MaterialNeed,
    min_score: float = MIN_SCORE,
    spec_table: dict[str, str] | None = None,
) -> MaterialMatch:
    """匹配单个 need；供全量匹配和单 need 重试共用。"""

    backend = LocalHybridBackend()
    hits = backend.search(need.query, top_k=RECALL_TOP_K, product_id=product_id)
    candidates = rerank.rerank(hits, need.preferred_asset_types, top_k=RERANK_TOP_K)
    best = candidates[0] if candidates else None

    if best and best.score >= min_score:
        return MaterialMatch(
            need_id=need.need_id,
            asset_type=best.asset_type,
            material_id=best.material_id,
            rerank_score=best.score,
            status="MATCHED",
            candidates=candidates,
        )

    material_id, _ = image_fallback.create(
        task_id,
        need.need_id,
        product_id or "unknown",
        need.excerpt,
        asset_types=need.preferred_asset_types,
        specs=spec_table,
    )
    return MaterialMatch(
        need_id=need.need_id,
        asset_type="GENERATED_IMAGE",
        material_id=material_id,
        rerank_score=best.score if best else 0.0,
        status="FALLBACK",
        candidates=candidates,
    )


def match(
    task_id: str,
    product_id: str | None,
    draft: ListingDraft,
    min_score: float = MIN_SCORE,
    needs: list[MaterialNeed] | None = None,
    product_name: str | None = None,
    spec_table: dict[str, str] | None = None,
) -> tuple[list[MaterialNeed], list[MaterialMatch]]:
    needs = needs or need_analysis.analyze(draft, product_name, spec_table)
    matches = [match_one(task_id, product_id, need, min_score, spec_table) for need in needs]
    return needs, matches


def regenerate_need(
    task_id: str,
    need_id: str,
    product_id: str | None,
    draft: ListingDraft,
    content_revision: int,
    product_name: str | None = None,
    spec_table: dict[str, str] | None = None,
) -> MaterialMatch:
    """只重做一个 need，其他已成功素材不受影响。"""

    needs = need_analysis.analyze(draft, product_name, spec_table)
    need = next((item for item in needs if item.need_id == need_id), None)
    if need is None:
        raise ValueError("need_id_not_found")

    match = match_one(task_id, product_id, need, spec_table=spec_table)
    repo.insert_material_match(
        {
            "id": f"match_{task_id}_r{content_revision}_{need_id}",
            "task_id": task_id,
            "need_id": need_id,
            "asset_type": match.asset_type,
            "material_id": match.material_id,
            "rerank_score": match.rerank_score,
            "status": match.status,
        }
    )
    return match
