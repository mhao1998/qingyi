"""参数一致性校验：文案里的数字必须能溯源到 spec_table。"""

from __future__ import annotations

import re

from ...domain.schemas import ListingDraft, LintIssue

NUMBER_RE = re.compile(r"(?<![A-Za-z0-9])\d+(?:\.\d+)?")


def check(draft: ListingDraft, spec_table: dict[str, str]) -> list[LintIssue]:
    issues: list[LintIssue] = []
    text = " ".join([draft.title, *draft.bullet_points, draft.description])

    allowed: set[str] = set()
    for value in spec_table.values():
        allowed.update(NUMBER_RE.findall(str(value)))

    for number in NUMBER_RE.findall(text):
        if number not in allowed:
            issues.append(LintIssue(
                code="UNSOURCED_NUMBER", level="ERROR", field="title/bullets/description",
                message=f"数字 {number} 无法在 spec_table 中溯源。",
            ))

    # 关键规格必须出现：容量和尺寸。
    for key, value in spec_table.items():
        if not any(marker in key.lower() for marker in ("容量", "尺寸", "capacity", "dimension")):
            continue
        numbers = NUMBER_RE.findall(str(value))
        if numbers and not all(number in text for number in numbers):
            issues.append(LintIssue(
                code="SPEC_NOT_MENTIONED", level="WARNING", field="title/bullets/description",
                message=f"规格「{key}={value}」未在文案中完整体现。",
            ))

    return issues
