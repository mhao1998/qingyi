"""Skill 注册表。

每个 Skill 声明它属于哪个 Agent、当前状态和模块路径；
后续接 MCP 或独立执行时，从这里统一读取契约。
"""

from __future__ import annotations

from typing import Any

SKILLS: list[dict[str, Any]] = [
    # 选品洞察
    {"name": "market_research", "agent": "selection_insight", "status": "ready", "module": "app.skills.selection.market_research"},
    {"name": "competitor_analysis", "agent": "selection_insight", "status": "ready", "module": "app.skills.selection.competitor_analysis"},
    {"name": "review_insight", "agent": "selection_insight", "status": "ready", "module": "app.skills.selection.review_insight"},
    {"name": "product_strategy", "agent": "selection_insight", "status": "ready", "module": "app.skills.selection.product_strategy"},
    {"name": "sourcing_research", "agent": "selection_insight", "status": "planned", "module": ""},
    # Listing 创作
    {"name": "keyword_research", "agent": "listing_creation", "status": "ready", "module": "app.skills.listing.keyword_research"},
    {"name": "listing_creative", "agent": "listing_creation", "status": "ready", "module": "app.skills.listing.listing_creative"},
    {"name": "listing_lint", "agent": "listing_creation", "status": "ready", "module": "app.skills.listing.listing_lint"},
    {"name": "spec_consistency", "agent": "listing_creation", "status": "ready", "module": "app.skills.listing.spec_consistency"},
    {"name": "image_plan", "agent": "listing_creation", "status": "planned", "module": ""},
    # 素材匹配
    {"name": "material_need_analysis", "agent": "material_matching", "status": "ready", "module": "app.skills.material.need_analysis"},
    {"name": "hybrid_recall", "agent": "material_matching", "status": "ready", "module": "app.services.retrieval.local"},
    {"name": "rerank", "agent": "material_matching", "status": "ready", "module": "app.skills.material.rerank"},
    {"name": "image_fallback", "agent": "material_matching", "status": "ready", "module": "app.skills.material.image_fallback"},
    {"name": "rrf_fusion", "agent": "material_matching", "status": "ready", "module": "app.services.retrieval.local"},
    {"name": "mmr_dedup", "agent": "material_matching", "status": "ready", "module": "app.skills.material.rerank"},
    {"name": "retrieval_eval", "agent": "ops_diagnosis", "status": "ready", "module": "app.eval.retrieval_eval"},
    {"name": "media_assetization", "agent": "material_matching", "status": "ready", "module": "app.services.media_pipeline.runner"},
    # 合规与上市
    {"name": "ip_screening", "agent": "compliance_launch", "status": "ready", "module": "app.skills.compliance.ip_screening"},
    {"name": "platform_compliance", "agent": "compliance_launch", "status": "ready", "module": "app.skills.compliance.reviewer"},
    {"name": "claim_grounding", "agent": "compliance_launch", "status": "ready", "module": "app.services.evidence_service"},
    {"name": "semantic_review", "agent": "compliance_launch", "status": "ready", "module": "app.skills.compliance.semantic_review"},
    {"name": "local_rewrite", "agent": "compliance_launch", "status": "ready", "module": "app.skills.compliance.rewriter"},
    {"name": "package_export", "agent": "compliance_launch", "status": "ready", "module": "app.services.package_service"},
    # 运营诊断
    {"name": "ad_diagnosis", "agent": "ops_diagnosis", "status": "ready", "module": "app.skills.ops.ad_diagnosis"},
    {"name": "review_analysis", "agent": "ops_diagnosis", "status": "ready", "module": "app.skills.ops.review_analysis"},
    {"name": "performance_review", "agent": "ops_diagnosis", "status": "planned", "module": ""},
    {"name": "eval_summary", "agent": "ops_diagnosis", "status": "ready", "module": "app.eval.summary"},
]


DETAILS: dict[str, tuple[str, str]] = {
    "market_research": ("类目数据 / 平台 / 站点", "市场容量、CR3/HHI、价格带"),
    "competitor_analysis": ("竞品快照", "价格、评分、卖点、弱点"),
    "review_insight": ("评论样本", "痛点、赞美、功能请求"),
    "product_strategy": ("市场 + 自有能力", "人群、卖点、SKU、定价"),
    "sourcing_research": ("品类 / 目标价 / MOQ", "供应商候选、报价、交期"),
    "keyword_research": ("产品 / 类目 / 竞品", "关键词三榜、搜索量、供需比"),
    "listing_creative": ("Brief + 关键词 + 规则", "标题、五点、描述、Search Terms"),
    "listing_lint": ("Listing 草稿", "字符、禁词、堆砌、覆盖"),
    "spec_consistency": ("草稿 + spec_table", "参数漂移、漏讲"),
    "image_plan": ("Listing + 素材库", "9 图规划、Prompt、规格"),
    "material_need_analysis": ("Listing + Brief", "material_needs[]"),
    "hybrid_recall": ("need.query", "Dense + BM25 Top20"),
    "rerank": ("Top20 候选", "Top5 + 精排分数"),
    "image_fallback": ("低于 0.75 的 need", "兜底图 / 模板 / 人工任务"),
    "rrf_fusion": ("Dense + Sparse 排名", "融合排序"),
    "mmr_dedup": ("候选集", "去重与多样性选择"),
    "retrieval_eval": ("20 条评测集", "Recall@5、NDCG@5、MRR"),
    "media_assetization": ("素材原文件", "8 步资产化产物"),
    "ip_screening": ("品牌 / 图案 / 专利", "IP 风险与建议"),
    "platform_compliance": ("Listing + 平台规则", "规则命中与级别"),
    "claim_grounding": ("Claims + 证据", "证据绑定、未证实标记"),
    "semantic_review": ("Listing 文案", "夸大、功效、对比问题"),
    "local_rewrite": ("问题清单 + 字段白名单", "局部重写（≤3 轮）"),
    "package_export": ("审核结果 + 素材清单", "JSON / Markdown / CSV 内容包"),
    "ad_diagnosis": ("广告快照", "ACoS / ROAS / 动作建议"),
    "review_analysis": ("评论样本", "差评归因、修补建议"),
    "performance_review": ("销量 / 退货 / 利润", "复盘结论与标准迭代"),
    "eval_summary": ("评测与运行数据", "评测看板指标"),
}


def list_skills() -> list[dict[str, Any]]:
    """返回副本，并补上输入/输出契约，避免调用方修改注册表。"""

    rows = []
    for item in SKILLS:
        input_label, output_label = DETAILS.get(item["name"], ("", ""))
        rows.append({**item, "input": input_label, "output": output_label})
    return rows
