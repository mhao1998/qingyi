"""单位经济模型的单元测试。

在 backend 目录运行：

    py -3.11 -m unittest discover -s tests -v
"""

from __future__ import annotations

import unittest
from dataclasses import replace

from app.pricing.landed_cost import (
    MarketProfile,
    break_even_price,
    chargeable_weight_kg,
    estimate,
    freight_cny,
    sensitivity,
)
from app.pricing.profile import load_profile, profile_sources


def make_profile(**overrides: float | bool | str) -> MarketProfile:
    base = MarketProfile(
        country="TH",
        currency="THB",
        fx_local_per_cny=5.0,
        commission_rate=0.06,
        payment_fee_rate=0.03,
        other_fee_rate=0.0,
        vat_rate=0.07,
        duty_rate=0.10,
        fulfillment_cny=6.0,
        ads_rate=0.10,
        return_rate=0.08,
        return_loss_factor=0.3,
        freight_cny_per_kg=6.5,
        freight_min_cny=15.0,
        billing_divisor=6000,
        price_includes_vat=True,
    )
    return replace(base, **overrides)


class ChargeableWeightTest(unittest.TestCase):
    def test_uses_volumetric_when_larger(self) -> None:
        # 1kg 实重，12000cm³ 体积 → 体积重 2kg
        self.assertAlmostEqual(chargeable_weight_kg(1000, 12000, 6000), 2.0)

    def test_uses_actual_when_larger(self) -> None:
        self.assertAlmostEqual(chargeable_weight_kg(3000, 6000, 6000), 3.0)


class FreightTest(unittest.TestCase):
    def test_respects_minimum_charge(self) -> None:
        profile = make_profile()
        self.assertAlmostEqual(freight_cny(100, 600, profile), 15.0)

    def test_uses_chargeable_weight(self) -> None:
        profile = make_profile(freight_min_cny=0.0)
        # 2kg × 6.5 = 13 CNY
        self.assertAlmostEqual(freight_cny(2000, 6000, profile), 13.0)


class CostBreakdownTest(unittest.TestCase):
    def test_duty_is_charged_on_cif(self) -> None:
        profile = make_profile(
            fx_local_per_cny=5.0,
            freight_cny_per_kg=10.0,
            freight_min_cny=0.0,
            commission_rate=0.0,
            payment_fee_rate=0.0,
            ads_rate=0.0,
            return_rate=0.0,
            fulfillment_cny=0.0,
            vat_rate=0.0,
            duty_rate=0.10,
        )
        # 采购 100 CNY = 500 THB；头程 2kg×10 = 20 CNY = 100 THB；CIF 600 → 关税 60
        breakdown = estimate(
            profile,
            product_cost_cny=100,
            weight_g=2000,
            volume_cm3=0,
            selling_price_local=1000,
        )
        self.assertAlmostEqual(breakdown.duty_local, 60.0)
        self.assertAlmostEqual(breakdown.product_cost_local, 500.0)
        self.assertAlmostEqual(breakdown.freight_local, 100.0)

    def test_vat_included_is_extracted(self) -> None:
        profile = make_profile(
            fx_local_per_cny=5.0,
            freight_cny_per_kg=0.0,
            freight_min_cny=0.0,
            commission_rate=0.0,
            payment_fee_rate=0.0,
            ads_rate=0.0,
            return_rate=0.0,
            fulfillment_cny=0.0,
            duty_rate=0.0,
            vat_rate=0.07,
            price_includes_vat=True,
        )
        breakdown = estimate(
            profile,
            product_cost_cny=0,
            weight_g=1000,
            volume_cm3=0,
            selling_price_local=107,
        )
        self.assertAlmostEqual(breakdown.net_revenue_local, 100.0)
        self.assertAlmostEqual(breakdown.vat_local, 7.0)

    def test_vat_excluded_is_not_double_counted(self) -> None:
        profile = make_profile(
            fx_local_per_cny=5.0,
            freight_cny_per_kg=0.0,
            freight_min_cny=0.0,
            commission_rate=0.0,
            payment_fee_rate=0.0,
            ads_rate=0.0,
            return_rate=0.0,
            fulfillment_cny=0.0,
            duty_rate=0.0,
            vat_rate=0.07,
            price_includes_vat=False,
        )
        breakdown = estimate(
            profile,
            product_cost_cny=0,
            weight_g=1000,
            volume_cm3=0,
            selling_price_local=100,
        )
        self.assertAlmostEqual(breakdown.net_revenue_local, 100.0)
        self.assertAlmostEqual(breakdown.profit_local, 100.0)

    def test_commission_is_on_gross_price(self) -> None:
        profile = make_profile(
            fx_local_per_cny=5.0,
            freight_cny_per_kg=0.0,
            freight_min_cny=0.0,
            commission_rate=0.06,
            payment_fee_rate=0.0,
            ads_rate=0.0,
            return_rate=0.0,
            fulfillment_cny=0.0,
            duty_rate=0.0,
            vat_rate=0.0,
        )
        breakdown = estimate(
            profile,
            product_cost_cny=0,
            weight_g=1000,
            volume_cm3=0,
            selling_price_local=200,
        )
        self.assertAlmostEqual(breakdown.commission_local, 12.0)

    def test_profit_and_margin_are_consistent(self) -> None:
        profile = make_profile()
        breakdown = estimate(
            profile,
            product_cost_cny=48,
            weight_g=2800,
            volume_cm3=20000,
            selling_price_local=790,
        )
        self.assertAlmostEqual(
            breakdown.profit_local,
            breakdown.net_revenue_local - breakdown.total_cost_local,
            places=6,
        )
        self.assertAlmostEqual(
            breakdown.margin,
            breakdown.profit_local / breakdown.net_revenue_local,
            places=6,
        )

    def test_break_even_yields_zero_profit(self) -> None:
        profile = make_profile()
        inputs = dict(product_cost_cny=48, weight_g=2800, volume_cm3=20000)
        be = break_even_price(profile, **inputs)
        self.assertIsNotNone(be)
        breakdown = estimate(profile, selling_price_local=float(be), **inputs)
        self.assertAlmostEqual(breakdown.profit_local, 0.0, places=2)

    def test_break_even_is_none_when_variable_costs_too_high(self) -> None:
        profile = make_profile(commission_rate=0.60, ads_rate=0.50, payment_fee_rate=0.10)
        self.assertIsNone(
            break_even_price(
                profile, product_cost_cny=48, weight_g=2800, volume_cm3=20000
            )
        )

    def test_sensitivity_returns_requested_points(self) -> None:
        profile = make_profile()
        points = sensitivity(
            profile,
            product_cost_cny=48,
            weight_g=2800,
            volume_cm3=20000,
            selling_price_local=790,
            variable="selling_price_local",
            values=[590, 790, 990],
        )
        self.assertEqual(len(points), 3)
        margins = [point["margin"] for point in points]
        self.assertLess(margins[0], margins[1])
        self.assertLess(margins[1], margins[2])

    def test_invalid_rate_raises(self) -> None:
        profile = make_profile(commission_rate=1.5)
        with self.assertRaises(ValueError):
            estimate(
                profile,
                product_cost_cny=48,
                weight_g=2800,
                volume_cm3=20000,
                selling_price_local=790,
            )


class ProfileFileTest(unittest.TestCase):
    def test_th_profile_loads_expected_rates(self) -> None:
        profile = load_profile("TH", "tiktok_shop")
        self.assertEqual(profile.country, "TH")
        self.assertEqual(profile.currency, "THB")
        self.assertAlmostEqual(profile.commission_rate, 0.0642)
        self.assertAlmostEqual(profile.payment_fee_rate, 0.0321)
        self.assertAlmostEqual(profile.vat_rate, 0.07)
        self.assertAlmostEqual(profile.duty_rate, 0.10)

    def test_profile_sources_are_complete(self) -> None:
        from app.pricing.profile import load_profile_document

        sources = profile_sources(load_profile_document("TH"), "tiktok_shop")
        self.assertGreaterEqual(len(sources), 5)
        self.assertTrue(all(source["field"] for source in sources))
        self.assertTrue(any(source["source_url"] for source in sources))


if __name__ == "__main__":
    unittest.main()
