"""跨境单位经济模型：到岸成本、毛利、盈亏价与敏感性。

设计原则：

1. **纯函数**：只吃参数，不读文件/数据库，方便单测、复算和面试时当场演示。
2. **每个数字都有来源**：来源写在 `data/profiles/*.json` 里（source_url / confidence /
   checked_at），模型本身不编造任何费率。
3. **VAT 是价内税**：按 `price_includes_vat` 处理，避免把 7% 的 VAT 扣两次。
4. **计费重取较大值**：实重与体积重（cm³ / billing_divisor）取大，避免「抛重」吃掉利润。

金额单位约定：

- 采购价、头程、履约：CNY
- 售价、成本、毛利：本地货币（泰国 THB）
- 汇率：`fx_local_per_cny`，即 1 CNY 换多少本地货币
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Any, Iterable

SENSITIVITY_VARIABLES = (
    "selling_price_local",
    "product_cost_cny",
    "return_rate",
    "ads_rate",
    "fx_local_per_cny",
    "freight_cny_per_kg",
)


@dataclass(frozen=True)
class MarketProfile:
    """一个「国家 × 平台 × 卖家类型」的费率画像。

    字段全部来自 `data/profiles/<country>.json`；模型只负责用，不负责猜。
    """

    country: str
    currency: str
    fx_local_per_cny: float
    commission_rate: float
    payment_fee_rate: float
    other_fee_rate: float
    vat_rate: float
    duty_rate: float
    fulfillment_cny: float
    ads_rate: float
    return_rate: float
    return_loss_factor: float
    freight_cny_per_kg: float
    freight_min_cny: float
    billing_divisor: float
    price_includes_vat: bool = True

    def validate(self) -> None:
        if self.fx_local_per_cny <= 0:
            raise ValueError("fx_local_per_cny 必须大于 0")
        if self.freight_cny_per_kg < 0 or self.freight_min_cny < 0:
            raise ValueError("运费单价/起步价不能为负")
        if self.billing_divisor <= 0:
            raise ValueError("billing_divisor 必须大于 0")
        rate_fields = {
            "commission_rate": self.commission_rate,
            "payment_fee_rate": self.payment_fee_rate,
            "other_fee_rate": self.other_fee_rate,
            "vat_rate": self.vat_rate,
            "duty_rate": self.duty_rate,
            "ads_rate": self.ads_rate,
            "return_rate": self.return_rate,
            "return_loss_factor": self.return_loss_factor,
        }
        for name, value in rate_fields.items():
            if not 0 <= value <= 1:
                raise ValueError(f"{name} 必须在 0–1 之间，当前 {value}")


@dataclass(frozen=True)
class CostBreakdown:
    """一次定价的完整拆解，所有金额都是本地货币。"""

    country: str
    currency: str
    selling_price_local: float
    net_revenue_local: float
    vat_local: float
    product_cost_local: float
    freight_local: float
    duty_local: float
    commission_local: float
    payment_fee_local: float
    other_fee_local: float
    ads_local: float
    fulfillment_local: float
    returns_local: float
    total_cost_local: float
    profit_local: float
    margin: float
    break_even_local: float | None
    chargeable_weight_kg: float
    actual_weight_kg: float
    volumetric_weight_kg: float
    duty_rate: float
    price_includes_vat: bool

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for key, value in data.items():
            if key in {"margin", "duty_rate"}:
                data[key] = round(float(value), 4)
            elif isinstance(value, float):
                data[key] = round(value, 2)
        return data

    @property
    def cost_lines(self) -> list[tuple[str, float]]:
        """按成本瀑布图的顺序返回（名称，金额）。"""

        return [
            ("采购", self.product_cost_local),
            ("头程", self.freight_local),
            ("关税", self.duty_local),
            ("佣金", self.commission_local),
            ("支付", self.payment_fee_local),
            ("其他平台费", self.other_fee_local),
            ("广告", self.ads_local),
            ("履约", self.fulfillment_local),
            ("退货", self.returns_local),
        ]


def chargeable_weight_kg(weight_g: float, volume_cm3: float, divisor: float = 6000) -> float:
    """计费重：实重与体积重取大。"""

    if weight_g <= 0:
        raise ValueError("weight_g 必须大于 0")
    if volume_cm3 < 0:
        raise ValueError("volume_cm3 不能为负")
    if divisor <= 0:
        raise ValueError("divisor 必须大于 0")
    actual = weight_g / 1000
    volumetric = volume_cm3 / divisor
    return max(actual, volumetric)


def freight_cny(weight_g: float, volume_cm3: float, profile: MarketProfile) -> float:
    """头程运费（CNY）：计费重 × 单价，受起步价约束。"""

    chargeable = chargeable_weight_kg(weight_g, volume_cm3, profile.billing_divisor)
    return max(profile.freight_min_cny, chargeable * profile.freight_cny_per_kg)


def estimate(
    profile: MarketProfile,
    *,
    product_cost_cny: float,
    weight_g: float,
    volume_cm3: float,
    selling_price_local: float,
    duty_rate: float | None = None,
) -> CostBreakdown:
    """算一件商品的到岸成本、毛利、毛利率和盈亏价。

    成本项：采购 + 头程 + 关税（CIF 基准）+ 平台佣金 + 支付费 + 其他平台费
    + 广告 + 履约 + 退货损耗。
    """

    profile.validate()
    if product_cost_cny < 0:
        raise ValueError("product_cost_cny 不能为负")
    if selling_price_local <= 0:
        raise ValueError("selling_price_local 必须大于 0")

    effective_duty = profile.duty_rate if duty_rate is None else float(duty_rate)
    if not 0 <= effective_duty <= 1:
        raise ValueError("duty_rate 必须在 0–1 之间")

    fx = profile.fx_local_per_cny
    chargeable = chargeable_weight_kg(weight_g, volume_cm3, profile.billing_divisor)
    freight_local = freight_cny(weight_g, volume_cm3, profile) * fx
    product_local = product_cost_cny * fx

    cif_local = product_local + freight_local
    duty_local = cif_local * effective_duty

    if profile.price_includes_vat:
        net_revenue = selling_price_local / (1 + profile.vat_rate)
        vat_local = selling_price_local - net_revenue
    else:
        net_revenue = selling_price_local
        vat_local = selling_price_local * profile.vat_rate

    commission = selling_price_local * profile.commission_rate
    payment = selling_price_local * profile.payment_fee_rate
    other_fee = selling_price_local * profile.other_fee_rate
    ads = selling_price_local * profile.ads_rate
    fulfillment = profile.fulfillment_cny * fx
    returns = profile.return_rate * (
        freight_local + fulfillment + product_local * profile.return_loss_factor
    )

    total_cost = (
        product_local
        + freight_local
        + duty_local
        + commission
        + payment
        + other_fee
        + ads
        + fulfillment
        + returns
    )
    profit = net_revenue - total_cost
    margin = profit / net_revenue if net_revenue else 0.0

    break_even = break_even_price(
        profile,
        product_cost_cny=product_cost_cny,
        weight_g=weight_g,
        volume_cm3=volume_cm3,
        duty_rate=effective_duty,
    )

    return CostBreakdown(
        country=profile.country,
        currency=profile.currency,
        selling_price_local=selling_price_local,
        net_revenue_local=net_revenue,
        vat_local=vat_local,
        product_cost_local=product_local,
        freight_local=freight_local,
        duty_local=duty_local,
        commission_local=commission,
        payment_fee_local=payment,
        other_fee_local=other_fee,
        ads_local=ads,
        fulfillment_local=fulfillment,
        returns_local=returns,
        total_cost_local=total_cost,
        profit_local=profit,
        margin=margin,
        break_even_local=break_even,
        chargeable_weight_kg=chargeable,
        actual_weight_kg=weight_g / 1000,
        volumetric_weight_kg=volume_cm3 / profile.billing_divisor,
        duty_rate=effective_duty,
        price_includes_vat=profile.price_includes_vat,
    )


def break_even_price(
    profile: MarketProfile,
    *,
    product_cost_cny: float,
    weight_g: float,
    volume_cm3: float,
    duty_rate: float | None = None,
) -> float | None:
    """盈亏平衡售价：解 净收入(P) − 固定成本 − 变动费率×P = 0。

    变动费率 = 佣金 + 支付 + 其他平台费 + 广告。
    当变动费率 ≥ 净收入率（1/(1+VAT)）时，卖越多亏越多，返回 None。
    """

    profile.validate()
    effective_duty = profile.duty_rate if duty_rate is None else float(duty_rate)
    fx = profile.fx_local_per_cny

    product_local = product_cost_cny * fx
    freight_local = freight_cny(weight_g, volume_cm3, profile) * fx
    duty_local = (product_local + freight_local) * effective_duty
    fulfillment = profile.fulfillment_cny * fx
    returns = profile.return_rate * (
        freight_local + fulfillment + product_local * profile.return_loss_factor
    )
    fixed = product_local + freight_local + duty_local + fulfillment + returns

    variable_rate = (
        profile.commission_rate
        + profile.payment_fee_rate
        + profile.other_fee_rate
        + profile.ads_rate
    )
    net_factor = 1 / (1 + profile.vat_rate) if profile.price_includes_vat else 1.0
    denominator = net_factor - variable_rate
    if denominator <= 0:
        return None
    return fixed / denominator


def sensitivity(
    profile: MarketProfile,
    *,
    product_cost_cny: float,
    weight_g: float,
    volume_cm3: float,
    selling_price_local: float,
    variable: str,
    values: Iterable[float],
    duty_rate: float | None = None,
) -> list[dict[str, Any]]:
    """单变量敏感性：固定其他条件，逐个替换 `variable`，返回毛利与毛利率。"""

    if variable not in SENSITIVITY_VARIABLES:
        raise ValueError(f"不支持的变量 {variable}，可选：{', '.join(SENSITIVITY_VARIABLES)}")

    points: list[dict[str, Any]] = []
    for value in values:
        if variable == "selling_price_local":
            breakdown = estimate(
                profile,
                product_cost_cny=product_cost_cny,
                weight_g=weight_g,
                volume_cm3=volume_cm3,
                selling_price_local=float(value),
                duty_rate=duty_rate,
            )
        elif variable == "product_cost_cny":
            breakdown = estimate(
                profile,
                product_cost_cny=float(value),
                weight_g=weight_g,
                volume_cm3=volume_cm3,
                selling_price_local=selling_price_local,
                duty_rate=duty_rate,
            )
        else:
            changed = replace(profile, **{variable: float(value)})
            breakdown = estimate(
                changed,
                product_cost_cny=product_cost_cny,
                weight_g=weight_g,
                volume_cm3=volume_cm3,
                selling_price_local=selling_price_local,
                duty_rate=duty_rate,
            )
        points.append(
            {
                "variable": variable,
                "value": float(value),
                "profit_local": round(breakdown.profit_local, 2),
                "margin": round(breakdown.margin, 4),
                "break_even_local": (
                    round(breakdown.break_even_local, 2)
                    if breakdown.break_even_local is not None
                    else None
                ),
            }
        )
    return points
