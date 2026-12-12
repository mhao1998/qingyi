"""语义审核：P0 用确定性规则模拟 LLM 审核，P1 接真实模型。"""

from __future__ import annotations

from ...domain.schemas import ListingDraft, ReviewIssue


def check(draft: ListingDraft) -> list[ReviewIssue]:
    text = " ".join([draft.title, *draft.bullet_points, draft.description]).lower()
    issues: list[ReviewIssue] = []

    for index, bullet in enumerate(draft.bullet_points, start=1):
        if "wear-resistant" in bullet.lower():
            issues.append(
                ReviewIssue(
                    issue_id=f"issue_semantic_wear_bullet_{index}",
                    issue_type="SEMANTIC",
                    level="WARNING",
                    target_field=f"bullet_points[{index}]",
                    responsible_node="listing_creation",
                    message="对比性耐用声明缺少测试报告，建议改为自有事实表述。",
                    suggestion="改为 'Thicker Oxford fabric for everyday storage'。",
                    evidence_ids=[],
                )
            )
            break

    if "resists wear" in draft.description.lower():
        issues.append(
            ReviewIssue(
                issue_id="issue_semantic_wear_description",
                issue_type="SEMANTIC",
                level="WARNING",
                target_field="description",
                responsible_node="listing_creation",
                message="'resists wear' 缺少测试报告支撑，建议软化。",
                suggestion="改为 'is designed for everyday use'。",
                evidence_ids=[],
            )
        )

    if "100%" in text:
        issues.append(
            ReviewIssue(
                issue_id="issue_semantic_absolute",
                issue_type="SEMANTIC",
                level="WARNING",
                target_field="title/bullets/description",
                responsible_node="listing_creation",
                message="出现 100% 绝对化表述，需要证据或删除。",
                suggestion="删除绝对化比例，改为可验证描述。",
                evidence_ids=[],
            )
        )

    for word in ("cures", "prevents", "medical"):
        if word in text:
            issues.append(
                ReviewIssue(
                    issue_id=f"issue_semantic_medical_{word}",
                    issue_type="SEMANTIC",
                    level="ERROR",
                    target_field="title/bullets/description",
                    responsible_node="listing_creation",
                    message=f"出现医疗/功效声明：{word}",
                    suggestion="删除医疗功效表述，改为使用场景描述。",
                    evidence_ids=[],
                )
            )

    return issues
