"""示意素材渲染：没有真实拍摄素材时，生成版式完整、可直接用于上架检查的占位图。

占位图不是空白灰块：它带上素材类型、need、商品名、尺寸与「待替换真实素材」标识，
让素材匹配、G3 确认、上架包与图片检查在没有真图时也能跑完整链路。
"""

from __future__ import annotations

import re
from xml.sax.saxutils import escape

FONT = "'Microsoft YaHei', 'PingFang SC', 'Noto Sans SC', Arial, sans-serif"

# 素材类型 → 场景与版式
SCENES: dict[str, dict[str, str]] = {
    "white": {"label": "主图 · 纯白底", "bg": "#f4f7fb", "bg2": "#eaf1f8", "face": "#dce8f4", "top": "#f0f6fc", "side": "#c2d5e7", "line": "#93aac1", "text": "#22384f"},
    "scene": {"label": "场景图 · 生活场景", "bg": "#f3f5ef", "bg2": "#e7ece0", "face": "#e2ead9", "top": "#f3f7ec", "side": "#c9d5bd", "line": "#9aa88f", "text": "#2f3d2c"},
    "spec": {"label": "规格图 · 尺寸参数", "bg": "#f3f6fa", "bg2": "#e8eef6", "face": "#e4edf7", "top": "#f5f9ff", "side": "#c6d8e9", "line": "#8fa9c2", "text": "#233a52"},
    "detail": {"label": "细节图 · 工艺特写", "bg": "#f8f4ee", "bg2": "#f0e8dc", "face": "#efe2d0", "top": "#faf4ea", "side": "#d8c3a8", "line": "#b39674", "text": "#4a3521"},
    "aplus": {"label": "A+ 模块 · 图文版位", "bg": "#f5f5fa", "bg2": "#ebebf4", "face": "#e7e9f5", "top": "#f7f8fd", "side": "#c9cee3", "line": "#97a0bd", "text": "#2c3350"},
    "video": {"label": "视频封面 · 9:16", "bg": "#22314b", "bg2": "#16233a", "face": "#2f4466", "top": "#3b5478", "side": "#243653", "line": "#7e9ac2", "text": "#f2f6fb"},
}

ASSET_SCENE: dict[str, str] = {
    "IMAGE_WHITE_BG": "white",
    "IMAGE_SCENE": "scene",
    "IMAGE_LIFESTYLE": "scene",
    "IMAGE_SPEC": "spec",
    "IMAGE_DETAIL": "detail",
    "IMAGE_A_PLUS": "aplus",
    "IMAGE_APLUS": "aplus",
    "VIDEO_CLIP": "video",
    "VIDEO_SCENE": "video",
}


def pick_scene(asset_types: list[str] | None, label: str = "") -> str:
    """按 need 的期望素材类型选版式，没有类型时按文案关键词兜底。"""

    for asset_type in asset_types or []:
        scene = ASSET_SCENE.get(str(asset_type).upper())
        if scene:
            return scene
    text = label or ""
    if any(word in text for word in ("尺寸", "规格", "容量", "dimension", "size", "spec")):
        return "spec"
    if any(word in text for word in ("场景", "生活", "scenario", "scene", "lifestyle")):
        return "scene"
    if any(word in text for word in ("细节", "提手", "拉链", "detail", "close-up")):
        return "detail"
    if any(word in text for word in ("视频", "video", "demo")):
        return "video"
    return "white"


def _attr(value: object) -> str:
    return escape(str(value), {'"': "&quot;"})


def _text_width(ch: str) -> float:
    return 1.0 if ord(ch) > 0x2E80 else 0.55


def _wrap(text: str, limit: float) -> list[str]:
    """按中英混排宽度折行，英文按词切分，避免标题被拦腰截断。"""

    tokens = re.findall(r"[\u4e00-\u9fff]|[^\s\u4e00-\u9fff]+|\s+", (text or "").strip())
    lines: list[str] = []
    current = ""
    width = 0.0
    for token in tokens:
        token_width = sum(_text_width(ch) for ch in token)
        if current and width + token_width > limit:
            lines.append(current.rstrip())
            current = "" if token.isspace() else token
            width = 0.0 if token.isspace() else token_width
            continue
        if not current and token.isspace():
            continue
        current += token
        width += token_width
    if current.strip():
        lines.append(current.rstrip())
    return lines[:3]


def _box(cx: float, cy: float, w: float, h: float, scene: dict[str, str], scale: float) -> str:
    """画一个带透视与提手的收纳盒，作为各类素材的统一主体。"""

    x0, y0 = cx - w / 2, cy - h / 2
    depth_x, depth_y = w * 0.16, h * 0.14
    front_h = h * 0.8
    return "\n".join(
        [
            f'<ellipse cx="{cx:.0f}" cy="{y0 + front_h + depth_y * 0.9:.0f}" rx="{w * 0.56:.0f}" ry="{h * 0.06:.0f}" fill="#000000" opacity="0.08"/>',
            f'<polygon points="{x0:.0f},{y0:.0f} {x0 + w:.0f},{y0:.0f} {x0 + w + depth_x:.0f},{y0 - depth_y:.0f} {x0 + depth_x:.0f},{y0 - depth_y:.0f}" fill="{scene["top"]}" stroke="{scene["line"]}" stroke-width="{max(2, 3 * scale):.0f}"/>',
            f'<polygon points="{x0 + w:.0f},{y0:.0f} {x0 + w + depth_x:.0f},{y0 - depth_y:.0f} {x0 + w + depth_x:.0f},{y0 + front_h - depth_y:.0f} {x0 + w:.0f},{y0 + front_h:.0f}" fill="{scene["side"]}" stroke="{scene["line"]}" stroke-width="{max(2, 3 * scale):.0f}"/>',
            f'<rect x="{x0 + w * 0.14:.0f}" y="{y0 + front_h * 0.1:.0f}" width="{w * 0.72:.0f}" height="{front_h * 0.82:.0f}" rx="{18 * scale:.0f}" fill="{scene["face"]}" stroke="{scene["line"]}" stroke-width="{max(2, 3 * scale):.0f}"/>',
            f'<rect x="{cx - w * 0.13:.0f}" y="{y0 + front_h * 0.26:.0f}" width="{w * 0.26:.0f}" height="{front_h * 0.1:.0f}" rx="{front_h * 0.05:.0f}" fill="none" stroke="{scene["line"]}" stroke-width="{max(3, 5 * scale):.0f}"/>',
            f'<line x1="{x0 + w * 0.16:.0f}" y1="{y0 + front_h * 0.16:.0f}" x2="{x0 + w * 0.84:.0f}" y2="{y0 + front_h * 0.16:.0f}" stroke="{scene["line"]}" stroke-width="{max(1, 2 * scale):.0f}" stroke-dasharray="{8 * scale:.0f} {6 * scale:.0f}" opacity="0.7"/>',
            f'<circle cx="{x0 + w * 0.24:.0f}" cy="{y0 + front_h * 0.72:.0f}" r="{6 * scale:.0f}" fill="{scene["line"]}" opacity="0.65"/>',
            f'<circle cx="{x0 + w * 0.32:.0f}" cy="{y0 + front_h * 0.72:.0f}" r="{6 * scale:.0f}" fill="{scene["line"]}" opacity="0.45"/>',
            f'<circle cx="{x0 + w * 0.40:.0f}" cy="{y0 + front_h * 0.72:.0f}" r="{6 * scale:.0f}" fill="{scene["line"]}" opacity="0.3"/>',
        ]
    )


def _scene_backdrop(width: int, height: int, scene: dict[str, str], scale: float) -> str:
    floor = height * 0.68
    return "\n".join(
        [
            f'<rect x="0" y="{floor:.0f}" width="{width}" height="{height - floor:.0f}" fill="{scene["bg2"]}"/>',
            f'<line x1="0" y1="{floor:.0f}" x2="{width}" y2="{floor:.0f}" stroke="{scene["line"]}" stroke-width="{max(1, 2 * scale):.0f}" opacity="0.35"/>',
            f'<rect x="{width * 0.08:.0f}" y="{floor - height * 0.16:.0f}" width="{width * 0.84:.0f}" height="{height * 0.16:.0f}" rx="{16 * scale:.0f}" fill="{scene["face"]}" opacity="0.45"/>',
            f'<ellipse cx="{width * 0.5:.0f}" cy="{floor + height * 0.1:.0f}" rx="{width * 0.3:.0f}" ry="{height * 0.06:.0f}" fill="{scene["side"]}" opacity="0.5"/>',
        ]
    )


def _plant(x: float, y: float, scale: float, scene: dict[str, str]) -> str:
    return "\n".join(
        [
            f'<rect x="{x - 26 * scale:.0f}" y="{y - 34 * scale:.0f}" width="{52 * scale:.0f}" height="{54 * scale:.0f}" rx="{10 * scale:.0f}" fill="{scene["side"]}" stroke="{scene["line"]}" stroke-width="{max(1, 2 * scale):.0f}"/>',
            f'<path d="M{x:.0f},{y - 40 * scale:.0f} q{-18 * scale:.0f},{-46 * scale:.0f} {-34 * scale:.0f},{-58 * scale:.0f} q{6 * scale:.0f},{40 * scale:.0f} {34 * scale:.0f},{58 * scale:.0f}" fill="{scene["face"]}" stroke="{scene["line"]}" stroke-width="{max(1, 2 * scale):.0f}"/>',
            f'<path d="M{x:.0f},{y - 42 * scale:.0f} q{16 * scale:.0f},{-50 * scale:.0f} {40 * scale:.0f},{-62 * scale:.0f} q{-4 * scale:.0f},{44 * scale:.0f} {-40 * scale:.0f},{62 * scale:.0f}" fill="{scene["top"]}" stroke="{scene["line"]}" stroke-width="{max(1, 2 * scale):.0f}"/>',
        ]
    )


def _spec_marks(cx: float, cy: float, w: float, h: float, scale: float, scene: dict[str, str], specs: dict[str, str]) -> str:
    x0 = cx - w / 2
    x1 = cx + w / 2
    bottom = cy + h * 0.42
    values = [value for value in specs.values() if value][:2]
    parts = [
        f'<line x1="{x0:.0f}" y1="{bottom + 42 * scale:.0f}" x2="{x1:.0f}" y2="{bottom + 42 * scale:.0f}" stroke="{scene["line"]}" stroke-width="{max(1, 2 * scale):.0f}"/>',
    ]
    for pos in (x0, x1):
        parts.append(
            f'<line x1="{pos:.0f}" y1="{bottom + 30 * scale:.0f}" x2="{pos:.0f}" y2="{bottom + 54 * scale:.0f}" stroke="{scene["line"]}" stroke-width="{max(1, 2 * scale):.0f}"/>'
        )
    parts.append(
        f'<line x1="{x1 + 46 * scale:.0f}" y1="{cy - h * 0.4:.0f}" x2="{x1 + 46 * scale:.0f}" y2="{cy + h * 0.4:.0f}" stroke="{scene["line"]}" stroke-width="{max(1, 2 * scale):.0f}"/>'
    )
    for pos in (cy - h * 0.4, cy + h * 0.4):
        parts.append(
            f'<line x1="{x1 + 34 * scale:.0f}" y1="{pos:.0f}" x2="{x1 + 58 * scale:.0f}" y2="{pos:.0f}" stroke="{scene["line"]}" stroke-width="{max(1, 2 * scale):.0f}"/>'
        )
    if values:
        parts.append(
            f'<text x="{cx:.0f}" y="{bottom + 78 * scale:.0f}" font-family="{FONT}" font-size="{22 * scale:.0f}" text-anchor="middle" fill="{scene["text"]}" opacity="0.75">{_attr(values[0][:22])}</text>'
        )
    if len(values) > 1:
        parts.append(
            f'<text x="{x1 + 78 * scale:.0f}" y="{cy:.0f}" font-family="{FONT}" font-size="{20 * scale:.0f}" fill="{scene["text"]}" opacity="0.75">{_attr(values[1][:16])}</text>'
        )
    return "\n".join(parts)


def _detail_zoom(cx: float, cy: float, scale: float, scene: dict[str, str]) -> str:
    radius = 190 * scale
    return "\n".join(
        [
            f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="{radius:.0f}" fill="{scene["top"]}" stroke="{scene["line"]}" stroke-width="{max(2, 4 * scale):.0f}"/>',
            f'<rect x="{cx - radius * 0.62:.0f}" y="{cy - radius * 0.12:.0f}" width="{radius * 1.24:.0f}" height="{radius * 0.28:.0f}" rx="{radius * 0.14:.0f}" fill="none" stroke="{scene["text"]}" stroke-width="{max(3, 8 * scale):.0f}" opacity="0.55"/>',
            f'<line x1="{cx - radius * 0.62:.0f}" y1="{cy + radius * 0.02:.0f}" x2="{cx + radius * 0.62:.0f}" y2="{cy + radius * 0.02:.0f}" stroke="{scene["text"]}" stroke-width="{max(1, 2 * scale):.0f}" stroke-dasharray="{10 * scale:.0f} {8 * scale:.0f}" opacity="0.45"/>',
            f'<line x1="{cx + radius * 0.3:.0f}" y1="{cy - radius * 1.05:.0f}" x2="{cx + radius * 1.05:.0f}" y2="{cy - radius * 0.55:.0f}" stroke="{scene["line"]}" stroke-width="{max(1, 2 * scale):.0f}"/>',
            f'<circle cx="{cx + radius * 0.3:.0f}" cy="{cy - radius * 1.05:.0f}" r="{6 * scale:.0f}" fill="{scene["line"]}"/>',
            f'<circle cx="{cx + radius * 1.05:.0f}" cy="{cy - radius * 0.55:.0f}" r="{6 * scale:.0f}" fill="{scene["line"]}"/>',
        ]
    )


def _aplus(cx: float, cy: float, width: int, scale: float, scene: dict[str, str]) -> str:
    panel_w = width * 0.62
    panel_h = 150 * scale
    parts = []
    for index in range(3):
        y = cy - panel_h * 1.6 + index * (panel_h + 26 * scale)
        parts.append(
            f'<rect x="{cx - panel_w / 2:.0f}" y="{y:.0f}" width="{panel_w:.0f}" height="{panel_h:.0f}" rx="{14 * scale:.0f}" fill="{scene["top"]}" stroke="{scene["line"]}" stroke-width="{max(1, 2 * scale):.0f}"/>'
        )
        parts.append(
            f'<rect x="{cx - panel_w / 2 + 22 * scale:.0f}" y="{y + 22 * scale:.0f}" width="{panel_h - 44 * scale:.0f}" height="{panel_h - 44 * scale:.0f}" rx="{10 * scale:.0f}" fill="{scene["face"]}" stroke="{scene["line"]}" stroke-width="{max(1, 2 * scale):.0f}"/>'
        )
        for line in range(3):
            line_w = panel_w * (0.5 - line * 0.09)
            parts.append(
                f'<rect x="{cx - panel_w / 2 + panel_h - 6 * scale:.0f}" y="{y + (42 + line * 30) * scale:.0f}" width="{line_w:.0f}" height="{10 * scale:.0f}" rx="{5 * scale:.0f}" fill="{scene["line"]}" opacity="{0.55 - line * 0.12:.2f}"/>'
            )
    return "\n".join(parts)


def _video(cx: float, cy: float, scale: float, scene: dict[str, str]) -> str:
    return "\n".join(
        [
            f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="{86 * scale:.0f}" fill="#ffffff" opacity="0.16"/>',
            f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="{64 * scale:.0f}" fill="#ffffff" opacity="0.9"/>',
            f'<polygon points="{cx - 22 * scale:.0f},{cy - 36 * scale:.0f} {cx - 22 * scale:.0f},{cy + 36 * scale:.0f} {cx + 42 * scale:.0f},{cy:.0f}" fill="{scene["bg"]}"/>',
            f'<rect x="{cx - 120 * scale:.0f}" y="{cy + 120 * scale:.0f}" width="{240 * scale:.0f}" height="{10 * scale:.0f}" rx="{5 * scale:.0f}" fill="#ffffff" opacity="0.3"/>',
            f'<rect x="{cx - 120 * scale:.0f}" y="{cy + 120 * scale:.0f}" width="{96 * scale:.0f}" height="{10 * scale:.0f}" rx="{5 * scale:.0f}" fill="#ffffff" opacity="0.85"/>',
        ]
    )


def render_svg(
    *,
    scene: str,
    title: str,
    subtitle: str = "",
    need_id: str = "",
    width: int = 1200,
    height: int = 1200,
    specs: dict[str, str] | None = None,
    footer: str = "示意占位图 · 替换真实素材后自动继承该 need",
) -> str:
    """生成一张带类型标识、商品信息和尺寸标注的示意素材。"""

    palette = SCENES.get(scene, SCENES["white"])
    scale = min(width, height) / 1200
    cx, cy = width / 2, height * 0.45
    specs = specs or {}

    body: list[str] = []
    if scene == "scene":
        body.append(_scene_backdrop(width, height, palette, scale))
        body.append(_box(cx, cy + 30 * scale, 420 * scale, 360 * scale, palette, scale))
        body.append(_plant(cx + 330 * scale, cy + 210 * scale, scale, palette))
    elif scene == "spec":
        body.append(_box(cx, cy, 430 * scale, 380 * scale, palette, scale))
        body.append(_spec_marks(cx, cy, 430 * scale, 380 * scale, scale, palette, specs))
    elif scene == "detail":
        body.append(_detail_zoom(cx, cy, scale, palette))
    elif scene == "aplus":
        body.append(_aplus(cx, cy, width, scale, palette))
    elif scene == "video":
        body.append(_video(cx, cy, scale, palette))
    else:
        body.append(_box(cx, cy, 460 * scale, 400 * scale, palette, scale))

    title_lines = _wrap(title, 26 if width < 1000 else 30)
    title_block = []
    for index, line in enumerate(title_lines[:2]):
        title_block.append(
            f'<text x="{cx:.0f}" y="{height - (150 - index * 40) * scale:.0f}" font-family="{FONT}" '
            f'font-size="{34 * scale:.0f}" font-weight="600" text-anchor="middle" fill="{palette["text"]}">{_attr(line)}</text>'
        )
    subtitle_y = height - (86 * scale)
    spec_text = " · ".join(f"{key} {value}" for key, value in specs.items() if value)[:90]
    footer_text = f"{subtitle}  {spec_text}".strip()

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0.6" y2="1">
      <stop offset="0%" stop-color="{palette["bg"]}"/>
      <stop offset="100%" stop-color="{palette["bg2"]}"/>
    </linearGradient>
  </defs>
  <rect width="{width}" height="{height}" fill="url(#bg)"/>
  <rect x="{56 * scale:.0f}" y="{56 * scale:.0f}" width="{width - 112 * scale:.0f}" height="{height - 112 * scale:.0f}" rx="{28 * scale:.0f}" fill="none" stroke="{palette["line"]}" stroke-width="{max(1, 2 * scale):.0f}" stroke-dasharray="{12 * scale:.0f} {10 * scale:.0f}" opacity="0.35"/>
  <rect x="{84 * scale:.0f}" y="{84 * scale:.0f}" width="{246 * scale:.0f}" height="{46 * scale:.0f}" rx="{23 * scale:.0f}" fill="{palette["top"]}" stroke="{palette["line"]}" stroke-width="{max(1, 2 * scale):.0f}"/>
  <text x="{207 * scale:.0f}" y="{114 * scale:.0f}" font-family="{FONT}" font-size="{20 * scale:.0f}" font-weight="600" text-anchor="middle" fill="{palette["text"]}">{_attr(palette["label"])}</text>
  {f'<text x="{width - 100 * scale:.0f}" y="{114 * scale:.0f}" font-family="{FONT}" font-size="{18 * scale:.0f}" text-anchor="end" fill="{palette["text"]}" opacity="0.7">{_attr(need_id)}</text>' if need_id else ''}
  {''.join(body)}
  {''.join(title_block)}
  <text x="{cx:.0f}" y="{subtitle_y:.0f}" font-family="{FONT}" font-size="{20 * scale:.0f}" text-anchor="middle" fill="{palette["text"]}" opacity="0.72">{_attr(footer_text[:110])}</text>
  <line x1="{120 * scale:.0f}" y1="{height - 62 * scale:.0f}" x2="{width - 120 * scale:.0f}" y2="{height - 62 * scale:.0f}" stroke="{palette["line"]}" stroke-width="{max(1, 1.5 * scale):.0f}" opacity="0.4"/>
  <text x="{cx:.0f}" y="{height - 30 * scale:.0f}" font-family="{FONT}" font-size="{16 * scale:.0f}" text-anchor="middle" fill="{palette["text"]}" opacity="0.55">{_attr(footer)} · {width}×{height}</text>
</svg>'''
