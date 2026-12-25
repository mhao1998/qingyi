"""父图节点。

Phase 4 起，选品洞察和产品方案改为调用真实 Skill：
- market_research：市场容量、价格带、集中度；
- competitor_analysis：竞品价格/评分/卖点/弱点；
- review_insight：差评归因与差异化空间；
- product_strategy：成本、定价、供应商比价、ProductBrief。

Listing 创作、素材匹配、合规审核仍是 Phase 5-8 的占位实现。
"""

from __future__ import annotations

import time
from functools import wraps
from typing import Any, Callable

from ..domain.schemas import (
    CostBreakdown,
    ListingDraft,
    OpportunityCard,
    OpportunityScore,
    ProductBrief,
)
from ..services.evidence_service import validate_claims
from ..services import shopee_market, tool_runner
from ..services.zhixia import ZhixiaError
from ..skills.compliance import rewriter, tools as compliance_tools
from ..skills.listing import keyword_research, listing_creative, listing_lint, spec_consistency
from ..skills.listing import tools as listing_tools
from ..skills.selection import (
    competitor_analysis,
    market_research,
    market_source,
    product_strategy,
    review_insight,
    selling_points,
    trial_data,
)
from ..skills.selection.common import format_fact, make_evidence
from . import repository as repo
from .gates import execute_gate
from .state import ListingTaskState


def _node_event(node_name: str) -> Callable:
    """给普通节点统一记录开始/结束/异常；Gate 节点不能套，否则会吞掉 interrupt。"""

    def decorator(fn: Callable[[ListingTaskState], dict]) -> Callable:
        @wraps(fn)
        def wrapper(state: ListingTaskState) -> dict:
            task_id = state["task_id"]
            started = time.perf_counter()
            repo.record_event(task_id, node_name, "NODE_STARTED", "RUNNING")
            try:
                result = fn(state)
                if node_name == "selection_insight":
                    from ..services.agent_profiles import suggest
                    note = suggest("selection", {k:state.get(k) for k in ("product_name","category","site")} | {"candidates": result.get("opportunity_candidates",[])[:3]})
                    if note: result["selection_advice"] = note
                duration = int((time.perf_counter() - started) * 1000)
                repo.record_event(
                    task_id,
                    node_name,
                    "NODE_COMPLETED",
                    "SUCCESS",
                    output_summary=str(result)[:500],
                    duration_ms=duration,
                )
                return result
            except Exception as exc:
                duration = int((time.perf_counter() - started) * 1000)
                repo.record_event(
                    task_id,
                    node_name,
                    "NODE_FAILED",
                    "FAILED",
                    error=str(exc)[:1000],
                    duration_ms=duration,
                )
                return {
                    "status": "FAILED",
                    "current_node": node_name,
                    "error_summary": f"{node_name}: {exc}",
                }

        return wrapper

    return decorator


def _shopee_market_snapshot(state: ListingTaskState) -> dict[str, Any] | None:
    """选品洞察节点的可选增强：站点属于 Shopee 时拉取知虾市场快照。

    失败不影响主链路：数据源不可用时返回 None，机会卡仍按本地证据生成。
    """

    site = str(state.get("site") or "").strip().lower()
    if site not in shopee_market.SHOPEE_SITES:
        return None
    try:
        return shopee_market.market_snapshot(site)
    except ZhixiaError:
        return None


def _candidate_selection(state: ListingTaskState, candidate: dict[str, Any]) -> dict:
    task_id = state["task_id"]
    manual = candidate.get("source") == "MANUAL"
    price = float(candidate.get("price") or 0) or 1.0
    symbol = {"USD": "$", "THB": "฿", "CNY": "¥"}.get(candidate.get("currency") or "USD", "$")
    evidence = make_evidence(
        task_id,
        f"candidate_{candidate['id']}",
        "OWN_FACT",
        candidate.get("url") or "",
        "candidate snapshot",
        "candidate page",
        f"{candidate.get('title')} | {candidate.get('price')} {candidate.get('currency')} | {candidate.get('category')}",
        confidence=0.8,
    )
    repo.upsert_evidence(task_id, evidence)
    card = OpportunityCard(
        opportunity_id=f"opp_{candidate['id']}",
        product_id=candidate["id"],
        product_name=str(candidate.get("title") or candidate["id"])[:200],
        category=str(candidate.get("category") or state.get("category") or "general")[:100],
        platform=state.get("platform", "amazon"),
        site=state.get("site", "US"),
        score=OpportunityScore(
            demand=6.0,
            competition=5.0,
            profit=7.0,
            differentiation=5.0,
            supply=5.0,
            ip_risk=8.0,
            overall=6.5,
        ),
        price_band=(
            f"{symbol}{price * 0.9:.0f}-{symbol}{price * 1.1:.0f}" if not manual else "待补充"
        ),
        estimated_margin=0.35 if not manual else 0.0,
        evidence_ids=[evidence["evidence_id"]],
        risks=(
            ["候选数据仅含标题/价格/类目", "缺竞品与评论证据", "卖点与规格需人工补充"]
            if not manual
            else ["手工任务：成本、目标价与卖点需人工补充", "缺竞品与评论证据", "素材需人工提供"]
        ),
        recommended_action="WATCH",
    )
    return {
        "opportunity_candidates": [card.model_dump(mode="json")],
        "shopee_market": _shopee_market_snapshot(state),
        "content_revision": 0,
        "status": "RUNNING",
        "current_node": "selection_insight",
    }


def _candidate_brief(state: ListingTaskState, candidate: dict[str, Any]) -> dict:
    task_id = state["task_id"]
    selected = state.get("selected_opportunity") or {}
    evidence_ids = list(selected.get("evidence_ids") or [])
    manual = candidate.get("source") == "MANUAL"
    price = float(candidate.get("price") or 0) or 1.0
    title = str(candidate.get("title") or "Candidate product")[:200]
    category = str(candidate.get("category") or "General")[:100]
    import re as _re

    specs: dict[str, str] = {}
    capacity = _re.search(r"(\d+(?:\.\d+)?)\s*(L|升|ml|ML)", title)
    if capacity:
        specs["容量"] = capacity.group(0)
    size = _re.search(r"(\d+\s*[x×*]\s*\d+(?:\s*[x×*]\s*\d+)?\s*(?:cm|CM|英寸|mm))", title)
    if size:
        specs["尺寸"] = size.group(1)
    if not specs:
        specs["来源"] = "候选商品页"
    if manual:
        specs["成本与目标价"] = "待人工补充"
        specs["材质与承重"] = "待人工补充"

    # 候选/手工任务没有竞品与评论数据源：优先读本地导入，没有就用试用样本
    product_stub = {"id": f"trial_{candidate.get('id') or task_id}", "name": title}
    competitors, reviews, source_note = market_source.load_inputs(candidate)
    market = market_research.analyze(task_id, product_stub, competitors)
    competitor = competitor_analysis.analyze(task_id, product_stub, competitors, reviews)
    review = review_insight.analyze(task_id, product_stub, reviews)
    for evidence in (market.evidence, competitor.evidence, review.evidence):
        repo.upsert_evidence(task_id, evidence)
    target_user, scenarios = trial_data.audience(title, category)
    core = f"{title}（候选页信息，核心卖点待供应商确认）"[:300]
    plan = selling_points.build(
        core,
        ["候选页信息：标题、类目与价格可核对", "试用样本：竞品痛点已写进卖点", "规格与包装清单待供应商确认"],
        review,
        competitor,
    )
    basis = [source_note, *plan.basis]
    if manual:
        basis.append("手工任务：成本与规格仍需人工补充")
    trial_evidence_ids = [market.evidence_id, competitor.evidence_id, review.evidence_id]
    for evidence_id in trial_evidence_ids:
        if evidence_id not in evidence_ids:
            evidence_ids.append(evidence_id)
    brief = ProductBrief(
        brief_id=f"brief_{task_id}_candidate_v1",
        task_id=task_id,
        product_name=title,
        category=category,
        platform=state.get("platform", "amazon"),
        target_market=state.get("site", "US"),
        target_locale=state.get("locale", "en-US"),
        target_user=target_user,
        usage_scenarios=scenarios,
        core_selling_point=plan.core,
        secondary_points=plan.secondary,
        selling_point_basis=basis,
        pain_points=plan.pains,
        spec_table=specs,
        package_content=["1 x 商品"],
        forbidden_words=["best", "#1", "100%"],
        usage_scope_confirmed=scenarios,
        cost_breakdown=CostBreakdown(
            product=round(price * 0.35, 2),
            shipping=round(price * 0.10, 2),
            commission=round(price * 0.15, 2),
            fba=0,
            ads=round(price * 0.10, 2),
            returns=0,
            tax=0,
        ),
        target_price=price,
        break_even_price=round(price * 0.7, 2),
        target_margin=0.35,
        moq=100,
        lead_time_days=15,
        evidence_ids=evidence_ids,
    )
    brief.ensure_ready_for_listing()
    return {
        "product_brief": brief.model_dump(mode="json"),
        "supplier_comparison": {"suppliers": [], "note": "candidate mode"},
        "status": "RUNNING",
        "current_node": "product_brief",
    }


@_node_event("selection_insight")
def selection_insight(state: ListingTaskState) -> dict:
    """选品洞察：真实计算市场、竞品、评论和利润，输出机会卡。"""

    candidate = state.get("candidate")
    if candidate:
        return _candidate_selection(state, candidate)

    products = repo.get_products()
    if not products:
        raise ValueError("没有商品 fixture，请先执行 py -3.11 -m app.seed")

    task_id = state["task_id"]
    platform = state.get("platform", "amazon")
    quotes_raw = repo.get_supplier_quotes_all()
    evidence_items: list[dict[str, Any]] = []
    cards: list[OpportunityCard] = []

    for product in products:
        competitors = repo.get_competitors(product["id"])
        if not competitors:
            continue
        reviews = repo.get_reviews_for_product(product["id"])
        facts = repo.get_product_facts(product["id"])

        market = market_research.analyze(task_id, product, competitors)
        competitor = competitor_analysis.analyze(task_id, product, competitors, reviews)
        review = review_insight.analyze(task_id, product, reviews)
        evaluation = product_strategy.evaluate(
            task_id, product, facts, market, competitor, review, quotes_raw
        )

        evidence_items.extend(
            [market.evidence, competitor.evidence, review.evidence, evaluation.supplier_evidence]
        )

        differentiation = round(
            (competitor.differentiation_score + review.differentiation_score) / 2, 2
        )
        overall = round(
            market.demand_score * 0.20
            + market.competition_score * 0.15
            + evaluation.profit_score * 0.25
            + differentiation * 0.20
            + evaluation.supply_score * 0.10
            + evaluation.ip_risk_score * 0.10,
            2,
        )
        action = "GO" if overall >= 8.0 else ("WATCH" if overall >= 7.0 else "NO_GO")

        cards.append(
            OpportunityCard(
                opportunity_id=f"opp_{product['id']}",
                product_id=product["id"],
                product_name=f"{product.get('brand') or ''} {product['name']}".strip(),
                category=product.get("category") or state.get("category", "home"),
                platform=platform,
                site=state.get("site", "US"),
                score=OpportunityScore(
                    demand=market.demand_score,
                    competition=market.competition_score,
                    profit=evaluation.profit_score,
                    differentiation=differentiation,
                    supply=evaluation.supply_score,
                    ip_risk=evaluation.ip_risk_score,
                    overall=overall,
                ),
                price_band=market.price_band,
                estimated_margin=evaluation.net_margin,
                evidence_ids=[
                    market.evidence_id,
                    competitor.evidence_id,
                    review.evidence_id,
                    evaluation.supplier_evidence_id,
                ],
                risks=list(dict.fromkeys(competitor.risks + review.risks))[:3],
                recommended_action=action,
            )
        )

    if not cards:
        raise ValueError("没有可用竞品数据，无法生成机会卡")

    # 第三个候选：80L 变体机会，固定基于收纳盒商品做 what-if，明确标记需要补供应链报价。
    base = next((card for card in cards if "box" in card.product_name.lower()), cards[0])
    variant_score = OpportunityScore(
        demand=min(10.0, base.score.demand + 0.2),
        competition=max(0.0, base.score.competition - 0.4),
        profit=min(10.0, base.score.profit + 0.1),
        differentiation=max(0.0, base.score.differentiation - 0.2),
        supply=max(0.0, base.score.supply - 0.3),
        ip_risk=base.score.ip_risk,
        overall=0.0,
    )
    variant_overall = round(
        variant_score.demand * 0.20
        + variant_score.competition * 0.15
        + variant_score.profit * 0.25
        + variant_score.differentiation * 0.20
        + variant_score.supply * 0.10
        + variant_score.ip_risk * 0.10,
        2,
    )
    variant_score = variant_score.model_copy(update={"overall": variant_overall})
    cards.append(
        OpportunityCard(
            opportunity_id="opp_variant_80l",
            product_id=base.product_id,
            product_name="Foldable Storage Box 80L",
            category=base.category,
            platform=base.platform,
            site=base.site,
            score=variant_score,
            price_band="$30-$40",
            estimated_margin=min(0.99, round(base.estimated_margin + 0.01, 4)),
            evidence_ids=base.evidence_ids,
            risks=base.risks + ["变体机会：需补充 80L 供应链报价和承重测试"],
            recommended_action="WATCH",
        )
    )

    for evidence in evidence_items:
        repo.upsert_evidence(task_id, evidence)

    cards.sort(key=lambda item: item.score.overall, reverse=True)
    return {
        "opportunity_candidates": [item.model_dump(mode="json") for item in cards],
        "shopee_market": _shopee_market_snapshot(state),
        "content_revision": 0,
        "status": "RUNNING",
        "current_node": "selection_insight",
    }


@_node_event("product_brief")
def product_brief(state: ListingTaskState) -> dict:
    """产品方案：用选中的机会和真实数据生成 ProductBrief + 供应商比价。"""

    candidate = state.get("candidate")
    if candidate:
        return _candidate_brief(state, candidate)

    task_id = state["task_id"]
    selected = state.get("selected_opportunity") or {}
    product_id = selected.get("product_id")
    product = repo.get_product(product_id) if product_id else None
    if product is None:
        products = repo.get_products()
        if not products:
            raise ValueError("没有商品 fixture，请先执行 py -3.11 -m app.seed")
        product = products[0]

    platform = state.get("platform", "amazon")
    competitors = repo.get_competitors(product["id"])
    reviews = repo.get_reviews_for_product(product["id"])
    facts = repo.get_product_facts(product["id"])
    quotes_raw = repo.get_supplier_quotes_all()
    rules = repo.get_compliance_rules(platform)

    market = market_research.analyze(task_id, product, competitors)
    competitor = competitor_analysis.analyze(task_id, product, competitors, reviews)
    review = review_insight.analyze(task_id, product, reviews)
    evaluation = product_strategy.evaluate(
        task_id, product, facts, market, competitor, review, quotes_raw
    )

    fact_quote = "; ".join(
        f"{row['name']}={format_fact(str(row['value']), row.get('unit'))}" for row in facts
    )
    fact_evidence = make_evidence(
        task_id,
        f"fact_{product['id']}",
        "OWN_FACT",
        f"fixture://product/{product['id']}",
        "2026-11-30",
        "product fact sheet",
        fact_quote,
        confidence=1.0,
    )
    for evidence in (
        market.evidence,
        competitor.evidence,
        review.evidence,
        evaluation.supplier_evidence,
        fact_evidence,
    ):
        repo.upsert_evidence(task_id, evidence)

    brief, comparison = product_strategy.build_brief(
        task_id=task_id,
        product=product,
        facts=facts,
        market=market,
        competitor=competitor,
        review=review,
        evaluation=evaluation,
        rules=rules,
        platform=platform,
        site=state.get("site", "US"),
        locale=state.get("locale", "en-US"),
    )

    brief = brief.model_copy(
        update={"evidence_ids": [*brief.evidence_ids, fact_evidence["evidence_id"]]}
    )
    brief.ensure_ready_for_listing()

    return {
        "product_brief": brief.model_dump(mode="json"),
        "supplier_comparison": comparison.model_dump(mode="json"),
        "status": "RUNNING",
        "current_node": "product_brief",
    }


def _listing_issues(
    task_id: str,
    draft: ListingDraft,
    brief: ProductBrief,
    rules: list[dict[str, Any]],
    plan: Any,
) -> list[Any]:
    issues: list[Any] = []
    issues.extend(listing_lint.check(draft, rules, plan, brief.target_locale))
    issues.extend(spec_consistency.check(draft, brief.spec_table))
    issues.extend(validate_claims(task_id, draft.claims))
    return issues


@_node_event("listing_creation")
def listing_creation(state: ListingTaskState) -> dict:
    """Listing 创作：关键词分层 + 文案生成 + 模型自查（lint / 覆盖 / 局部改写）。"""

    task_id = state["task_id"]
    brief_raw = state.get("product_brief")
    if not brief_raw:
        raise ValueError("缺少 product_brief")
    brief = ProductBrief.model_validate(brief_raw)
    brief.ensure_ready_for_listing()

    product_id = (state.get("selected_opportunity") or {}).get("product_id") or "prod_box_001"
    candidate = state.get("candidate")
    if candidate:
        keywords = list(candidate.get("keywords") or [])
        if not keywords:
            keywords = [{"keyword": str(candidate.get("title") or product_id)[:80], "search_volume": 100, "supply_demand": 1, "growth": 0}]
    else:
        keywords = repo.get_keywords(product_id)
    if not keywords:
        raise ValueError(f"没有 {product_id} 的关键词 fixture")
    rules = repo.get_compliance_rules(brief.platform)

    plan = keyword_research.plan(keywords)
    revision = int(state.get("content_revision") or 0) + 1
    draft = listing_creative.create(task_id, brief, plan, revision)
    lint_issues = _listing_issues(task_id, draft, brief, rules, plan)

    # 模型自查：lint、关键词覆盖、局部改写都是工具，调不调、调到哪一步由模型决定
    self_check: dict[str, Any] | None = None
    if tool_runner.available("listing"):
        tools, holder = listing_tools.build_tools(task_id, brief, draft, rules, plan)
        outcome = tool_runner.run(
            task_id,
            "listing_creation",
            "你在给 Listing 做自查：可以看 lint、看关键词覆盖，需要时做一轮局部改写，没问题就 finish。",
            tools,
            profile="listing",
        )
        if holder["draft"] is not draft:
            draft = holder["draft"]
            lint_issues = _listing_issues(task_id, draft, brief, rules, plan)
        self_check = {
            "rounds": outcome["rounds"],
            "tools": outcome["tools"],
            "changed_fields": holder["changed_fields"],
            "errors_before": holder["errors_before"],
            "errors_after": holder["errors_after"],
        }

    has_error = any(issue.level == "ERROR" for issue in lint_issues)
    status = "LINT_FAILED" if has_error else "READY_FOR_REVIEW"
    draft = draft.model_copy(update={"lint_issues": lint_issues, "status": status})
    draft = ListingDraft.model_validate(draft.model_dump())
    repo.upsert_listing_draft(draft.model_dump(mode="json"))

    result = {
        "listing_draft": draft.model_dump(mode="json"),
        "listing_self_check": self_check,
        "content_revision": draft.content_revision,
        "current_node": "listing_creation",
    }
    if has_error:
        result.update({"status": "FAILED", "error_summary": "listing_lint_failed"})
    else:
        result.update({"status": "RUNNING"})
    return result


@_node_event("compliance_review")
def compliance_review(state: ListingTaskState) -> dict:
    """合规审核：规则 + 参数 + 证据 + IP + 语义 + 局部重写。"""

    task_id = state["task_id"]
    product_id = (state.get("selected_opportunity") or {}).get("product_id") or "prod_box_001"
    brief_raw = state.get("product_brief")
    draft_raw = state.get("listing_draft")
    if not brief_raw or not draft_raw:
        raise ValueError("缺少 product_brief 或 listing_draft")

    brief = ProductBrief.model_validate(brief_raw)
    draft = ListingDraft.model_validate(draft_raw)
    rules = repo.get_compliance_rules(brief.platform)
    candidate = state.get("candidate") or {}
    keywords = list(candidate.get("keywords") or [])
    if not keywords:
        keywords = repo.get_keywords(product_id)
    if not keywords:
        keywords = [
            {
                "keyword": brief.product_name[:80],
                "search_volume": 100,
                "supply_demand": 1,
                "growth": 0,
            }
        ]
    plan = keyword_research.plan(keywords)

    final_draft, issues, report, rounds, changes = rewriter.rewrite_loop(
        task_id, draft, brief, rules, plan
    )

    # 规则重写后仍有问题：模型可以查明细，判断自动改写解决不了就升级人工
    escalated = False
    tool_rounds = 0
    if tool_runner.available("compliance"):
        tools, holder = compliance_tools.build_tools(task_id, issues, report)
        outcome = tool_runner.run(
            task_id,
            "compliance_review",
            "你在收尾合规审核：可以列出未解决问题确认风险，只有仍有 ERROR 且规则改写消除不了时才升级人工，否则 finish。",
            tools,
            profile="compliance",
        )
        escalated = bool(holder["escalated"])
        tool_rounds = outcome["rounds"]
        if holder["reason"]:
            report["escalation_reason"] = holder["reason"]
    report["escalated"] = escalated
    report["tool_rounds"] = tool_rounds

    final_status = "READY_FOR_REVIEW" if report["status"] != "ERROR" else "LINT_FAILED"
    final_draft = final_draft.model_copy(update={"status": final_status})
    final_draft = ListingDraft.model_validate(final_draft.model_dump())

    run_id = f"review_{task_id}_r{final_draft.content_revision}"
    report.update(
        {
            "review_run_id": run_id,
            "content_revision": final_draft.content_revision,
            "rewrite_rounds": rounds,
            "changed_fields": changes,
        }
    )
    repo.upsert_review_run(run_id, task_id, final_draft.content_revision, report["status"])
    for issue in issues:
        repo.upsert_review_issue(
            {
                "issue_id": issue.issue_id,
                "review_run_id": run_id,
                "task_id": task_id,
                **issue.model_dump(mode="json"),
            }
        )
    repo.upsert_compliance_report(run_id, task_id, final_draft.content_revision, report)
    repo.upsert_listing_draft(final_draft.model_dump(mode="json"))

    return {
        "listing_draft": final_draft.model_dump(mode="json"),
        "content_revision": final_draft.content_revision,
        "review_issues": [issue.model_dump(mode="json") for issue in issues],
        "review_status": report["status"],
        "review_escalated": escalated,
        "compliance_report": report,
        "status": "RUNNING",
        "current_node": "compliance_review",
    }


@_node_event("finalize")
def finalize(state: ListingTaskState) -> dict:
    task_id = state["task_id"]
    repo.update_task(task_id, "COMPLETED", "FINALIZED")
    return {
        "status": "COMPLETED",
        "current_node": "FINALIZED",
        "gate_status": "DONE",
    }


# Gate 节点：不套 @_node_event，避免把 interrupt 当异常捕获。
def gate_g1(state: ListingTaskState) -> dict:
    return execute_gate(state, "G1", "请确认选题：选择一个机会并填写理由。")


def gate_g2(state: ListingTaskState) -> dict:
    return execute_gate(state, "G2", "请确认方案：确认 brief、价格、成本和预算。")


def gate_g3(state: ListingTaskState) -> dict:
    return execute_gate(state, "G3", "请确认素材任务：素材已落库且文件可读。")


def gate_g4(state: ListingTaskState) -> dict:
    return execute_gate(state, "G4", "请做内容审核：批准、修改或知情忽略。")
