"""市场画像加载：把 `data/profiles/<country>.json` 转成不可变的 MarketProfile。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .landed_cost import MarketProfile

PROJECT_ROOT = Path(__file__).resolve().parents[3]
PROFILES_DIR = PROJECT_ROOT / "data" / "profiles"


def load_profile_document(country: str = "TH", path: Path | None = None) -> dict[str, Any]:
    """读取原始 JSON，保留来源、置信度和备注，供报告/UI 展示。"""

    file_path = Path(path) if path else PROFILES_DIR / f"{country.upper()}.json"
    if not file_path.exists():
        raise FileNotFoundError(f"找不到市场画像：{file_path}")
    return json.loads(file_path.read_text(encoding="utf-8"))


def build_profile(document: dict[str, Any], platform: str = "tiktok_shop") -> MarketProfile:
    """把 JSON 文档映射成 MarketProfile；缺字段直接报错，不静默用默认值。"""

    platforms = document.get("platforms") or {}
    if platform not in platforms:
        raise KeyError(f"画像里没有平台 {platform}，可选：{', '.join(platforms)}")
    platform_cfg = platforms[platform]
    tax = document["tax"]
    fx = document["fx"]
    logistics = document["logistics"]
    assumptions = document["assumptions"]

    return MarketProfile(
        country=str(document["country"]),
        currency=str(document["currency"]),
        fx_local_per_cny=float(fx["local_per_cny"]),
        commission_rate=float(platform_cfg["commission_rate"]),
        payment_fee_rate=float(platform_cfg["payment_fee_rate"]),
        other_fee_rate=float(platform_cfg.get("other_fee_rate", 0.0)),
        vat_rate=float(tax["vat_rate"]),
        duty_rate=float(tax["duty_rate_default"]),
        fulfillment_cny=float(platform_cfg["fulfillment_cny"]),
        ads_rate=float(assumptions["ads_rate"]),
        return_rate=float(assumptions["return_rate"]),
        return_loss_factor=float(assumptions["return_loss_factor"]),
        freight_cny_per_kg=float(logistics["cny_per_kg"]),
        freight_min_cny=float(logistics["min_charge_cny"]),
        billing_divisor=float(logistics["billing_divisor"]),
        price_includes_vat=bool(assumptions["price_includes_vat"]),
    )


def load_profile(
    country: str = "TH", platform: str = "tiktok_shop", path: Path | None = None
) -> MarketProfile:
    return build_profile(load_profile_document(country, path), platform)


def profile_sources(document: dict[str, Any], platform: str = "tiktok_shop") -> list[dict[str, Any]]:
    """把「哪个数字从哪来」整理成一张表，报告和 UI 都能直接用。"""

    platform_cfg = document["platforms"][platform]
    tax = document["tax"]
    logistics = document["logistics"]
    assumptions = document["assumptions"]
    return [
        {
            "field": "platform_commission + payment_fee",
            "source_url": platform_cfg.get("source_url"),
            "source_type": platform_cfg.get("source_type"),
            "confidence": platform_cfg.get("confidence"),
            "note": platform_cfg.get("note"),
        },
        {
            "field": "vat + import_duty",
            "source_url": tax.get("source_url"),
            "source_type": "official",
            "confidence": tax.get("confidence"),
            "note": tax.get("note"),
        },
        {
            "field": "fx",
            "source_url": None,
            "source_type": document["fx"].get("source_type"),
            "confidence": document["fx"].get("confidence"),
            "note": document["fx"].get("note"),
        },
        {
            "field": "freight",
            "source_url": None,
            "source_type": logistics.get("source_type"),
            "confidence": logistics.get("confidence"),
            "note": logistics.get("note"),
        },
        {
            "field": "ads + return_rate",
            "source_url": None,
            "source_type": "assumption",
            "confidence": assumptions.get("confidence", "D"),
            "note": assumptions.get("note"),
        },
    ]
