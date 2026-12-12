"""Listing 硬规则校验：字符、禁词、关键词覆盖、语言和堆砌。"""

from __future__ import annotations

import re
from typing import Any

from ...domain.schemas import ListingDraft, LintIssue
from .keyword_research import KeywordPlan


def _find_rule(
    rules: list[dict[str, Any]],
    needle: str,
    rule_type: str | None = None,
) -> dict[str, Any] | None:
    for rule in rules:
        rule_id = (rule.get("id") or "").lower()
        if needle in rule_id and (rule_type is None or rule.get("rule_type") == rule_type):
            return rule
    return None


def _rule_limit(rule: dict[str, Any] | None) -> int | None:
    if not rule:
        return None
    try:
        return int(float(rule["value"]))
    except (TypeError, ValueError):
        return None


def _rule_id(rule: dict[str, Any] | None) -> str | None:
    return str(rule.get("id")) if rule else None


def _forbidden_words(rules: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """返回 (禁用词, 规则 ID)，命中时能回溯到规则库里的具体条目。"""

    words: list[tuple[str, str]] = []
    for rule in rules:
        if rule.get("rule_type") != "forbidden":
            continue
        for part in str(rule.get("value", "")).split(","):
            word = part.strip()
            if word:
                words.append((word, str(rule.get("id") or "")))
    return words


def applied_rules(rules: list[dict[str, Any]]) -> list[str]:
    """本 lint 真正会执行的规则 ID。

    image / gating / video / disclosure 这些类型目前只登记、不自动校验，
    审核报告里要单独标出来，避免把「没检查」显示成「通过」。
    """

    applied: list[str] = []
    for needle, rule_type in (
        ("title", "max_length"),
        ("bullet", "max_length"),
        ("bullets.count", "count"),
        ("search_terms", "max_bytes"),
        ("description", "max_length"),
    ):
        rule = _find_rule(rules, needle, rule_type)
        if _rule_limit(rule):
            applied.append(str(rule.get("id")))
    applied.extend(rule_id for _, rule_id in _forbidden_words(rules) if rule_id)
    return sorted(set(applied))


def check(
    draft: ListingDraft,
    rules: list[dict[str, Any]],
    plan: KeywordPlan,
    locale: str = "en-US",
) -> list[LintIssue]:
    issues: list[LintIssue] = []
    text = " ".join([draft.title, *draft.bullet_points, draft.description])

    title_rule = _find_rule(rules, "title", "max_length")
    title_limit = _rule_limit(title_rule)
    if title_limit and len(draft.title) > title_limit:
        issues.append(LintIssue(
            code="TITLE_TOO_LONG", level="ERROR", field="title",
            message=f"标题 {len(draft.title)} 字符，超过平台上限 {title_limit}。",
            rule_id=_rule_id(title_rule),
        ))

    bullet_rule = _find_rule(rules, "bullet", "max_length")
    bullet_limit = _rule_limit(bullet_rule)
    if bullet_limit:
        for index, bullet in enumerate(draft.bullet_points, start=1):
            if len(bullet) > bullet_limit:
                issues.append(LintIssue(
                    code="BULLET_TOO_LONG", level="ERROR", field=f"bullet_points[{index}]",
                    message=f"第 {index} 条五点 {len(bullet)} 字符，超过平台上限 {bullet_limit}。",
                    rule_id=_rule_id(bullet_rule),
                ))

    count_rule = _find_rule(rules, "bullets.count", "count")
    count_limit = _rule_limit(count_rule)
    if count_limit and len(draft.bullet_points) != count_limit:
        issues.append(LintIssue(
            code="BULLET_COUNT_MISMATCH", level="ERROR", field="bullet_points",
            message=f"五点 {len(draft.bullet_points)} 条，平台要求 {count_limit} 条。",
            rule_id=_rule_id(count_rule),
        ))

    search_rule = _find_rule(rules, "search_terms", "max_bytes")
    search_limit = _rule_limit(search_rule)
    if search_limit:
        size = len(draft.search_terms.encode("utf-8"))
        if size > search_limit:
            issues.append(LintIssue(
                code="SEARCH_TERMS_TOO_LONG", level="ERROR", field="search_terms",
                message=f"Search Terms {size} 字节，超过平台上限 {search_limit}。",
                rule_id=_rule_id(search_rule),
            ))

    description_rule = _find_rule(rules, "description", "max_length")
    description_limit = _rule_limit(description_rule)
    if description_limit and len(draft.description) > description_limit:
        issues.append(LintIssue(
            code="DESCRIPTION_TOO_LONG", level="ERROR", field="description",
            message=f"商品描述 {len(draft.description)} 字符，超过平台上限 {description_limit}。",
            rule_id=_rule_id(description_rule),
        ))

    for word, rule_id in _forbidden_words(rules):
        if re.search(r"\b" + re.escape(word) + r"\b", text, re.IGNORECASE):
            issues.append(LintIssue(
                code="FORBIDDEN_WORD", level="ERROR", field="title/bullets/description",
                message=f"命中平台禁用词：{word}",
                rule_id=rule_id or None,
            ))

    if locale.lower().startswith("en") and re.search(r"[\u4e00-\u9fff]", text):
        issues.append(LintIssue(
            code="LOCALE_MISMATCH", level="ERROR", field="title/bullets/description",
            message="英文站点文案中出现中文字符。",
        ))

    if re.search(r"[\U0001F300-\U0001FAFF]", text):
        issues.append(LintIssue(
            code="EMOJI_NOT_ALLOWED", level="ERROR", field="title/bullets/description",
            message="文案中出现表情符号。",
        ))

    title_words = re.findall(r"[A-Za-z]{4,}", draft.title.lower())
    duplicated = {word for word in title_words if title_words.count(word) >= 3}
    if duplicated:
        issues.append(LintIssue(
            code="KEYWORD_STUFFING", level="WARNING", field="title",
            message=f"标题中重复词过多：{', '.join(sorted(duplicated))}",
        ))

    lower_text = text.lower()
    if plan.primary:
        first = plan.primary[0]["keyword"]
        if first.lower() not in draft.title.lower():
            issues.append(LintIssue(
                code="PRIMARY_KEYWORD_MISSING_TITLE", level="ERROR", field="title",
                message=f"主关键词未出现在标题：{first}",
            ))
        for item in plan.primary[1:]:
            if item["keyword"].lower() not in lower_text:
                issues.append(LintIssue(
                    code="PRIMARY_KEYWORD_MISSING", level="WARNING", field="title/bullets/description",
                    message=f"主关键词未覆盖：{item['keyword']}",
                ))
    for item in plan.secondary:
        if item["keyword"].lower() not in lower_text:
            issues.append(LintIssue(
                code="SECONDARY_KEYWORD_MISSING", level="WARNING", field="bullets/description",
                message=f"副词未覆盖：{item['keyword']}",
            ))

    return issues
