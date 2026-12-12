"""合规审核编排：规则 + 参数 + 证据 + IP + 语义。"""

from __future__ import annotations

import hashlib
from typing import Any

from ...domain.schemas import ListingDraft, ProductBrief, ReviewIssue
from ...services.evidence_service import validate_claims
from ..listing.keyword_research import KeywordPlan
from ..listing import listing_lint, spec_consistency
from . import ip_screening, semantic_review


def _from_lint(
    code: str,
    level: str,
    field: str,
    message: str,
    issue_type: str,
    rule_id: str | None = None,
) -> ReviewIssue:
    suffix = hashlib.sha1(message.encode("utf-8")).hexdigest()[:8]
    return ReviewIssue(
        issue_id=f"issue_{code[:20]}_{suffix}",
        issue_type=issue_type,
        level=level,
        target_field=field,
        responsible_node="listing_creation",
        message=message,
        suggestion="",
        evidence_ids=[],
        rule_id=rule_id,
    )


def _rule_version(rule: dict[str, Any]) -> int:
    try:
        return int(rule.get("version") or 1)
    except (TypeError, ValueError):
        return 1


def review(
    task_id: str,
    draft: ListingDraft,
    brief: ProductBrief,
    rules: list[dict[str, Any]],
    keyword_plan: KeywordPlan,
) -> tuple[list[ReviewIssue], dict[str, Any]]:
    issues: list[ReviewIssue] = []

    for item in listing_lint.check(draft, rules, keyword_plan, brief.target_locale):
        issues.append(
            _from_lint(item.code, item.level, item.field, item.message, "RULE", item.rule_id)
        )
    for item in spec_consistency.check(draft, brief.spec_table):
        issues.append(_from_lint(item.code, item.level, item.field, item.message, "SPEC"))
    for item in validate_claims(task_id, draft.claims):
        issues.append(_from_lint(item.code, item.level, item.field, item.message, "EVIDENCE"))
    issues.extend(ip_screening.check(draft))
    issues.extend(semantic_review.check(draft))

    deduped: list[ReviewIssue] = []
    seen: set[tuple[str, str, str, str]] = set()
    for issue in issues:
        key = (issue.issue_type, issue.level, issue.target_field, issue.message)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(issue)

    errors = sum(1 for issue in deduped if issue.level == "ERROR")
    warnings = sum(1 for issue in deduped if issue.level == "WARNING")
    status = "ERROR" if errors else ("WARNING" if warnings else "PASSED")
    enforced = set(listing_lint.applied_rules(rules))
    report = {
        "status": status,
        "error_count": errors,
        "warning_count": warnings,
        "issue_count": len(deduped),
        "issue_types": sorted({issue.issue_type for issue in deduped}),
        "summary": f"{errors} 个 ERROR，{warnings} 个 WARNING。",
        # 规则快照：让「审核结论」能回答这次到底按哪几条规则审的
        "platform": brief.platform,
        "rules": [
            {
                "id": str(rule.get("id") or ""),
                "type": str(rule.get("rule_type") or ""),
                "value": str(rule.get("value") or ""),
                "version": _rule_version(rule),
                "verified_at": rule.get("verified_at"),
                "source": rule.get("source"),
                "enforced": str(rule.get("id") or "") in enforced,
            }
            for rule in rules
        ],
        "rule_versions": sorted({_rule_version(rule) for rule in rules}),
        "rule_count": len(rules),
        "enforced_rule_count": len(enforced),
        "hit_rule_ids": sorted({issue.rule_id for issue in deduped if issue.rule_id}),
    }
    return deduped, report
