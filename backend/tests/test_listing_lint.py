"""Listing lint 的单元测试：重点覆盖卖点条数这类自动校验规则。"""

from __future__ import annotations

import unittest

from app.domain.schemas import ListingDraft
from app.skills.listing.keyword_research import plan as keyword_plan
from app.skills.listing.listing_lint import applied_rules, check


def make_draft(bullets: list[str]) -> ListingDraft:
    return ListingDraft(
        draft_id="draft_t",
        task_id="task_t",
        content_revision=1,
        platform="amazon",
        locale="en-US",
        title="Storage Box",
        bullet_points=bullets,
        description="desc",
        search_terms="box",
        a_plus_outline=[],
        claims=[],
        lint_issues=[],
        status="DRAFT",
    )


COUNT_RULE = {
    "id": "amazon.us.listing.bullets.count",
    "rule_type": "count",
    "value": "5",
}
FOUR_RULE = {**COUNT_RULE, "value": "4"}
FIVE_BULLETS = ["a", "b", "c", "d", "e"]


class BulletCountRuleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = keyword_plan(
            [{"keyword": "storage box", "search_volume": 100, "supply_demand": 1, "growth": 0}]
        )

    def test_rules_list_includes_count_rule(self) -> None:
        self.assertIn("amazon.us.listing.bullets.count", applied_rules([COUNT_RULE]))

    def test_five_bullets_pass(self) -> None:
        issues = check(make_draft(FIVE_BULLETS), [COUNT_RULE], self.plan)
        self.assertFalse([issue for issue in issues if issue.code == "BULLET_COUNT_MISMATCH"])

    def test_rule_value_mismatch_hits(self) -> None:
        # ListingDraft 结构上固定 5 条；规则改成 4 条时应当命中
        issues = check(make_draft(FIVE_BULLETS), [FOUR_RULE], self.plan)
        hit = [issue for issue in issues if issue.code == "BULLET_COUNT_MISMATCH"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0].rule_id, "amazon.us.listing.bullets.count")
        self.assertEqual(hit[0].level, "ERROR")

    def test_no_rule_no_issue(self) -> None:
        issues = check(make_draft(FIVE_BULLETS), [], self.plan)
        self.assertFalse([issue for issue in issues if issue.code == "BULLET_COUNT_MISMATCH"])


if __name__ == "__main__":
    unittest.main()
