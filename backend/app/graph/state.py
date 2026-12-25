"""父图共享状态。

字段只放跨节点必须共享的业务结果；召回候选、重试次数等中间态留在各自模块。
所有值都必须是可 JSON 序列化的，Checkpointer 才能稳定保存和恢复。
"""

from __future__ import annotations

from typing import TypedDict


class ListingTaskState(TypedDict, total=False):
    # 任务输入
    selection_advice: str
    task_id: str
    platform: str
    site: str
    locale: str
    category: str
    mode: str
    product_name: str | None
    product_id: str | None
    competitor_asins: list[str]
    candidate: dict | None

    # 运行状态
    status: str
    current_node: str
    content_revision: int
    gate_status: str
    last_gate: str
    error_summary: str

    # 选品洞察
    opportunity_candidates: list[dict]
    selected_opportunity: dict | None
    shopee_market: dict | None

    # 产品方案
    product_brief: dict | None
    supplier_comparison: dict | None

    # Listing
    listing_draft: dict | None
    listing_self_check: dict | None
    amazon_run: dict | None

    # 素材
    material_task_id: str | None
    material_matches: list[dict]

    # 审核
    review_issues: list[dict]
    review_status: str
    review_escalated: bool
    compliance_report: dict | None
