"""卖点生成的单元测试。

在 backend 目录运行：

    py -3.11 -m unittest discover -s tests -v
"""

from __future__ import annotations

import unittest

from app.domain.schemas import CostBreakdown, SupplierQuote
from app.skills.listing import listing_creative
from app.skills.listing.keyword_research import plan as keyword_plan
from app.skills.listing.listing_creative import (
    PAIN_TO_BULLET_EN,
    _apply_pain_bullet,
    _scenario_text,
)
from app.skills.selection import product_strategy
from app.skills.selection.competitor_analysis import CompetitorAnalysisResult
from app.skills.selection.market_research import MarketResearchResult
from app.skills.selection.review_insight import ReviewInsightResult
from app.skills.selection.selling_points import build

BASE = ["600D 牛津布加厚，耐磨不易破", "可叠放设计，透明视窗方便找物", "可折叠收纳，不占空间"]


def review_result(
    pain_counts: dict[str, int] | None = None,
    praise_counts: dict[str, int] | None = None,
    top_pain: str = "无明显集中差评",
    top_praise: str = "无明显集中好评",
) -> ReviewInsightResult:
    return ReviewInsightResult(
        total_reviews=10,
        negative_count=3,
        negative_rate=0.3,
        pain_counts=pain_counts or {},
        praise_counts=praise_counts or {},
        top_pain=top_pain,
        top_praise=top_praise,
        differentiation_score=7.0,
        summary="",
        risks=[],
        evidence={"evidence_id": "ev_review"},
    )


def competitor_result(
    weakness_counts: dict[str, int] | None = None,
    bullets: list[list[str]] | None = None,
) -> CompetitorAnalysisResult:
    rows = [
        {"competitor_id": f"c{index}", "bullets": row}
        for index, row in enumerate(bullets or [[]], start=1)
    ]
    return CompetitorAnalysisResult(
        competitors=rows,
        weakness_counts=weakness_counts or {},
        strengths=[bullet for row in bullets or [] for bullet in row],
        differentiation_score=7.0,
        summary="",
        risks=[],
        evidence={"evidence_id": "ev_competitor"},
    )


class SellingPointsTest(unittest.TestCase):
    def test_差评痛点变成副卖点并写进依据(self) -> None:
        plan = build("折叠收纳", BASE, review_result(pain_counts={"结构不稳": 6}), competitor_result())
        self.assertIn("加强框架与承重设计，减少晃动与变形", plan.secondary)
        # 插在基线首位之后，保证 Listing 前三条能带上
        self.assertEqual(plan.secondary[1], "加强框架与承重设计，减少晃动与变形")
        self.assertTrue(plan.basis[0].startswith("差评「结构不稳」6 次"))

    def test_竞品弱点同样能生成卖点(self) -> None:
        plan = build(
            "折叠收纳",
            BASE,
            review_result(),
            competitor_result(weakness_counts={"组装困难": 3}),
        )
        self.assertIn("免工具安装，附图示说明", plan.secondary)
        self.assertTrue(plan.basis[0].startswith("竞品弱点「组装困难」3 次"))

    def test_最多两条痛点且副卖点不超过五条(self) -> None:
        plan = build(
            "折叠收纳",
            BASE,
            review_result(pain_counts={"结构不稳": 5, "气味": 4}),
            competitor_result(weakness_counts={"组装困难": 3, "价格": 2}),
        )
        self.assertEqual(len(plan.secondary), 5)
        pain_lines = [line for line in plan.basis if line.startswith(("差评", "竞品弱点"))]
        self.assertEqual(len(pain_lines), 2)

    def test_未知痛点标签不编造卖点(self) -> None:
        plan = build("折叠收纳", BASE, review_result(pain_counts={"未知标签": 9}), competitor_result())
        self.assertEqual(plan.secondary, BASE)
        self.assertEqual(plan.basis[0], "评论与竞品均无集中痛点，副卖点沿用产品基线")

    def test_好评只写依据不改主卖点(self) -> None:
        plan = build(
            "折叠收纳",
            BASE,
            review_result(praise_counts={"容量/收纳": 4}, top_praise="容量/收纳"),
            competitor_result(),
        )
        self.assertEqual(plan.core, "折叠收纳")
        self.assertTrue(any("好评集中在「容量/收纳」（4 次）" in line for line in plan.basis))

    def test_竞品卖点区分共性与单家卖点(self) -> None:
        competitor = competitor_result(
            bullets=[["folds flat", "clear window"], ["folds flat", "stackable"]]
        )
        plan = build("折叠收纳", BASE, review_result(), competitor)
        last = plan.basis[-1]
        self.assertIn("竞品卖点 3 条", last)
        self.assertIn("1 条品类共性", last)
        self.assertIn("2 条单家卖点", last)

    def test_同样的输入得到同样的输出(self) -> None:
        args = (review_result(pain_counts={"结构不稳": 6}), competitor_result(weakness_counts={"价格": 2}))
        first = build("折叠收纳", BASE, *args)
        second = build("折叠收纳", BASE, *args)
        self.assertEqual(first.secondary, second.secondary)
        self.assertEqual(first.basis, second.basis)


class BuildBriefTest(unittest.TestCase):
    """确认 build_brief 真的用了 selling_points 的结果。"""

    def _evaluation(self) -> product_strategy.StrategyEvaluation:
        quote = SupplierQuote(
            supplier_id="sup1",
            name="Supplier A",
            price=40.0,
            currency="CNY",
            moq=100,
            lead_time_days=15,
            shipping_cost=10.0,
            trust_score=0.8,
            verified=True,
        )
        return product_strategy.StrategyEvaluation(
            quotes=[quote],
            recommended_supplier_id="sup1",
            target_price=30.0,
            break_even_price=22.0,
            net_margin=0.3,
            profit_score=9.0,
            supply_score=8.0,
            ip_risk_score=8.5,
            cost_breakdown=CostBreakdown(
                product=5.56, shipping=1.39, commission=4.5, fba=5.1, ads=3.0, returns=0.6, tax=0.0
            ),
            supplier_evidence={"evidence_id": "ev_supplier"},
            supplier_note="",
        )

    def _market(self) -> MarketResearchResult:
        return MarketResearchResult(
            item_count=5,
            avg_price=32.0,
            median_price=30.0,
            price_min=25.0,
            price_max=40.0,
            total_review_count=1000,
            cr3=0.5,
            hhi=1200.0,
            demand_score=7.0,
            competition_score=6.0,
            price_band="$25-$40",
            summary="",
            evidence={"evidence_id": "ev_market"},
        )

    def _build_brief(self):
        return product_strategy.build_brief(
            task_id="task_test",
            product={"id": "prod_box_001", "name": "Foldable Storage Box 60L", "brand": "HomeNest"},
            facts=[{"name": "capacity", "value": "60", "unit": "L"}],
            market=self._market(),
            competitor=competitor_result(weakness_counts={"结构不稳": 5}),
            review=review_result(pain_counts={"拉链/提手": 2}),
            evaluation=self._evaluation(),
            rules=[],
            platform="amazon",
            site="US",
            locale="en-US",
        )

    def test_brief_带上痛点卖点与依据(self) -> None:
        brief, comparison = self._build_brief()
        self.assertIn("加固拉链与提手，反复开合不掉件", brief.secondary_points)
        self.assertTrue(brief.selling_point_basis)
        self.assertTrue(any("结构不稳" in line for line in brief.selling_point_basis))
        self.assertEqual(len(brief.pain_points), 2)
        self.assertIn("拉链/提手", brief.pain_points)
        brief.ensure_ready_for_listing()
        self.assertEqual(comparison.recommended_supplier_id, "sup1")

    def test_场景写进Listing描述(self) -> None:
        brief, _ = self._build_brief()
        plan = keyword_plan(
            [{"keyword": "storage box", "search_volume": 100, "supply_demand": 1, "growth": 0}]
        )
        draft = listing_creative.create("task_test", brief, plan, 1)
        self.assertIn("closet top shelves", draft.description)
        self.assertIn("under-bed spaces", draft.description)


class RepriceTargetTest(unittest.TestCase):
    def test_只改价重算变动成本(self) -> None:
        brief = {
            "target_price": 40.0,
            "cost_breakdown": {
                "product": 5.0,
                "shipping": 1.0,
                "fba": 5.1,
                "tax": 0.0,
                "commission": 6.0,
                "ads": 4.0,
                "returns": 0.8,
            },
        }
        result = product_strategy.reprice_target(brief, 30.0)
        self.assertAlmostEqual(result["cost_breakdown"]["commission"], 4.5, places=2)
        self.assertAlmostEqual(result["cost_breakdown"]["ads"], 3.0, places=2)
        self.assertAlmostEqual(result["cost_breakdown"]["product"], 5.0, places=2)
        expected = round((30 - (5 + 1 + 5.1 + 4.5 + 3.0 + 0.6)) / 30, 4)
        self.assertAlmostEqual(result["target_margin"], expected, places=4)
        self.assertLessEqual(result["break_even_price"], 30.0)


class ListingPainBulletTest(unittest.TestCase):
    """痛点卖点要真的进 Listing 五点，而不是只留在 brief 里。"""

    def test_首条痛点替换最后一条卖点(self) -> None:
        bullets = ["a", "b", "c", "d", "e"]
        result = _apply_pain_bullet(bullets, ["结构不稳"])
        self.assertEqual(len(result), 5)
        self.assertEqual(result[-1], PAIN_TO_BULLET_EN["结构不稳"])

    def test_两条痛点各占一条卖点(self) -> None:
        bullets = ["a", "b", "c", "d", "e"]
        result = _apply_pain_bullet(bullets, ["结构不稳", "拉链/提手"])
        self.assertEqual(len(result), 5)
        self.assertEqual(
            result[-2:],
            [PAIN_TO_BULLET_EN["结构不稳"], PAIN_TO_BULLET_EN["拉链/提手"]],
        )

    def test_没有映射的痛点不动卖点(self) -> None:
        bullets = ["a", "b", "c", "d", "e"]
        self.assertEqual(_apply_pain_bullet(bullets, ["未知标签"]), bullets)
        self.assertEqual(_apply_pain_bullet(bullets, []), bullets)

    def test_同句已存在时不重复插入(self) -> None:
        text = PAIN_TO_BULLET_EN["结构不稳"]
        bullets = ["a", "b", text, "d", "e"]
        self.assertEqual(_apply_pain_bullet(bullets, ["结构不稳"]), bullets)

    def test_场景文案跟着方案走(self) -> None:
        self.assertEqual(
            _scenario_text(["衣柜顶部", "床底", "宿舍储物"]),
            "closet top shelves, under-bed spaces and dorm storage",
        )
        self.assertEqual(_scenario_text(["台面收纳"]), "countertops")
        self.assertEqual(_scenario_text([]), "")
        self.assertEqual(_scenario_text(["未映射场景"]), "")


if __name__ == "__main__":
    unittest.main()
