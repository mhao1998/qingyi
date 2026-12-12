"""父图：4 个业务节点 + 4 个 Gate + 素材子图占位。"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from ..skills.material.subgraph import build_material_matching_graph
from . import gates, nodes
from .state import ListingTaskState


def build_parent_graph(checkpointer):
    """编译父图；checkpointer 必须是持久化实现，不能用 InMemorySaver。"""

    graph = StateGraph(ListingTaskState)

    graph.add_node("selection_insight", nodes.selection_insight)
    graph.add_node("gate_g1", nodes.gate_g1)
    graph.add_node("product_brief", nodes.product_brief)
    graph.add_node("gate_g2", nodes.gate_g2)
    graph.add_node("listing_creation", nodes.listing_creation)
    graph.add_node("material_matching", build_material_matching_graph())
    graph.add_node("gate_g3", nodes.gate_g3)
    graph.add_node("compliance_review", nodes.compliance_review)
    graph.add_node("gate_g4", nodes.gate_g4)
    graph.add_node("finalize", nodes.finalize)

    graph.add_edge(START, "selection_insight")
    graph.add_edge("selection_insight", "gate_g1")
    graph.add_conditional_edges(
        "gate_g1",
        gates.route_after_gate,
        {"continue": "product_brief", "end": END},
    )
    graph.add_edge("product_brief", "gate_g2")
    graph.add_conditional_edges(
        "gate_g2",
        gates.route_after_gate,
        {"continue": "listing_creation", "end": END},
    )
    graph.add_conditional_edges(
        "listing_creation",
        gates.route_after_listing,
        {"continue": "material_matching", "end": END},
    )
    graph.add_conditional_edges(
        "material_matching",
        gates.route_after_gate,
        {"continue": "gate_g3", "end": END},
    )
    graph.add_conditional_edges(
        "gate_g3",
        gates.route_after_gate,
        {"continue": "compliance_review", "end": END},
    )
    graph.add_edge("compliance_review", "gate_g4")
    graph.add_conditional_edges(
        "gate_g4",
        gates.route_after_gate,
        {"continue": "finalize", "end": END},
    )
    graph.add_edge("finalize", END)

    return graph.compile(checkpointer=checkpointer)
