"""合规审核工具的单测：列出未解决问题、升级人工。"""

from __future__ import annotations

import json
import unittest
from unittest import mock

from app.domain.schemas import ReviewIssue
from app.skills.compliance import tools as compliance_tools


def _issue(level: str, field: str, message: str, issue_type: str = "RULE") -> ReviewIssue:
    return ReviewIssue(
        issue_id=f"issue_{field}_{level}",
        issue_type=issue_type,
        level=level,
        target_field=field,
        responsible_node="listing_creation",
        message=message,
        rule_id="amazon.banned.best",
    )


ISSUES = [
    _issue("ERROR", "title", "命中平台禁用词：best"),
    _issue("WARNING", "bullet_points[2]", "副词未覆盖：storage bin"),
]


class ComplianceToolsTest(unittest.TestCase):
    def test_列出未解决问题(self) -> None:
        tools, _holder = compliance_tools.build_tools("t1", ISSUES, {"status": "ERROR"})
        result = tools["list_open_issues"]["run"]({})
        self.assertEqual(result["error_count"], 1)
        self.assertEqual(result["warning_count"], 1)
        self.assertEqual(result["errors"][0]["field"], "title")
        self.assertEqual(result["errors"][0]["rule_id"], "amazon.banned.best")

    def test_升级人工写事件并置位(self) -> None:
        events: list[tuple] = []

        def record(*args, **kwargs):
            events.append(args + (kwargs,))

        tools, holder = compliance_tools.build_tools("t1", ISSUES, {"status": "ERROR"})
        with mock.patch.object(compliance_tools.repo, "record_event", side_effect=record):
            result = tools["escalate_to_manual"]["run"]({"reason": "IP 风险需要人工判断"})
        self.assertTrue(result["escalated"])
        self.assertTrue(holder["escalated"])
        self.assertEqual(holder["reason"], "IP 风险需要人工判断")
        self.assertEqual(events[0][2], "REVIEW_ESCALATED")
        self.assertIn("IP 风险", json.dumps(events[0], ensure_ascii=False))

    def test_没有理由时用默认文案(self) -> None:
        tools, holder = compliance_tools.build_tools("t1", ISSUES, {"status": "ERROR"})
        with mock.patch.object(compliance_tools.repo, "record_event"):
            tools["escalate_to_manual"]["run"]({})
        self.assertEqual(holder["reason"], "自动改写无法消除阻塞项")


if __name__ == "__main__":
    unittest.main()
