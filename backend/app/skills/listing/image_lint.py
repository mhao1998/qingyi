"""主图规则自动校验：尺寸与背景。

数据来源是任务的素材匹配（material_match → material_asset）：尺寸取素材登记的长宽，
背景优先读实际文件——位图按边缘像素采样，SVG 解析画布底图填充色。
读不到图片时返回 no_data，不把「没检查」写成「通过」。
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from ...config import DATA_DIR  # noqa: F401  (保持与对象存储同一根目录)
from ...domain.schemas import LintIssue

OBJECTS_DIR = DATA_DIR / "objects"

# 「接近白」：最暗通道 ≥ 230 且色度 ≤ 18。
# 比 amazon/image_check.py 的 245 宽松，因为素材渲染常带极淡冷色底；
# 真正的纯白同样满足这个条件。
WHITE_MIN_CHANNEL = 230
WHITE_MAX_CHROMA = 18
SVG_NS = "{http://www.w3.org/2000/svg}"


def _rule(
    rules: list[dict[str, Any]],
    needle: str,
    rule_type: str | None = None,
) -> dict[str, Any] | None:
    for rule in rules:
        if rule_type is not None and str(rule.get("rule_type") or "") != rule_type:
            continue
        if needle in str(rule.get("id") or "").lower():
            return rule
    return None


def applied_rule_ids(rules: list[dict[str, Any]]) -> list[str]:
    """当前会自动校验的图片规则 ID。"""

    needles = ("min_size", "white_background", "images.max", "images.recommended")
    return sorted(
        str(rule.get("id"))
        for rule in (_rule(rules, needle) for needle in needles)
        if rule
    )


def _is_whiteish(pixel: tuple[int, ...]) -> bool:
    red, green, blue = pixel[:3]
    return min(red, green, blue) >= WHITE_MIN_CHANNEL and (max(red, green, blue) - min(red, green, blue)) <= WHITE_MAX_CHROMA


def _parse_color(value: str) -> tuple[int, int, int] | None:
    text = (value or "").strip().lower()
    if not text or text == "none" or text.startswith("url("):
        return None
    named = {"white": (255, 255, 255), "black": (0, 0, 0)}
    if text in named:
        return named[text]
    if text.startswith("#"):
        digits = text[1:]
        if len(digits) == 3:
            digits = "".join(ch * 2 for ch in digits)
        if len(digits) != 6:
            return None
        try:
            return tuple(int(digits[index : index + 2], 16) for index in (0, 2, 4))  # type: ignore[return-value]
        except ValueError:
            return None
    match = re.match(r"rgba?\(([^)]+)\)", text)
    if match:
        parts = [part.strip() for part in match.group(1).split(",")]
        try:
            return tuple(int(float(part)) for part in parts[:3])  # type: ignore[return-value]
        except ValueError:
            return None
    return None


def _svg_background(svg_text: str) -> float | None:
    """画布底区「接近白」的占比；解析不出来返回 None。"""

    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError:
        return None

    try:
        canvas_w = float(root.get("width") or 0)
        canvas_h = float(root.get("height") or 0)
    except ValueError:
        canvas_w = canvas_h = 0.0
    if not canvas_w or not canvas_h:
        view_box = (root.get("viewBox") or "").replace(",", " ").split()
        if len(view_box) == 4:
            try:
                canvas_w, canvas_h = float(view_box[2]), float(view_box[3])
            except ValueError:
                return None
    if not canvas_w or not canvas_h:
        return None

    colors: list[tuple[int, int, int]] = []
    gradient_ids: list[str] = []
    for element in root.iter():
        if element.tag not in {f"{SVG_NS}rect", f"{SVG_NS}image"}:
            continue
        try:
            width = float(element.get("width") or 0)
            height = float(element.get("height") or 0)
        except ValueError:
            continue
        # 只认铺满画布的那一层，局部小方块不当成背景
        if width < canvas_w * 0.95 or height < canvas_h * 0.95:
            continue
        fill = str(element.get("fill") or "")
        reference = re.match(r"url\(#([^)]+)\)", fill)
        if reference:
            gradient_ids.append(reference.group(1))
            continue
        color = _parse_color(fill)
        if color:
            colors.append(color)

    for gradient_id in gradient_ids:
        for element in root.iter():
            if element.get("id") != gradient_id:
                continue
            for stop in element.iter():
                if not stop.tag.endswith("stop"):
                    continue
                color = _parse_color(str(stop.get("stop-color") or ""))
                if color:
                    colors.append(color)

    if not colors:
        return None
    return sum(1 for color in colors if _is_whiteish(color)) / len(colors)


def _raster_background(path: Path) -> float | None:
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError:
        return None
    try:
        with Image.open(path) as raw:
            raw.load()
            rgb = raw.convert("RGB")
    except (UnidentifiedImageError, OSError):
        return None

    width, height = rgb.size
    if width < 10 or height < 10:
        return None
    pixels = rgb.load()
    step = max(1, width // 200)
    samples: list[tuple[int, ...]] = []
    for x in range(0, width, step):
        samples.append(pixels[x, 0])
        samples.append(pixels[x, height - 1])
    for y in range(0, height, step):
        samples.append(pixels[0, y])
        samples.append(pixels[width - 1, y])
    return sum(1 for pixel in samples if _is_whiteish(pixel)) / max(len(samples), 1)


def background_ratio(image: dict[str, Any] | None) -> float | None:
    """主图背景「接近白」的占比；文件缺失或格式不支持时返回 None。"""

    if not image or not image.get("path"):
        return None
    path = Path(str(image["path"]))
    if not path.is_file():
        return None
    try:
        if path.suffix.lower() == ".svg":
            return _svg_background(path.read_text(encoding="utf-8"))
        return _raster_background(path)
    except OSError:
        return None


def _min_side(value: Any) -> int | None:
    match = re.search(r"(\d+)\s*[x×]\s*(\d+)", str(value))
    if match:
        return min(int(match.group(1)), int(match.group(2)))
    match = re.search(r"\d+", str(value))
    return int(match.group()) if match else None


def _count(value: Any) -> int | None:
    match = re.search(r"\d+", str(value))
    return int(match.group()) if match else None


def check(
    rules: list[dict[str, Any]],
    images: list[dict[str, Any]] | None = None,
) -> tuple[list[LintIssue], set[str], set[str]]:
    """按 Listing 图片清单校验图片规则。

    ``images`` 是已排序的上架图片清单（第一张为主图）。
    返回 (issues, 已校验规则 ID, 无数据规则 ID)。
    """

    image_list = list(images or [])
    size_rule = _rule(rules, "min_size")
    white_rule = _rule(rules, "white_background")
    max_rule = _rule(rules, "images.max")
    recommend_rule = _rule(rules, "images.recommended")

    issues: list[LintIssue] = []
    checked: set[str] = set()
    no_data: set[str] = set()
    ids = {
        "size": str(size_rule.get("id")) if size_rule else "",
        "white": str(white_rule.get("id")) if white_rule else "",
        "max": str(max_rule.get("id")) if max_rule else "",
        "recommend": str(recommend_rule.get("id")) if recommend_rule else "",
    }

    # 清单为空说明还没跑到素材匹配，四条规则都算待补，不能当成通过
    if not image_list:
        no_data.update(rule_id for rule_id in ids.values() if rule_id)
        return issues, checked, no_data

    main = image_list[0]
    if size_rule:
        limit = _min_side(size_rule.get("value"))
        width = int(main.get("width") or 0)
        height = int(main.get("height") or 0)
        if not limit or not width or not height:
            no_data.add(ids["size"])
        else:
            checked.add(ids["size"])
            if min(width, height) < limit:
                issues.append(
                    LintIssue(
                        code="IMAGE_TOO_SMALL",
                        level="ERROR",
                        field="main_image",
                        message=f"主图 {width}×{height}，短边小于 {limit}px。",
                        rule_id=ids["size"],
                    )
                )

    if white_rule:
        ratio = background_ratio(main)
        if ratio is None:
            no_data.add(ids["white"])
        else:
            checked.add(ids["white"])
            if ratio < 0.75:
                issues.append(
                    LintIssue(
                        code="IMAGE_NOT_WHITE_BG",
                        level="ERROR",
                        field="main_image",
                        message=f"主图背景接近白的占比 {ratio:.0%}，低于 75%，需要换白底图。",
                        rule_id=ids["white"],
                    )
                )
            elif ratio < 0.9:
                issues.append(
                    LintIssue(
                        code="IMAGE_BG_NEAR_WHITE",
                        level="WARNING",
                        field="main_image",
                        message=f"主图背景接近白的占比 {ratio:.0%}，边缘有杂色。",
                        rule_id=ids["white"],
                    )
                )

    if max_rule:
        limit = _count(max_rule.get("value"))
        if not limit:
            no_data.add(ids["max"])
        else:
            checked.add(ids["max"])
            if len(image_list) > limit:
                issues.append(
                    LintIssue(
                        code="IMAGE_TOO_MANY",
                        level="ERROR",
                        field="images",
                        message=f"Listing 图片 {len(image_list)} 张，超过平台上限 {limit} 张。",
                        rule_id=ids["max"],
                    )
                )

    if recommend_rule:
        limit = _count(recommend_rule.get("value"))
        if not limit:
            no_data.add(ids["recommend"])
        else:
            checked.add(ids["recommend"])
            if len(image_list) < limit:
                issues.append(
                    LintIssue(
                        code="IMAGE_NOT_ENOUGH",
                        level="WARNING",
                        field="images",
                        message=f"Listing 图片 {len(image_list)} 张，少于建议的 {limit} 张。",
                        rule_id=ids["recommend"],
                    )
                )

    return issues, checked, no_data
