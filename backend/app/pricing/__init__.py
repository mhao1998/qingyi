"""跨境单位经济模型（pricing）。

对外只暴露三件事：

- `MarketProfile`：国家 × 平台的费率画像
- `estimate(...)`：算一件商品的到岸成本、毛利、盈亏价
- `sensitivity(...)`：单变量敏感性

加载画像用 `app.pricing.profile.load_profile`。
"""

from .landed_cost import (
    CostBreakdown,
    MarketProfile,
    SENSITIVITY_VARIABLES,
    break_even_price,
    chargeable_weight_kg,
    estimate,
    freight_cny,
    sensitivity,
)
from .profile import load_profile, load_profile_document, profile_sources

__all__ = [
    "CostBreakdown",
    "MarketProfile",
    "SENSITIVITY_VARIABLES",
    "break_even_price",
    "chargeable_weight_kg",
    "estimate",
    "freight_cny",
    "sensitivity",
    "load_profile",
    "load_profile_document",
    "profile_sources",
]
