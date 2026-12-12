"""合规审核编排：规则 + 参数 + 证据 + IP + 语义。"""

from __future__ import annotations

import hashlib
from typing import Any

from ...db import get_conn
from ...domain.schemas import ListingDraft, ProductBrief, ReviewIssue
from ...services.evidence_service import validate_claims
from ..listing import image_lint, listing_lint, spec_consistency
from ..listing.keyword_research import KeywordPlan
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


def _main_image(task_id: str) -> dict[str, Any] | None:
    """取任务的主图：优先 need_hero / 白底素材，其次生成图。"""

    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT a.id, a.asset_type, a.object_key, a.width, a.height
            FROM material_match m
            JOIN material_asset a ON a.id = m.material_id
            WHERE m.task_id = ?
              AND a.asset_type IN (
                  'IMAGE_WHITE_BG', 'IMAGE_SCENE', 'IMAGE_SPEC',
                  'IMAGE_DETAIL', 'GENERATED_IMAGE'
              )
            ORDER BY
                CASE WHEN m.need_id = 'need_hero' THEN 0 ELSE 1 END,
                CASE a.asset_type
                    WHEN 'IMAGE_WHITE_BG' THEN 0
                    WHEN 'GENERATED_IMAGE' THEN 1
                    ELSE 2
                END,
                m.need_id
            LIMIT 1
            """,
            (task_id,),
        ).fetchone()
    if row is None:
        return None
    object_key = str(row["object_key"] or "")
    return {
        "id": row["id"],
        "asset_type": row["asset_type"],
        "width": row["width"],
        "height": row["height"],
        "path": image_lint.OBJECTS_DIR / object_key if object_key else None,
    }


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

    # 图片规则：主图尺寸用素材登记值，白底读实际文件
    image_issues, image_checked, image_no_data = image_lint.check(rules, _main_image(task_id))
    issues.extend(image_issues)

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
    enforced = set(listing_lint.applied_rules(rules)) | image_checked
    hit_ids = sorted({issue.rule_id for issue in deduped if issue.rule_id})
    no_data = image_no_data - enforced

    def _result(rule_id: str) -> str:
        if rule_id in hit_ids:
            return "hit"
        if rule_id in no_data:
            return "no_data"
        if rule_id in enforced:
            return "pass"
        return "manual"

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
                "result": _result(str(rule.get("id") or "")),
            }
            for rule in rules
        ],
        "rule_versions": sorted({_rule_version(rule) for rule in rules}),
        "rule_count": len(rules),
        "enforced_rule_count": len(enforced),
        "hit_rule_ids": hit_ids,
        "no_data_rule_ids": sorted(no_data),
    }
    return deduped, report
