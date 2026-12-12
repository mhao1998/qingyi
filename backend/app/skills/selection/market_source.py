"""候选市场的真实数据入口：优先读本地导入文件，缺失时回退试用样本。

导入文件放在 ``data/inputs/market/<candidate_id 或标题>.json``，结构：

    {
      "competitors": [
        {"id": "c1", "asin": "B000", "brand": "X", "title": "Box",
         "price": 25.9, "rating": 4.2, "review_count": 120,
         "bullets": ["Folds flat"], "snapshot_date": "2026-11-30"}
      ],
      "reviews": [{"competitor_id": "c1", "rating": 2, "title": "Flimsy", "body": "..."}]
    }

没有导入文件时返回 trial_data 的演示样本，并在卖点依据里写清来源。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ...config import settings
from . import trial_data


def _safe_name(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", value.strip())[:60] or "candidate"


def default_dir() -> Path:
    return settings.database_path.parent / "inputs" / "market"


def _normalize_competitor(row: dict[str, Any]) -> dict[str, Any]:
    item = dict(row)
    if "bullets_json" not in item:
        item["bullets_json"] = json.dumps(item.pop("bullets", []), ensure_ascii=False)
    return item


def load_inputs(
    candidate: dict[str, Any],
    base_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    """返回 (竞品, 评论, 来源说明)；导入缺失或不合法时回退试用样本。"""

    directory = base_dir or default_dir()
    keys = [str(candidate.get("id") or ""), str(candidate.get("title") or "")[:40]]
    for key in keys:
        if not key:
            continue
        path = directory / f"{_safe_name(key)}.json"
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        competitors = [
            _normalize_competitor(row)
            for row in (data.get("competitors") or [])
            if isinstance(row, dict) and row.get("id") and row.get("price") is not None
        ]
        reviews = [
            row
            for row in (data.get("reviews") or [])
            if isinstance(row, dict) and row.get("competitor_id")
        ]
        if competitors and reviews:
            return (
                competitors,
                reviews,
                f"本地导入：{len(competitors)} 个竞品 / {len(reviews)} 条评论",
            )
    return trial_data.COMPETITORS, trial_data.REVIEWS, trial_data.TRIAL_NOTE
