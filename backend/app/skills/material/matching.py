"""素材匹配主流程：需求分析 → 混合召回 → 精排 → 阈值 → 兜底。"""

from __future__ import annotations

from ...domain.schemas import ListingDraft, MaterialMatch, MaterialNeed
from ...graph import repository as repo
from . import need_analysis, tools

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
    """匹配单个 need；检索失败会换查询重试，全部失败才走兜底图。"""

    match, _attempts = tools.match_need_with_retry(
        task_id=task_id,
        product_id=product_id,
        need=need,
        spec_table=spec_table,
        min_score=min_score,
    )
    return match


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
