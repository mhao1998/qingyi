"""素材检索工具的单元测试：schema、查询变体与重试。"""

from __future__ import annotations

import unittest
from unittest import mock

from app.domain.schemas import MaterialNeed
from app.services.retrieval.base import RetrievalHit
from app.skills.material import tools


def need() -> MaterialNeed:
    return MaterialNeed(
        need_id="need_hero",
        excerpt="White background hero shot",
        query="white background storage box",
        preferred_asset_types=["IMAGE_WHITE_BG"],
    )


class ToolSchemaTest(unittest.TestCase):
    def test_schema_包含必需工具与参数(self) -> None:
        names = {item["name"] for item in tools.TOOL_SCHEMAS}
        self.assertEqual(names, {"search_materials", "match_material_need", "generate_placeholder"})
        search = next(item for item in tools.TOOL_SCHEMAS if item["name"] == "search_materials")
        self.assertIn("query", search["parameters"]["properties"])
        self.assertEqual(search["parameters"]["required"], ["query"])

    def test_模型选择占位图时跳过剩余检索(self) -> None:
        with mock.patch.object(tools, "search_materials", return_value=[]), mock.patch.object(
            tools.image_fallback, "create", return_value=("mat_placeholder", None)
        ), mock.patch.object(tools.repo, "record_event"), mock.patch(
            "app.skills.material.tool_agent.available", return_value=True
        ), mock.patch(
            "app.skills.material.tool_agent.plan",
            return_value={"queries": [], "use_placeholder": True},
        ):
            match, attempts = tools.match_need_with_retry("task_t", None, need())
        self.assertEqual(match.status, "FALLBACK")
        self.assertEqual(match.material_id, "mat_placeholder")
        self.assertEqual(len(attempts), 1)


class RetryTest(unittest.TestCase):
    def test_查询变体去重且有上限(self) -> None:
        self.assertEqual(tools._queries("")[:1], [" product photo"])
        variants = tools._queries("box", limit=2)
        self.assertEqual(len(variants), 2)
        self.assertEqual(variants[0], "box")

    def test_首轮为空时用固定变体重试(self) -> None:
        empty: list[RetrievalHit] = []
        hit = RetrievalHit(
            material_id="mat_1",
            asset_type="IMAGE_WHITE_BG",
            score=0.95,
            tags=["white"],
        )
        with mock.patch.object(
            tools, "search_materials", side_effect=[empty, [hit]]
        ), mock.patch.object(tools.repo, "record_event"), mock.patch(
            "app.skills.material.tool_agent.available", return_value=False
        ):
            match, attempts = tools.match_need_with_retry("task_t", None, need())
        self.assertEqual(match.status, "MATCHED")
        self.assertEqual(len(attempts), 2)
        self.assertEqual(attempts[0]["hits"], 0)
        self.assertEqual(attempts[1]["best"], 0.9675)
        self.assertEqual(attempts[1]["source"], "fixed")

    def test_模型决定下一次查询(self) -> None:
        hit = RetrievalHit(
            material_id="mat_2",
            asset_type="IMAGE_WHITE_BG",
            score=0.95,
            tags=["white"],
        )
        with mock.patch.object(
            tools, "search_materials", side_effect=[[], [hit]]
        ), mock.patch.object(tools.repo, "record_event"), mock.patch(
            "app.skills.material.tool_agent.available", return_value=True
        ), mock.patch(
            "app.skills.material.tool_agent.plan",
            return_value={"queries": ["relaxed box photo"], "use_placeholder": False},
        ):
            match, attempts = tools.match_need_with_retry("task_t", None, need())
        self.assertEqual(match.status, "MATCHED")
        self.assertEqual(attempts[1]["query"], "relaxed box photo")
        self.assertEqual(attempts[1]["source"], "model")

    def test_全部失败走兜底(self) -> None:
        with mock.patch.object(tools, "search_materials", return_value=[]), mock.patch.object(
            tools.image_fallback, "create", return_value=("mat_fallback", None)
        ), mock.patch.object(tools.repo, "record_event"), mock.patch(
            "app.skills.material.tool_agent.available", return_value=False
        ):
            match, attempts = tools.match_need_with_retry("task_t", None, need())
        self.assertEqual(match.status, "FALLBACK")
        self.assertEqual(match.material_id, "mat_fallback")
        self.assertEqual(len(attempts), tools.MAX_ATTEMPTS)


if __name__ == "__main__":
    unittest.main()
