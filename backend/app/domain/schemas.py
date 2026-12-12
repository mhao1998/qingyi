"""N1-N5 的核心数据契约。

这些模型是 Agent、Gate、Evidence Ledger 和数据库之间的共同语言：
- Agent 只能产出这里定义的结构；
- 程序用这里的校验拦住缺字段、编造数字、竞品污染；
- 后续 LangGraph State 直接复用这些模型，避免父子图各说各话。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

Platform = Literal["amazon", "tiktok_shop", "shopee", "shopify"]
TaskMode = Literal["NEW_PRODUCT", "LISTING_ONLY"]
TaskStatus = Literal["CREATED", "RUNNING", "WAITING_GATE", "COMPLETED", "FAILED"]
GateCode = Literal["G1", "G2", "G3", "G4"]
GateAction = Literal["APPROVE", "REJECT", "MODIFY", "IGNORE"]

EvidenceType = Literal[
    "OWN_FACT",
    "COMPETITOR_FACT",
    "CUSTOMER_FEEDBACK",
    "PLATFORM_RULE",
    "MARKET_DATA",
    "INFERENCE",
]
SourceType = Literal["FIXTURE", "API", "MANUAL", "MODEL"]

ClaimStatus = Literal["SUPPORTED", "UNVERIFIED", "CONFLICT"]
IssueLevel = Literal["ERROR", "WARNING"]
IssueStatus = Literal["OPEN", "RESOLVED", "IGNORED"]


class EvidenceItem(BaseModel):
    """一条可追溯的证据。

    注意：INFERENCE 只能作为模型推断，不得在最终 Listing 中当作事实使用。
    """

    evidence_id: str = Field(min_length=1, max_length=64)
    evidence_type: EvidenceType
    source_type: SourceType
    source_url: str | None = None
    snapshot_date: str | None = None
    locator: str | None = Field(default=None, max_length=200)
    quote: str = Field(min_length=1, max_length=4000)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    version: int = Field(default=1, ge=1)


class OpportunityScore(BaseModel):
    """0-10 分的机会评分；每个维度必须能落到证据。"""

    demand: float = Field(ge=0, le=10)
    competition: float = Field(ge=0, le=10)
    profit: float = Field(ge=0, le=10)
    differentiation: float = Field(ge=0, le=10)
    supply: float = Field(ge=0, le=10)
    ip_risk: float = Field(ge=0, le=10)
    overall: float = Field(ge=0, le=10)


class OpportunityCard(BaseModel):
    """选品洞察输出的一张机会卡。"""

    opportunity_id: str = Field(min_length=1, max_length=64)
    product_id: str | None = Field(default=None, max_length=64)
    product_name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=100)
    platform: Platform
    site: str = Field(min_length=1, max_length=20)
    score: OpportunityScore
    price_band: str = Field(min_length=1, max_length=100)
    estimated_margin: float = Field(ge=-1.0, le=1.0)
    evidence_ids: list[str] = Field(min_length=1)
    risks: list[str] = Field(default_factory=list)
    recommended_action: Literal["GO", "WATCH", "NO_GO"] = "WATCH"


class CostBreakdown(BaseModel):
    """单位成本拆解；金额统一用目标币种，比例可用 0-1 小数。"""

    product: float = Field(ge=0)
    shipping: float = Field(ge=0)
    commission: float = Field(ge=0)
    fba: float = Field(ge=0)
    ads: float = Field(ge=0)
    returns: float = Field(ge=0)
    tax: float = Field(ge=0)

    @property
    def total_cost(self) -> float:
        return round(
            self.product
            + self.shipping
            + self.commission
            + self.fba
            + self.ads
            + self.returns
            + self.tax,
            2,
        )


class IpStatus(BaseModel):
    """IP 初筛结果；P0 来自 fixture，P2 再接真实商标/专利检索。"""

    trademark: Literal["CLEAR", "RISK", "UNKNOWN"] = "UNKNOWN"
    patent: Literal["CLEAR", "RISK", "UNKNOWN"] = "UNKNOWN"
    copyright: Literal["CLEAR", "RISK", "UNKNOWN"] = "UNKNOWN"
    design: Literal["CLEAR", "RISK", "UNKNOWN"] = "UNKNOWN"
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "UNKNOWN"] = "UNKNOWN"
    notes: str = Field(default="", max_length=1000)


class ProductBrief(BaseModel):
    """产品方案：Listing、图片、视频、审核的唯一事实源。"""

    brief_id: str = Field(min_length=1, max_length=64)
    task_id: str = Field(min_length=1, max_length=64)
    version: int = Field(default=1, ge=1)
    product_name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=100)
    platform: Platform
    target_market: str = Field(min_length=1, max_length=50)
    target_locale: str = Field(min_length=2, max_length=20)
    target_user: str = Field(min_length=1, max_length=300)
    usage_scenarios: list[str] = Field(min_length=1, max_length=10)
    core_selling_point: str = Field(min_length=1, max_length=300)
    secondary_points: list[str] = Field(min_length=3, max_length=5)
    selling_point_basis: list[str] = Field(default_factory=list, max_length=8)
    pain_points: list[str] = Field(default_factory=list, max_length=5)
    spec_table: dict[str, str] = Field(min_length=1)
    package_content: list[str] = Field(min_length=1)
    warranty: str = Field(default="", max_length=300)
    certifications: list[str] = Field(default_factory=list)
    forbidden_words: list[str] = Field(default_factory=list)
    usage_scope_confirmed: list[str] = Field(default_factory=list)
    cost_breakdown: CostBreakdown
    target_price: float = Field(gt=0)
    break_even_price: float = Field(gt=0)
    target_margin: float = Field(ge=0, le=1)
    moq: int = Field(ge=1)
    lead_time_days: int = Field(ge=1)
    ip_status: IpStatus = Field(default_factory=IpStatus)
    evidence_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_facts(self) -> "ProductBrief":
        if not self.spec_table:
            raise ValueError("spec_table 不能为空")
        if not self.core_selling_point.strip():
            raise ValueError("core_selling_point 不能为空")
        if self.break_even_price > self.target_price:
            raise ValueError("break_even_price 不能高于 target_price")
        return self

    def ensure_ready_for_listing(self) -> None:
        """Listing 创作前的硬拦截；缺关键字段直接报错，不允许模型猜。"""

        missing: list[str] = []
        if not self.core_selling_point.strip():
            missing.append("core_selling_point")
        if len(self.secondary_points) < 3:
            missing.append("secondary_points")
        if not self.spec_table:
            missing.append("spec_table")
        if not self.forbidden_words:
            missing.append("forbidden_words")
        if not self.usage_scope_confirmed:
            missing.append("usage_scope_confirmed")
        if not self.package_content:
            missing.append("package_content")
        if missing:
            raise ValueError(f"ProductBrief 缺少阻塞字段: {', '.join(missing)}")


class SupplierQuote(BaseModel):
    """供应商报价；P0 来自 fixture，P2 接 1688 CLI。"""

    supplier_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    price: float = Field(gt=0)
    currency: str = Field(default="CNY", min_length=3, max_length=3)
    moq: int = Field(ge=1)
    lead_time_days: int = Field(ge=1)
    shipping_cost: float = Field(ge=0)
    trust_score: float = Field(ge=0, le=1)
    verified: bool = False


class SupplierComparison(BaseModel):
    """供应商比价结果；P0 只读，不发询价/订单。"""

    quotes: list[SupplierQuote] = Field(min_length=1, max_length=10)
    recommended_supplier_id: str
    reason: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def validate_recommendation(self) -> "SupplierComparison":
        ids = {q.supplier_id for q in self.quotes}
        if self.recommended_supplier_id not in ids:
            raise ValueError("recommended_supplier_id 必须来自 quotes")
        return self


class MaterialNeed(BaseModel):
    """Listing 中的一处视觉需求。"""

    need_id: str = Field(min_length=1, max_length=64)
    excerpt: str = Field(min_length=1, max_length=500)
    query: str = Field(min_length=1, max_length=500)
    preferred_asset_types: list[str] = Field(default_factory=list, max_length=4)


class MaterialCandidate(BaseModel):
    """召回/精排后的一个素材候选。"""

    material_id: str = Field(min_length=1, max_length=64)
    asset_type: str = Field(min_length=1, max_length=64)
    score: float = Field(ge=0, le=1)
    tags: list[str] = Field(default_factory=list)


class MaterialMatch(BaseModel):
    """一个 need_id 的最终素材选择。"""

    need_id: str = Field(min_length=1, max_length=64)
    asset_type: str = Field(min_length=1, max_length=64)
    material_id: str | None = Field(default=None, max_length=64)
    rerank_score: float = Field(ge=0, le=1)
    status: Literal["MATCHED", "FALLBACK"] = "MATCHED"
    candidates: list[MaterialCandidate] = Field(default_factory=list, max_length=5)


class Claim(BaseModel):
    """Listing 中的一条声明；必须能绑定证据。"""

    claim_id: str = Field(min_length=1, max_length=64)
    field: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=2000)
    evidence_ids: list[str] = Field(default_factory=list)
    status: ClaimStatus = "UNVERIFIED"


class LintIssue(BaseModel):
    """程序 lint 输出，不依赖模型。"""

    code: str = Field(min_length=1, max_length=64)
    level: IssueLevel
    field: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=1000)
    rule_id: str | None = Field(default=None, max_length=100)


class ListingDraft(BaseModel):
    """Listing 草稿；每个卖点通过 Claim 绑定证据。"""

    draft_id: str = Field(min_length=1, max_length=64)
    task_id: str = Field(min_length=1, max_length=64)
    content_revision: int = Field(ge=1)
    platform: Platform
    locale: str = Field(min_length=2, max_length=20)
    title: str = Field(min_length=1, max_length=200)
    bullet_points: list[str] = Field(min_length=5, max_length=5)
    description: str = Field(min_length=1, max_length=8000)
    search_terms: str = Field(default="", max_length=1000)
    a_plus_outline: list[str] = Field(default_factory=list, max_length=10)
    claims: list[Claim] = Field(default_factory=list)
    lint_issues: list[LintIssue] = Field(default_factory=list)
    status: Literal["DRAFT", "LINT_FAILED", "READY_FOR_REVIEW"] = "DRAFT"

    @model_validator(mode="after")
    def validate_claims(self) -> "ListingDraft":
        unverified = [c.claim_id for c in self.claims if c.status == "UNVERIFIED"]
        has_error = any(i.level == "ERROR" for i in self.lint_issues)
        if has_error and self.status == "READY_FOR_REVIEW":
            raise ValueError("存在 ERROR lint 时不能标记 READY_FOR_REVIEW")
        if unverified and self.status == "READY_FOR_REVIEW":
            raise ValueError(f"存在未证实声明，不能进入审核: {', '.join(unverified)}")
        return self


class ReviewIssue(BaseModel):
    """审核问题；最终由程序路由到字段白名单和局部重写。"""

    issue_id: str = Field(min_length=1, max_length=64)
    issue_type: str = Field(min_length=1, max_length=100)
    level: IssueLevel
    target_field: str = Field(min_length=1, max_length=100)
    target_need_id: str | None = Field(default=None, max_length=64)
    responsible_node: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=1000)
    suggestion: str = Field(default="", max_length=1000)
    evidence_ids: list[str] = Field(default_factory=list)
    rule_id: str | None = Field(default=None, max_length=100)
    status: IssueStatus = "OPEN"


class GateResumePayload(BaseModel):
    """Gate 恢复入参；不同 Gate 的 payload 结构由各自节点校验。"""

    gate_code: GateCode
    action: GateAction
    operator: str = Field(min_length=1, max_length=100)
    reason: str = Field(default="", max_length=1000)
    payload: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_action(self) -> "GateResumePayload":
        if self.action in ("REJECT", "IGNORE") and not self.reason.strip():
            raise ValueError(f"{self.action} 必须填写 reason")
        if self.gate_code == "G1" and self.action == "APPROVE":
            if not self.payload.get("opportunity_id"):
                raise ValueError("G1 APPROVE 必须提供 opportunity_id")
        if self.gate_code == "G2" and self.action == "APPROVE":
            if not self.payload.get("brief_id"):
                raise ValueError("G2 APPROVE 必须提供 brief_id")
        if self.gate_code == "G3" and self.action == "APPROVE":
            if not self.payload.get("material_task_id"):
                raise ValueError("G3 APPROVE 必须提供 material_task_id")
        return self


class TaskInput(BaseModel):
    """创建任务入参。"""

    platform: Platform = "amazon"
    site: str = Field(default="US", min_length=1, max_length=20)
    locale: str = Field(default="en-US", min_length=2, max_length=20)
    category: str = Field(default="home", min_length=1, max_length=100)
    mode: TaskMode = "NEW_PRODUCT"
    product_name: str | None = Field(default=None, max_length=200)
    competitor_asins: list[str] = Field(default_factory=list, max_length=10)
