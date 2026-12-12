"""选品 Skill 的公共工具。"""

from __future__ import annotations

from typing import Any


def safe_div(a: float, b: float) -> float:
    return a / b if b else 0.0


def round2(value: float) -> float:
    return round(float(value), 2)


def format_fact(value: str, unit: str | None) -> str:
    """把 value + unit 拼成可读文本；短单位不加空格，长单位加空格。"""

    if not unit:
        return value
    if unit in ("L", "ml", "kg", "g", "cm", "mm", "m", "D"):
        return f"{value}{unit}"
    return f"{value} {unit}"


PAIN_PATTERNS: dict[str, tuple[str, ...]] = {
    "结构不稳": ("flimsy", "cave in", "wobbly", "wobble", "unstable", "bend"),
    "拉链/提手": ("zipper", "handle", "ripped", "torn", "pull came off"),
    "气味": ("smell", "odor", "chemical"),
    "尺寸不符": ("smaller than expected", "too small", "size"),
    "包装/配件": ("missing", "screws", "parts"),
    "材质不符": ("not solid bamboo", "not bamboo", "thin metal", "paint chipped"),
    "组装困难": ("hard to assemble", "instructions", "holes did not line up"),
    "价格": ("overpriced", "too much", "cheaper"),
}

PRAISE_PATTERNS: dict[str, tuple[str, ...]] = {
    "容量/收纳": ("holds a lot", "capacity", "blankets", "sweaters", "books"),
    "易用": ("easy to assemble", "setup", "pops open", "folds flat", "tool-free"),
    "外观": ("looks nice", "looks premium", "natural finish", "matches"),
    "稳固": ("sturdy", "no bending", "holds heavy"),
    "性价比": ("great value", "for the price", "worth"),
}


def classify_text(text: str, patterns: dict[str, tuple[str, ...]]) -> list[str]:
    lowered = (text or "").lower()
    return [label for label, words in patterns.items() if any(word in lowered for word in words)]


def make_evidence(
    task_id: str,
    suffix: str,
    evidence_type: str,
    source_url: str,
    snapshot_date: str,
    locator: str,
    quote: str,
    confidence: float = 0.9,
) -> dict[str, Any]:
    """生成统一结构的证据，节点负责落库。"""

    return {
        "evidence_id": f"ev_{task_id}_{suffix}",
        "evidence_type": evidence_type,
        "source_type": "FIXTURE",
        "source_url": source_url,
        "snapshot_date": snapshot_date,
        "locator": locator,
        "quote": quote,
        "confidence": confidence,
        "version": 1,
    }
