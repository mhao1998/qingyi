"""字段白名单局部重写，最多 3 轮。"""

from __future__ import annotations

from typing import Any

from ...domain.schemas import ListingDraft, ProductBrief, ReviewIssue
from ..listing.keyword_research import KeywordPlan
from . import reviewer


def _keyword_from_message(message: str) -> str | None:
    if "：" not in message:
        return None
    keyword = message.split("：", 1)[1].strip()
    return keyword or None


def rewrite_once(
    draft: ListingDraft,
    issues: list[ReviewIssue],
) -> tuple[ListingDraft, list[str]] | None:
    """只改问题指向的字段；没有可改字段时返回 None。"""

    bullets = list(draft.bullet_points)
    description = draft.description
    search_terms = draft.search_terms
    changes: list[str] = []

    for issue in issues:
        field = issue.target_field

        if field.startswith("bullet_points["):
            index = int(field.split("[")[1].rstrip("]")) - 1
            if 0 <= index < len(bullets) and "wear-resistant" in bullets[index].lower():
                bullets[index] = "600D OXFORD FABRIC: Thicker Oxford fabric for everyday storage."
                changes.append(field)

        if field == "description":
            new_description = description.replace("resists wear", "is designed for everyday use")
            new_description = new_description.replace("wear-resistant", "designed for everyday use")
            if new_description != description:
                description = new_description
                changes.append("description")

        if "未覆盖" in issue.message:
            keyword = _keyword_from_message(issue.message)
            if keyword and keyword.lower() not in description.lower():
                suffix = f" Also suitable for {keyword}."
                if len(description) + len(suffix) <= 7800:
                    description = description + suffix
                    changes.append("description")

        if len(search_terms.encode("utf-8")) > 250:
            search_terms = search_terms.encode("utf-8")[:250].decode("utf-8", "ignore")
            changes.append("search_terms")

    changes = list(dict.fromkeys(changes))
    if not changes:
        return None

    new_revision = draft.content_revision + 1
    claims = []
    for claim in draft.claims:
        text = claim.text
        if claim.field.startswith("bullet_points["):
            index = int(claim.field.split("[")[1].rstrip("]")) - 1
            if 0 <= index < len(bullets):
                text = bullets[index]
        elif claim.field == "description":
            text = description
        elif claim.field == "search_terms":
            text = search_terms
        claims.append(claim.model_copy(update={"text": text}))

    updated = draft.model_copy(
        update={
            "draft_id": f"draft_{draft.task_id}_r{new_revision}",
            "content_revision": new_revision,
            "bullet_points": bullets,
            "description": description,
            "search_terms": search_terms,
            "claims": claims,
            "lint_issues": [],
            "status": "DRAFT",
        }
    )
    return ListingDraft.model_validate(updated.model_dump()), changes


def rewrite_loop(
    task_id: str,
    draft: ListingDraft,
    brief: ProductBrief,
    rules: list[dict[str, Any]],
    keyword_plan: KeywordPlan,
    max_rounds: int = 3,
) -> tuple[ListingDraft, list[ReviewIssue], dict[str, Any], int, list[str]]:
    current = draft
    all_changes: list[str] = []
    rounds = 0

    for _ in range(max_rounds):
        issues, _ = reviewer.review(task_id, current, brief, rules, keyword_plan)
        if not issues:
            break
        rewritten = rewrite_once(current, issues)
        if rewritten is None:
            break
        current, changes = rewritten
        all_changes.extend(changes)
        rounds += 1

    final_issues, report = reviewer.review(task_id, current, brief, rules, keyword_plan)
    report["rewrite_rounds"] = rounds
    report["changed_fields"] = sorted(set(all_changes))
    return current, final_issues, report, rounds, sorted(set(all_changes))
