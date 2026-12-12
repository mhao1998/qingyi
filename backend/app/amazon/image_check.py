"""Amazon 主图合规检查：尺寸、比例、白底、主体占比、格式。

不做 OCR/Logo 识别（需要视觉模型），这部分明确标成 MANUAL，
避免把“没检测”说成“已通过”。
"""

from __future__ import annotations

import io
from typing import Any

from PIL import Image, UnidentifiedImageError

WHITE_THRESHOLD = 245
MAX_BYTES = 8 * 1024 * 1024


def _is_white(pixel: tuple[int, int, int]) -> bool:
    return all(channel >= WHITE_THRESHOLD for channel in pixel)


def _add(checks: list[dict[str, str]], check_id: str, label: str, level: str, message: str) -> None:
    checks.append({"id": check_id, "label": label, "level": level, "message": message})


def check_image(data: bytes, filename: str = "") -> dict[str, Any]:
    if not data:
        raise ValueError("图片为空")
    if len(data) > MAX_BYTES:
        raise ValueError("图片超过 8MB，请压缩后再上传")

    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("无法解析图片，请上传 JPG/PNG/WebP") from exc

    width, height = image.size
    if width < 10 or height < 10:
        raise ValueError("图片尺寸过小")

    image_format = (image.format or "UNKNOWN").upper()
    has_alpha = image.mode in ("RGBA", "LA")
    rgb = image.convert("RGB")

    # 边缘白底采样：上下左右各取一条，避免只测四个角
    border: list[tuple[int, int, int]] = []
    pixels = rgb.load()
    step = max(1, width // 200)
    for x in range(0, width, step):
        border.append(pixels[x, 0])
        border.append(pixels[x, height - 1])
    for y in range(0, height, step):
        border.append(pixels[0, y])
        border.append(pixels[width - 1, y])
    white_ratio = sum(1 for pixel in border if _is_white(pixel)) / max(len(border), 1)

    thumb = rgb.resize((200, 200))
    thumb_pixels = list(thumb.getdata())
    subject_ratio = sum(1 for pixel in thumb_pixels if not _is_white(pixel)) / max(len(thumb_pixels), 1)

    checks: list[dict[str, str]] = []
    min_side = min(width, height)
    if min_side >= 1000:
        _add(checks, "size", "最短边 ≥1000px", "PASS", f"{width}×{height}")
    elif min_side >= 500:
        _add(checks, "size", "最短边 ≥1000px", "WARN", f"{width}×{height}，建议 2000px 以上")
    else:
        _add(checks, "size", "最短边 ≥1000px", "FAIL", f"{width}×{height} 太小")

    ratio = width / height if height else 0
    if abs(ratio - 1) <= 0.1:
        _add(checks, "aspect", "主图比例 1:1", "PASS", f"{ratio:.2f}")
    elif abs(ratio - 1) <= 0.25:
        _add(checks, "aspect", "主图比例 1:1", "WARN", f"{ratio:.2f}，建议裁成正方形")
    else:
        _add(checks, "aspect", "主图比例 1:1", "FAIL", f"{ratio:.2f} 不符合主图比例")

    if white_ratio >= 0.9:
        _add(checks, "white", "纯白背景 ≥90%", "PASS", f"{white_ratio:.0%}")
    elif white_ratio >= 0.75:
        _add(checks, "white", "纯白背景 ≥90%", "WARN", f"{white_ratio:.0%}，边缘不够白")
    else:
        _add(checks, "white", "纯白背景 ≥90%", "FAIL", f"{white_ratio:.0%}，背景不是纯白")

    if 0.5 <= subject_ratio <= 0.95:
        _add(checks, "subject", "主体占比 50%-95%", "PASS", f"{subject_ratio:.0%}")
    elif 0.3 <= subject_ratio < 0.5:
        _add(checks, "subject", "主体占比 50%-95%", "WARN", f"{subject_ratio:.0%}，主体偏小")
    elif subject_ratio < 0.3:
        _add(checks, "subject", "主体占比 50%-95%", "FAIL", f"{subject_ratio:.0%}，主体太小或空白图")
    else:
        _add(checks, "subject", "主体占比 50%-95%", "WARN", f"{subject_ratio:.0%}，主体几乎占满画面")

    if image_format in {"JPEG", "PNG", "WEBP"}:
        _add(checks, "format", "格式 JPG/PNG/WebP", "PASS", image_format)
    else:
        _add(checks, "format", "格式 JPG/PNG/WebP", "WARN", image_format)

    if has_alpha:
        _add(checks, "alpha", "主图不要透明通道", "WARN", "检测到 alpha，建议铺白底后导出")

    manual_checks = [
        {"id": "text", "label": "画面无文字/促销角标", "level": "MANUAL"},
        {"id": "logo", "label": "画面无 Logo/水印/边框", "level": "MANUAL"},
    ]

    levels = {check["level"] for check in checks}
    if "FAIL" in levels:
        status = "FAIL"
    elif "WARN" in levels:
        status = "WARN"
    else:
        status = "PASS"

    return {
        "filename": filename,
        "status": status,
        "metrics": {
            "width": width,
            "height": height,
            "format": image_format,
            "file_kb": round(len(data) / 1024, 1),
            "aspect": round(ratio, 3),
            "white_ratio": round(white_ratio, 3),
            "subject_ratio": round(subject_ratio, 3),
        },
        "checks": checks,
        "manual_checks": manual_checks,
        "note": "文字/Logo/水印需要视觉模型或人工确认，未自动判定。",
    }
