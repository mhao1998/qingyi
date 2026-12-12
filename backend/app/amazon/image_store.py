"""Amazon 图片素材入库：来源、授权、哈希、合规状态。"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..db import get_conn
from .image_check import check_image

IMAGE_DIR = Path(__file__).resolve().parents[3] / "data" / "objects" / "amazon_images"
LICENSE_STATUS = {"unknown", "authorized", "generated"}
SOURCE_SITES = {"upload", "taobao", "douyin", "1688", "priceza", "supplier", "other"}


def _record(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "filename": row["filename"],
        "object_key": row["object_key"],
        "source_url": row["source_url"] or "",
        "source_site": row["source_site"],
        "license_status": row["license_status"],
        "sha256": row["sha256"],
        "width": row["width"],
        "height": row["height"],
        "check_status": row["check_status"],
        "created_at": row["created_at"],
        "file_url": f"/api/amazon/images/{row['id']}/file",
    }


def save_image(
    data: bytes,
    filename: str,
    source_url: str = "",
    source_site: str = "upload",
    license_status: str = "authorized",
) -> dict[str, Any]:
    if license_status not in LICENSE_STATUS:
        raise ValueError("license_status 必须是 unknown/authorized/generated")
    if source_site not in SOURCE_SITES:
        raise ValueError("source_site 不合法")
    if not data:
        raise ValueError("图片为空")

    result = check_image(data, filename)
    sha256 = hashlib.sha256(data).hexdigest()
    with get_conn() as conn:
        existing = conn.execute("SELECT * FROM amazon_image WHERE sha256 = ?", (sha256,)).fetchone()
    if existing is not None:
        return {"image": _record(existing), "check": result, "deduped": True}

    image_id = f"img_{sha256[:12]}"
    image_format = str(result["metrics"]["format"]).lower()
    extension = "jpg" if image_format == "jpeg" else image_format
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    path = IMAGE_DIR / f"{image_id}.{extension}"
    path.write_bytes(data)
    object_key = str(path.relative_to(IMAGE_DIR.parent.parent))

    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO amazon_image
                (id, filename, object_key, source_url, source_site, license_status,
                 sha256, width, height, check_status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                image_id,
                filename or f"{image_id}.{extension}",
                object_key,
                source_url,
                source_site,
                license_status,
                sha256,
                result["metrics"]["width"],
                result["metrics"]["height"],
                result["status"],
                created_at,
            ),
        )
        row = conn.execute("SELECT * FROM amazon_image WHERE id = ?", (image_id,)).fetchone()
    return {"image": _record(row), "check": result, "deduped": False}


def list_images(limit: int = 20) -> list[dict[str, Any]]:
    limit = max(1, min(limit, 100))
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM amazon_image ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [_record(row) for row in rows]


def get_image(image_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM amazon_image WHERE id = ?", (image_id,)).fetchone()
    return _record(row) if row else None


def update_license(image_id: str, license_status: str) -> dict[str, Any] | None:
    if license_status not in LICENSE_STATUS:
        raise ValueError("license_status 必须是 unknown/authorized/generated")
    with get_conn() as conn:
        cursor = conn.execute(
            "UPDATE amazon_image SET license_status = ? WHERE id = ?",
            (license_status, image_id),
        )
        if cursor.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM amazon_image WHERE id = ?", (image_id,)).fetchone()
    return _record(row)


def object_path(image: dict[str, Any]) -> Path:
    return IMAGE_DIR / Path(image["object_key"]).name


def image_assets(image_ids: list[str]) -> dict[str, Any]:
    images = [image for image_id in image_ids if (image := get_image(image_id)) is not None]
    # Demo 模式：不做授权拦截，只保留字段用于展示来源。
    unknown = [image for image in images if image["license_status"] == "unknown"]
    return {
        "items": images,
        "blocked": [],
        "export_ready": True,
        "unknown_count": len(unknown),
    }
