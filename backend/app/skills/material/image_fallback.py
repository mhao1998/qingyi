"""图片兜底：没有真实素材时生成版式完整的示意占位图，并登记到素材库。"""

from __future__ import annotations

import re

from ...config import DATA_DIR
from ...graph import repository as repo
from . import placeholder_svg


def _safe(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", value)


def create(
    task_id: str,
    need_id: str,
    product_id: str,
    label: str,
    product_name: str | None = None,
    asset_types: list[str] | None = None,
    specs: dict[str, str] | None = None,
) -> tuple[str, str]:
    """生成占位图并登记到 material_asset，返回 (material_id, object_key)。"""

    material_id = f"gen_{task_id}_{need_id}"
    object_key = f"generated/{_safe(task_id)}/{_safe(need_id)}.svg"
    path = DATA_DIR / "objects" / object_key
    path.parent.mkdir(parents=True, exist_ok=True)

    if product_name is None:
        task = repo.get_task(task_id) or {}
        product_name = task.get("product_name")
    scene = placeholder_svg.pick_scene(asset_types, label)
    width, height = (1080, 1920) if scene == "video" else (1200, 1200)
    svg = placeholder_svg.render_svg(
        scene=scene,
        title=product_name or label,
        subtitle=label,
        need_id=need_id,
        width=width,
        height=height,
        specs=specs,
    )
    path.write_text(svg, encoding="utf-8")

    repo.upsert_material_asset(
        {
            "id": material_id,
            "product_id": product_id,
            "asset_type": "GENERATED_IMAGE",
            "object_key": object_key,
            "width": width,
            "height": height,
            "duration_ms": None,
            "tags": ["generated", "fallback", "placeholder", need_id],
            "index_status": "PENDING",
        }
    )
    return material_id, object_key
