"""从 Listing 拆出视觉需求。"""

from __future__ import annotations

from ...domain.schemas import ListingDraft, MaterialNeed


def analyze(
    draft: ListingDraft,
    product_name: str | None = None,
    spec_table: dict[str, str] | None = None,
) -> list[MaterialNeed]:
    """固定拆 4 个高价值视觉需求：主图、场景、规格、细节。"""

    title = draft.title
    bullets = draft.bullet_points
    name = product_name or " ".join(title.split()[:10])
    spec_bits = " ".join(
        str(value).replace(" ", "")
        for key, value in (spec_table or {}).items()
        if any(marker in key.lower() for marker in ("容量", "尺寸", "capacity", "dimension"))
    ).strip()
    spec_query = f"{name} specification dimensions {spec_bits} size chart".strip()

    return [
        MaterialNeed(
            need_id="need_hero",
            excerpt=title[:500],
            query=f"{name} white background product photo front view",
            preferred_asset_types=["IMAGE_WHITE_BG"],
        ),
        MaterialNeed(
            need_id="need_scene",
            excerpt=bullets[4][:500],
            query=f"{name} closet scene small apartment lifestyle",
            preferred_asset_types=["IMAGE_SCENE", "VIDEO_SCENE"],
        ),
        MaterialNeed(
            need_id="need_spec",
            excerpt=bullets[1][:500],
            query=spec_query,
            preferred_asset_types=["IMAGE_SPEC"],
        ),
        MaterialNeed(
            need_id="need_detail",
            excerpt=bullets[2][:500],
            query=f"{name} detail material handle close up",
            preferred_asset_types=["IMAGE_DETAIL", "VIDEO_CLIP"],
        ),
    ]
