"""素材匹配独立 RAG 子图。

父图只看到 material_matches、material_task_id、status 和 error_summary；
need、召回候选、精排分数都留在子图内部。
"""

from __future__ import annotations

from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from ...domain.schemas import ListingDraft, MaterialNeed
from ...graph import repository as repo
from . import matching


class MaterialMatchingState(TypedDict, total=False):
    task_id: str
    product_id: str
    content_revision: int
    listing_draft: dict
    product_brief: dict
    material_needs: list[dict]
    material_matches: list[dict]
    material_task_id: str
    status: str
    current_node: str
    error_summary: str


def _event(state: MaterialMatchingState, node: str, event_type: str, status: str, summary: str = "") -> None:
    task_id = state.get("task_id", "")
    if task_id:
        repo.record_event(task_id, node, event_type, status, output_summary=summary[:500])


def analyze_material_needs(state: MaterialMatchingState) -> dict[str, Any]:
    try:
        task_id = state["task_id"]
        revision = int(state.get("content_revision") or 1)
        draft = ListingDraft.model_validate(state["listing_draft"])
        brief = state.get("product_brief") or {}
        product_name = brief.get("product_name")
        from . import need_analysis

        needs = need_analysis.analyze(draft, product_name, brief.get("spec_table"))
        for need in needs:
            repo.upsert_material_need(
                {
                    "id": f"need_{task_id}_r{revision}_{need.need_id}",
                    "task_id": task_id,
                    "content_revision": revision,
                    "need_id": need.need_id,
                    "excerpt": need.excerpt,
                    "query": need.query,
                    "status": "ANALYZED",
                }
            )
        _event(state, "material_need_analysis", "NODE_COMPLETED", "SUCCESS", f"{len(needs)} needs")
        return {
            "material_needs": [need.model_dump(mode="json") for need in needs],
            "status": "RUNNING",
            "current_node": "material_need_analysis",
        }
    except Exception as exc:
        _event(state, "material_need_analysis", "NODE_FAILED", "FAILED", str(exc))
        return {"status": "FAILED", "error_summary": f"material_need_analysis: {exc}"}


def match_materials(state: MaterialMatchingState) -> dict[str, Any]:
    try:
        task_id = state["task_id"]
        revision = int(state.get("content_revision") or 1)
        draft = ListingDraft.model_validate(state["listing_draft"])
        needs = [MaterialNeed.model_validate(item) for item in state.get("material_needs", [])]
        _, matches = matching.match(
            task_id=task_id,
            product_id=state.get("product_id"),
            draft=draft,
            needs=needs,
            product_name=(state.get("product_brief") or {}).get("product_name"),
        )
        for match in matches:
            repo.insert_material_match(
                {
                    "id": f"match_{task_id}_r{revision}_{match.need_id}",
                    "task_id": task_id,
                    "need_id": match.need_id,
                    "asset_type": match.asset_type,
                    "material_id": match.material_id,
                    "rerank_score": match.rerank_score,
                    "status": match.status,
                }
            )
        _event(state, "material_rerank", "NODE_COMPLETED", "SUCCESS", f"{len(matches)} matches")
        return {
            "material_matches": [match.model_dump(mode="json") for match in matches],
            "status": "RUNNING",
            "current_node": "material_rerank",
        }
    except Exception as exc:
        _event(state, "material_rerank", "NODE_FAILED", "FAILED", str(exc))
        return {"status": "FAILED", "error_summary": f"material_rerank: {exc}"}


def finalize_materials(state: MaterialMatchingState) -> dict[str, Any]:
    try:
        task_id = state["task_id"]
        revision = int(state.get("content_revision") or 1)
        material_task_id = f"mt_{task_id}_r{revision}"
        repo.upsert_media_task(material_task_id, "READY", "MATCHING")
        _event(state, "material_finalize", "NODE_COMPLETED", "SUCCESS", material_task_id)
        return {
            "material_task_id": material_task_id,
            "status": "RUNNING",
            "current_node": "material_matching",
        }
    except Exception as exc:
        _event(state, "material_finalize", "NODE_FAILED", "FAILED", str(exc))
        return {"status": "FAILED", "error_summary": f"material_finalize: {exc}"}


def _route(state: MaterialMatchingState) -> Literal["continue", "end"]:
    return "end" if state.get("status") == "FAILED" else "continue"


def build_material_matching_graph():
    """编译素材子图；不单独挂 Checkpointer，跨请求恢复由父图负责。"""

    graph = StateGraph(MaterialMatchingState)
    graph.add_node("analyze_material_needs", analyze_material_needs)
    graph.add_node("match_materials", match_materials)
    graph.add_node("finalize_materials", finalize_materials)

    graph.add_edge(START, "analyze_material_needs")
    graph.add_conditional_edges(
        "analyze_material_needs",
        _route,
        {"continue": "match_materials", "end": END},
    )
    graph.add_conditional_edges(
        "match_materials",
        _route,
        {"continue": "finalize_materials", "end": END},
    )
    graph.add_edge("finalize_materials", END)
    return graph.compile()
