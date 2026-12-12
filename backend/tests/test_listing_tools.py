"""Listing 工具的单测：lint 自查、关键词覆盖、按问题局部改写。"""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

from app.domain.schemas import Claim, ListingDraft, ReviewIssue
from app.skills.listing import tools as listing_tools

RULES = [{"id": "amazon.title.max_length", "rule_type": "max_length", "value": "10"}]
BRIEF = SimpleNamespace(platform="amazon", target_locale="en-US", spec_table={})
PLAN = SimpleNamespace(
    primary=[{"keyword": "closet organizer"}],
    secondary=[{"keyword": "storage bin"}],
)


def _draft(title: str = "Closet organizer for small spaces") -> ListingDraft:
    return ListingDraft(
        draft_id="draft_t1_r1",
        task_id="t1",
        content_revision=1,
        platform="amazon",
        locale="en-US",
        title=title,
        bullet_points=["B1", "B2", "B3", "B4", "B5"],
        description="Built for closets.",
        search_terms="",
        claims=[
            Claim(claim_id="c1", field="title", text=title, evidence_ids=[], status="SUPPORTED")
        ],
    )


class ListingToolsTest(unittest.TestCase):
    def test_lint_listing_返回_ERROR_与统计(self) -> None:
        tools, holder = listing_tools.build_tools("t1", BRIEF, _draft(), RULES, PLAN)
        result = tools["lint_listing"]["run"]({})
        codes = [row["code"] for row in result["errors"]]
        self.assertGreaterEqual(result["error_count"], 1)
        self.assertIn("TITLE_TOO_LONG", codes)
        self.assertEqual(holder["errors_before"], result["error_count"])

    def test_keyword_coverage_列出缺词(self) -> None:
        tools, _holder = listing_tools.build_tools("t1", BRIEF, _draft(), RULES, PLAN)
        result = tools["keyword_coverage"]["run"]({})
        self.assertEqual(result["primary_missing"], [])
        self.assertIn("storage bin", result["secondary_missing"])

    def test_apply_rewrite_按问题补关键词并升版本(self) -> None:
        issue = ReviewIssue(
            issue_id="i1",
            issue_type="RULE",
            level="WARNING",
            target_field="description",
            responsible_node="listing_creation",
            message="副词未覆盖：storage bin",
        )
        tools, holder = listing_tools.build_tools("t1", BRIEF, _draft(), RULES, PLAN)
        with mock.patch.object(listing_tools.reviewer, "review", return_value=([issue], {})):
            result = tools["apply_rewrite"]["run"]({})
        self.assertTrue(result["changed"])
        self.assertIn("description", result["changed_fields"])
        self.assertIn("Also suitable for storage bin.", holder["draft"].description)
        self.assertEqual(holder["draft"].content_revision, 2)

    def test_apply_rewrite_无可改字段时不改草稿(self) -> None:
        draft = _draft()
        tools, holder = listing_tools.build_tools("t1", BRIEF, draft, RULES, PLAN)
        with mock.patch.object(listing_tools.reviewer, "review", return_value=([], {})):
            result = tools["apply_rewrite"]["run"]({})
        self.assertFalse(result["changed"])
        self.assertIs(holder["draft"], draft)

    def test_工具摘要可读(self) -> None:
        tools, _holder = listing_tools.build_tools("t1", BRIEF, _draft(), RULES, PLAN)
        result = tools["lint_listing"]["run"]({})
        self.assertIn("ERROR", tools["lint_listing"]["summary"](result))


if __name__ == "__main__":
    unittest.main()
