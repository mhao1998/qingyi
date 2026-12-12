"""素材检索工具：带 JSON Schema 的工具定义，以及「检索失败换查询重试」的调用封装。

给 Agent 层用：模型或编排可以按 schema 选工具；失败时按查询变体重试，
每次调用都写 TOOL_CALL 事件，Agent 轨迹页能看到试了什么、命中多少。
"""

from __future__ import annotations

from typing import Any

from ...domain.schemas import MaterialMatch, MaterialNeed
from ...graph import repository as repo
from ...services.retrieval.local import LocalHybridBackend
from . import image_fallback, rerank

RECALL_TOP_K = 20
RERANK_TOP_K = 5
MIN_SCORE = 0.75
MAX_ATTEMPTS = 3

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "search_materials",
        "description": "按查询词检索素材库，返回候选素材与检索分，可按素材类型过滤。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "检索词，越具体越好"},
                "asset_type": {
                    "type": "string",
                    "description": "可选，如 IMAGE_WHITE_BG / IMAGE_SCENE / IMAGE_DETAIL",
                },
                "top_k": {"type": "integer", "minimum": 1, "maximum": 50},
                "product_id": {"type": "string"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "match_material_need",
        "description": "为一条素材需求匹配素材；检索为空或分数低于阈值时自动换查询重试。",
        "parameters": {
            "type": "object",
            "properties": {
                "need_id": {"type": "string"},
                "query": {"type": "string"},
                "asset_types": {"type": "array", "items": {"type": "string"}},
                "product_id": {"type": "string"},
            },
            "required": ["need_id", "query"],
        },
    },
    {
        "name": "generate_placeholder",
        "description": "检索不到足够好的素材时，生成版式完整的示意占位图并登记到素材库。",
        "parameters": {
            "type": "object",
            "properties": {
                "need_id": {"type": "string"},
                "asset_types": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["need_id"],
        },
    },
]


def _queries(query: str, limit: int = MAX_ATTEMPTS) -> list[str]:
    """首轮用原查询，之后逐步放宽成更通用的检索词。"""

    base = (query or "").strip()
    variants = [base, f"{base} product photo", f"{base} detail close up"]
    seen: list[str] = []
    for item in variants:
        if item and item not in seen:
            seen.append(item)
        if len(seen) >= limit:
            break
    return seen


def search_materials(
    query: str,
    asset_type: str | None = None,
    top_k: int = RECALL_TOP_K,
    product_id: str | None = None,
) -> list[Any]:
    hits = LocalHybridBackend().search(query, top_k=top_k, product_id=product_id)
    if asset_type:
        hits = [hit for hit in hits if hit.asset_type == asset_type]
    return hits


def _search_once(
    task_id: str,
    product_id: str | None,
    need: MaterialNeed,
    query: str,
    source: str,
    attempt: int,
) -> tuple[Any, list[Any], float]:
    hits = search_materials(query, top_k=RECALL_TOP_K, product_id=product_id)
    candidates = rerank.rerank(hits, need.preferred_asset_types, top_k=RERANK_TOP_K)
    best = candidates[0] if candidates else None
    best_score = float(best.score) if best else 0.0
    repo.record_event(
        task_id,
        "material_retrieval",
        "TOOL_CALL",
        "RUNNING",
        output_summary=(
            f"attempt {attempt} ({source}): {query} → hits={len(hits)} best={best_score:.3f}"
        ),
    )
    return best, candidates, best_score


def match_need_with_retry(
    task_id: str,
    product_id: str | None,
    need: MaterialNeed,
    spec_table: dict[str, str] | None = None,
    min_score: float = MIN_SCORE,
    max_attempts: int = MAX_ATTEMPTS,
) -> tuple[MaterialMatch, list[dict[str, Any]]]:
    """首轮用原查询；失败后优先让模型基于工具 schema 选后续查询，再回退固定变体。"""

    from . import tool_agent

    attempts: list[dict[str, Any]] = []
    first_query = (need.query or "").strip() or "product photo"
    best, candidates, best_score = _search_once(
        task_id, product_id, need, first_query, "fixed", 1
    )
    attempts.append(
        {"attempt": 1, "query": first_query, "hits": len(candidates), "best": round(best_score, 4), "source": "fixed"}
    )
    if best and best.score >= min_score:
        return (
            MaterialMatch(
                need_id=need.need_id,
                asset_type=best.asset_type,
                material_id=best.material_id,
                rerank_score=best.score,
                status="MATCHED",
                candidates=candidates,
            ),
            attempts,
        )

    model_queries: list[str] = []
    use_placeholder = False
    if tool_agent.available():
        try:
            plan = tool_agent.plan(
                task_id,
                need,
                {"query": first_query, "candidates": len(candidates), "best": round(best_score, 4)},
            )
            model_queries = list(plan.get("queries") or [])
            use_placeholder = bool(plan.get("use_placeholder"))
        except Exception:
            model_queries = []
    if use_placeholder:
        material_id, _ = image_fallback.create(
            task_id,
            need.need_id,
            product_id or "unknown",
            need.excerpt,
            asset_types=need.preferred_asset_types,
            specs=spec_table,
        )
        return (
            MaterialMatch(
                need_id=need.need_id,
                asset_type="GENERATED_IMAGE",
                material_id=material_id,
                rerank_score=best_score,
                status="FALLBACK",
                candidates=candidates,
            ),
            attempts,
        )
    planned: list[tuple[str, str]] = (
        [(query, "model") for query in model_queries]
        if model_queries
        else [(query, "fixed") for query in _queries(need.query, max_attempts)[1:]]
    )

    for offset, (query, source) in enumerate(planned[: max_attempts - 1], start=2):
        best, candidates, best_score = _search_once(
            task_id, product_id, need, query, source, offset
        )
        attempts.append(
            {"attempt": offset, "query": query, "hits": len(candidates), "best": round(best_score, 4), "source": source}
        )
        if best and best.score >= min_score:
            return (
                MaterialMatch(
                    need_id=need.need_id,
                    asset_type=best.asset_type,
                    material_id=best.material_id,
                    rerank_score=best.score,
                    status="MATCHED",
                    candidates=candidates,
                ),
                attempts,
            )

    material_id, _ = image_fallback.create(
        task_id,
        need.need_id,
        product_id or "unknown",
        need.excerpt,
        asset_types=need.preferred_asset_types,
        specs=spec_table,
    )
    return (
        MaterialMatch(
            need_id=need.need_id,
            asset_type="GENERATED_IMAGE",
            material_id=material_id,
            rerank_score=best_score,
            status="FALLBACK",
            candidates=candidates,
        ),
        attempts,
    )
