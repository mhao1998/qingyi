"""8 步素材资产化的步骤定义与 P0 模拟处理器。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable

from ...config import DATA_DIR
from ...graph import repository as repo

STEP_DEFINITIONS: list[tuple[str, int, str]] = [
    ("PREPARE_VIDEO", 10, "转码裁切"),
    ("EXTRACT_AUDIO", 20, "提取音频"),
    ("ASR_TRANSCRIBE", 30, "ASR 转写"),
    ("STRUCTURE_SELLING_POINTS", 40, "卖点/规格结构化"),
    ("SEGMENT_SHOTS", 50, "镜头切片"),
    ("RENDER_VARIANTS", 60, "多规格渲染"),
    ("BUILD_METADATA", 70, "元数据/标签"),
    ("INDEX_MATERIALS", 80, "建索引"),
]

TRANSCRIPTS_PATH = Path(__file__).resolve().parents[2] / "fixtures" / "transcripts.json"


def _safe(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", value)


def _tags(asset: dict[str, Any]) -> list[str]:
    try:
        return json.loads(asset.get("tags_json") or "[]")
    except Exception:
        return []


def _facts_specs(facts: list[dict[str, Any]]) -> dict[str, str]:
    return {row["name"]: f"{row['value']}{row['unit'] or ''}" for row in facts}


def prepare_video(ctx: dict[str, Any]) -> dict[str, Any]:
    asset = ctx["asset"]
    return {
        "asset_id": asset["id"],
        "object_key": asset["object_key"],
        "normalized": True,
        "note": "P0 模拟转码；真实 FFmpeg 在 P1",
    }


def extract_audio(ctx: dict[str, Any]) -> dict[str, Any]:
    asset = ctx["asset"]
    return {
        "audio_key": f"derived/{_safe(asset['id'])}/audio.wav",
        "sample_rate": 16000,
        "note": "P0 模拟音频提取",
    }


def asr_transcribe(ctx: dict[str, Any]) -> dict[str, Any]:
    asset = ctx["asset"]
    transcripts = json.loads(TRANSCRIPTS_PATH.read_text(encoding="utf-8"))
    text = transcripts.get(
        asset["id"],
        f"Product asset {asset['id']} with tags: {', '.join(_tags(asset))}.",
    )
    return {"text": text, "language": "en", "source": "fixture_transcript"}


def structure_selling_points(ctx: dict[str, Any]) -> dict[str, Any]:
    specs = _facts_specs(ctx.get("facts", []))
    selling_points = []
    for key in ("capacity", "material", "dimensions", "fold_time", "folded_thickness", "load_per_tier", "tiers"):
        if key in specs:
            selling_points.append(f"{key}: {specs[key]}")
    return {"selling_points": selling_points, "specs": specs}


def segment_shots(ctx: dict[str, Any]) -> dict[str, Any]:
    asset = ctx["asset"]
    duration = int(asset.get("duration_ms") or 0)
    if duration <= 0:
        return {"clips": [{"start_ms": 0, "end_ms": 3000, "label": "static"}]}
    boundaries = [0, int(duration * 0.3), int(duration * 0.7), duration]
    clips = [
        {
            "start_ms": boundaries[index],
            "end_ms": boundaries[index + 1],
            "label": f"shot_{index + 1}",
        }
        for index in range(3)
    ]
    return {"clips": clips}


def render_variants(ctx: dict[str, Any]) -> dict[str, Any]:
    asset = ctx["asset"]
    base = DATA_DIR / "objects" / "derived" / _safe(asset["id"])
    base.mkdir(parents=True, exist_ok=True)
    variants = []
    for ratio, width, height in (("1:1", 1200, 1200), ("16:9", 1920, 1080), ("9:16", 1080, 1920)):
        name = ratio.replace(":", "x")
        path = base / f"{name}.svg"
        path.write_text(
            f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">
  <rect width="{width}" height="{height}" fill="#f7f9fb"/>
  <rect x="80" y="80" width="{width - 160}" height="{height - 160}" fill="#e6eef7" stroke="#8a9bb0" stroke-width="8"/>
  <text x="{width // 2}" y="{height // 2}" font-size="40" font-family="Arial, sans-serif" text-anchor="middle" fill="#243b53">{ratio} VARIANT</text>
</svg>''',
            encoding="utf-8",
        )
        variants.append(
            {
                "ratio": ratio,
                "object_key": f"derived/{_safe(asset['id'])}/{name}.svg",
                "width": width,
                "height": height,
            }
        )
    return {"variants": variants}


def build_metadata(ctx: dict[str, Any]) -> dict[str, Any]:
    asset = ctx["asset"]
    asr = ctx["artifacts"].get("ASR_TRANSCRIBE", {})
    structure = ctx["artifacts"].get("STRUCTURE_SELLING_POINTS", {})
    tags = list(dict.fromkeys(_tags(asset) + structure.get("selling_points", [])))
    return {
        "tags": tags,
        "transcript": asr.get("text", ""),
        "selling_points": structure.get("selling_points", []),
    }


def index_materials(ctx: dict[str, Any]) -> dict[str, Any]:
    asset = ctx["asset"]
    metadata = ctx["artifacts"].get("BUILD_METADATA", {})
    tags = metadata.get("tags", _tags(asset))
    repo.update_material_index(asset["id"], "INDEXED", tags)
    return {
        "indexed": True,
        "index_status": "INDEXED",
        "document_count": 1,
        "tags": tags,
    }


STEP_HANDLERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "PREPARE_VIDEO": prepare_video,
    "EXTRACT_AUDIO": extract_audio,
    "ASR_TRANSCRIBE": asr_transcribe,
    "STRUCTURE_SELLING_POINTS": structure_selling_points,
    "SEGMENT_SHOTS": segment_shots,
    "RENDER_VARIANTS": render_variants,
    "BUILD_METADATA": build_metadata,
    "INDEX_MATERIALS": index_materials,
}
