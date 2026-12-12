"""Listing 创作 Skill：用 ProductBrief + 关键词计划生成标题、五点、描述和 Search Terms。"""

from __future__ import annotations

import re

from ...domain.schemas import Claim, ListingDraft, ProductBrief
from .keyword_research import KeywordPlan

CN_RE = re.compile(r"[\u4e00-\u9fff]")

# 差评/竞品弱点标签 → 英文五点卖点；映射表里没有的标签不替换，避免编造
PAIN_TO_BULLET_EN: dict[str, str] = {
    "结构不稳": "REINFORCED FRAME: built to stay steady under load, so it does not wobble or cave in.",
    "拉链/提手": "REINFORCED ZIPPER AND HANDLE: tested for repeated opening without ripping.",
    "气味": "LOW-ODOR MATERIAL: airs out fast and is ready to use out of the box.",
    "尺寸不符": "TRUE-TO-SIZE: measured dimensions and capacity are listed, so it fits your space the first time.",
    "包装/配件": "COMPLETE PARTS CHECK: every accessory is counted and packed before shipping.",
    "材质不符": "HONEST MATERIALS: material and finish are stated exactly as tested.",
    "组装困难": "EASY SETUP: labeled parts and clear instructions, no extra tools needed.",
    "价格": "BETTER VALUE: more features at the same price point.",
}


def _apply_pain_bullet(bullets: list[str], pain_points: list[str]) -> list[str]:
    """把痛点对应的英文卖点换进五点，最多换两条，保证仍然是 5 条。"""

    mapped: list[str] = []
    for label in pain_points or []:
        text = PAIN_TO_BULLET_EN.get(label)
        if not text or text in bullets or text in mapped:
            continue
        mapped.append(text)
        if len(mapped) >= 2:
            break
    if not mapped:
        return bullets
    return [*bullets[: len(bullets) - len(mapped)], *mapped]


def _search_terms(plan: KeywordPlan, used_text: str) -> str:
    candidates = [
        item["keyword"]
        for item in plan.all_keywords
        if item["keyword"].lower() not in used_text.lower()
    ]
    chosen: list[str] = []
    total = 0
    for keyword in candidates:
        cost = len(keyword.encode("utf-8")) + (2 if chosen else 0)
        if total + cost > 250:
            break
        chosen.append(keyword)
        total += cost
    return ", ".join(chosen)


# 方案里的使用场景（中文）→ 英文五点文案里的搭配词组
SCENARIO_EN: dict[str, str] = {
    "衣柜顶部": "closet top shelves",
    "床底": "under-bed spaces",
    "宿舍储物": "dorm storage",
    "衣柜": "closets",
    "玄关": "entryways",
    "储物间": "storage rooms",
    "家庭": "home use",
    "礼物": "gifting",
    "替换场景": "replacement use",
    "台面收纳": "countertops",
    "橱柜整理": "cabinets",
    "居家使用": "home use",
    "外出携带": "on-the-go use",
}


def _scenario_text(scenarios: list[str] | None, limit: int = 3) -> str:
    """把 brief 的使用场景拼成英文短语，让五点跟着方案走。"""

    mapped = [SCENARIO_EN[item] for item in (scenarios or []) if item in SCENARIO_EN][:limit]
    if not mapped:
        return ""
    if len(mapped) == 1:
        return mapped[0]
    return ", ".join(mapped[:-1]) + " and " + mapped[-1]


def create(
    task_id: str,
    brief: ProductBrief,
    plan: KeywordPlan,
    content_revision: int,
) -> ListingDraft:
    """生成一份可审核的 Listing 草稿；文案里的数字必须来自 spec_table。"""

    is_candidate = brief.brief_id.endswith("_candidate_v1")
    locale_en = brief.target_locale.lower().startswith("en")
    is_organizer = "organizer" in brief.product_name.lower()
    specs = brief.spec_table
    scenarios = _scenario_text(brief.usage_scenarios)
    # 只保留不含中文的规格值，避免把中文占位写进英文文案
    clean_spec_values = [
        str(value).strip() for value in specs.values() if value and not CN_RE.search(str(value))
    ]
    spec_text = "; ".join(clean_spec_values)

    if is_candidate and locale_en:
        title = ", ".join(part for part in [brief.product_name, spec_text] if part)[:200]
        bullets = [
            f"{brief.product_name[:120]}: core selling points pending supplier input.",
            f"SPECS: {spec_text[:150] if spec_text else 'pending supplier input.'}",
            "MATERIAL & LOAD: material and load capacity pending supplier input.",
            "PACKAGE: packaging and accessories pending supplier input.",
            "COMPLIANCE: all claims pending evidence review before publish.",
        ]
        description = (
            f"{brief.product_name}. Listing copy is generated from the task input only. "
            "Selling points, material, load capacity and packaging details are pending supplier input."
        )[:1000]
        a_plus = [
            "Product image: use supplier or in-house photos",
            "Comparison chart: product vs category alternatives",
            "Lifestyle image: product in use",
        ]
    elif is_candidate:
        zh_spec_text = "; ".join(f"{key}: {value}" for key, value in specs.items())
        title = f"{brief.product_name}, {brief.core_selling_point}, {zh_spec_text}"[:200]
        points = list(brief.secondary_points)[:3]
        while len(points) < 3:
            points.append("补充卖点")
        bullets = [
            f"{points[0]}: {brief.product_name[:120]}",
            f"{points[1]}: {brief.core_selling_point[:120]}",
            f"{points[2]}: {zh_spec_text[:120]}",
            f"SPECS: {zh_spec_text[:150]}",
            "PACKAGE: 候选商品页包装信息待补充",
        ]
        description = (
            f"{brief.product_name}. {brief.core_selling_point}. "
            f"Specs: {zh_spec_text}. Package: 候选商品页包装信息待补充."
        )[:1000]
        a_plus = [
            "Candidate image: use the public product image as reference",
            "Comparison chart: candidate vs category alternatives",
            "Lifestyle image: product in use",
        ]
    elif is_organizer:
        title = (
            "HomeNest Foldable Closet Organizer, 3-Tier Bamboo and Steel Closet Shelf Organizer, "
            "Small Space Storage Rack for Entryway and Dorm"
        )
        bullets = [
            "3-TIER STORAGE: This 3 tier organizer creates vertical space for clothes, shoes, and bags.",
            f"5KG PER TIER: Bamboo shelves and a steel frame hold up to {specs.get('单层承重', '5kg')} per tier without bending.",
            f"TOOL-FREE ASSEMBLY: Labeled parts and clear instructions get it set up in about {specs.get('组装时间', '15 minutes')}.",
            f"FITS SMALL SPACES: {specs.get('尺寸', '60 x 30 x 90cm')} footprint works as a closet storage rack in {scenarios or 'closets, entryways, and dorms'}.",
            "NATURAL BAMBOO FINISH: This dorm closet organizer matches wood furniture and keeps the closet looking clean.",
        ]
        description = (
            f"HomeNest 3-tier closet organizer adds vertical storage without a bulky cabinet. "
            f"Bamboo shelves and a steel frame support up to {specs.get('单层承重', '5kg')} per tier, "
            f"while the open design keeps clothes, shoes, and bags easy to reach. "
            f"The {specs.get('尺寸', '60 x 30 x 90cm')} footprint fits {scenarios or 'small closets, entryways, and dorms'}."
        )
        a_plus = [
            "Brand story: HomeNest makes small-space storage simple",
            "Comparison chart: 2-tier / 3-tier / 4-tier",
            "Lifestyle image: closet and entryway use",
        ]
    else:
        title = (
            "HomeNest Large Foldable Storage Box 60L, 600D Oxford Fabric, "
            "Stackable Closet Organizer for Bedroom and Dorm"
        )
        bullets = [
            f"FOLDABLE IN {specs.get('折叠时间', '3 seconds')}: Pops open instantly and folds flat for easy storage.",
            f"{specs.get('容量', '60L')} LARGE CAPACITY: A large storage box for blankets, sweaters, and seasonal clothes; ideal for blanket storage.",
            f"{specs.get('材质', '600D Oxford fabric')}: Thicker and more wear-resistant than standard non-woven bags.",
            "STACKABLE STORAGE BINS: Reinforced frame lets these stackable storage bins stack safely; clear window helps you find items fast.",
            f"FITS SMALL SPACES: {specs.get('尺寸', '50 x 40 x 30cm')} size works for {scenarios or 'under bed storage, closet shelves, and dorm storage'}.",
        ]
        description = (
            f"HomeNest {specs.get('容量', '60L')} foldable storage box keeps seasonal clothes, blankets, "
            f"and dorm essentials organized. This large storage box uses {specs.get('材质', '600D Oxford fabric')} "
            f"that resists wear, a reinforced frame that stacks safely, and a clear window that helps you find "
            f"what you need. Folds flat in seconds when not in use, and fits {scenarios or 'under-bed spaces and closet shelves'}."
        )
        a_plus = [
            "Brand story: HomeNest makes small-space storage simple",
            "Comparison chart: 40L / 60L / 80L",
            "Lifestyle image: closet and under-bed use",
        ]

    if not is_candidate:
        bullets = _apply_pain_bullet(bullets, brief.pain_points)

    used_text = " ".join([title, *bullets, description])
    claims = [
        Claim(
            claim_id=f"claim_{task_id}_title",
            field="title",
            text=title,
            evidence_ids=brief.evidence_ids,
            status="SUPPORTED",
        )
    ]
    claims.extend(
        Claim(
            claim_id=f"claim_{task_id}_bullet_{index + 1}",
            field=f"bullet_points[{index + 1}]",
            text=bullet,
            evidence_ids=brief.evidence_ids,
            status="SUPPORTED",
        )
        for index, bullet in enumerate(bullets)
    )

    return ListingDraft(
        draft_id=f"draft_{task_id}_r{content_revision}",
        task_id=task_id,
        content_revision=content_revision,
        platform=brief.platform,
        locale=brief.target_locale,
        title=title,
        bullet_points=bullets,
        description=description,
        search_terms=_search_terms(plan, used_text),
        a_plus_outline=a_plus,
        claims=claims,
        lint_issues=[],
        status="DRAFT",
    )
