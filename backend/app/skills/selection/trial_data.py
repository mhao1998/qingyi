"""试用市场样本：给没有竞品/评论数据源的候选任务与手工任务兜底。

数据是人工编写的小样本（3 个竞品、14 条评论），只用于让 ProductBrief 不再全是「待补充」；
证据来源标记为 fixture 试用样本，G2 仍需人工确认。
"""

from __future__ import annotations

TRIAL_NOTE = "试用样本：3 个竞品 / 14 条评论（演示数据，非真实抓取，G2 需人工确认）"

COMPETITORS: list[dict] = [
    {
        "id": "trial_c1",
        "asin": "TRIAL001",
        "brand": "StorageMate",
        "title": "Foldable Storage Bin 55L",
        "price": 22.99,
        "rating": 4.1,
        "review_count": 320,
        "bsr": 1500,
        "bullets_json": '["Folds flat in seconds", "Clear window", "Reinforced handles", "Stackable design"]',
        "snapshot_date": "2026-11-30",
    },
    {
        "id": "trial_c2",
        "asin": "TRIAL002",
        "brand": "HomeEase",
        "title": "Collapsible Storage Box 60L",
        "price": 27.5,
        "rating": 4.3,
        "review_count": 180,
        "bsr": 2400,
        "bullets_json": '["Folds flat in seconds", "Stackable design", "600D fabric", "Transparent lid"]',
        "snapshot_date": "2026-11-30",
    },
    {
        "id": "trial_c3",
        "asin": "TRIAL003",
        "brand": "CozyNest",
        "title": "Large Storage Organizer 70L",
        "price": 31.0,
        "rating": 4.5,
        "review_count": 95,
        "bsr": 3100,
        "bullets_json": '["Metal frame", "Machine washable", "Stackable design"]',
        "snapshot_date": "2026-11-30",
    },
]

REVIEWS: list[dict] = [
    {
        "competitor_id": "trial_c1",
        "rating": 2,
        "title": "Flimsy when full",
        "body": "The frame bends and the whole bin wobbles when loaded with clothes.",
    },
    {
        "competitor_id": "trial_c1",
        "rating": 2,
        "title": "Zipper broke",
        "body": "The zipper ripped after two weeks and the handle came off.",
    },
    {
        "competitor_id": "trial_c1",
        "rating": 5,
        "title": "Holds a lot",
        "body": "Holds a lot of sweaters and blankets, looks nice in the closet.",
    },
    {
        "competitor_id": "trial_c1",
        "rating": 4,
        "title": "Good value",
        "body": "Great value for the price, easy to set up.",
    },
    {
        "competitor_id": "trial_c2",
        "rating": 2,
        "title": "Too small",
        "body": "Smaller than expected, too small for winter blankets.",
    },
    {
        "competitor_id": "trial_c2",
        "rating": 1,
        "title": "Chemical smell",
        "body": "Strong chemical smell that does not go away after a week.",
    },
    {
        "competitor_id": "trial_c2",
        "rating": 3,
        "title": "Size runs small",
        "body": "The size is off, smaller than expected from the photos.",
    },
    {
        "competitor_id": "trial_c2",
        "rating": 5,
        "title": "Very sturdy",
        "body": "Sturdy sides, no bending even with heavy books.",
    },
    {
        "competitor_id": "trial_c2",
        "rating": 4,
        "title": "Easy to use",
        "body": "Pops open instantly and folds flat when not in use.",
    },
    {
        "competitor_id": "trial_c3",
        "rating": 1,
        "title": "Missing parts",
        "body": "Missing screws and the holes did not line up, hard to assemble.",
    },
    {
        "competitor_id": "trial_c3",
        "rating": 2,
        "title": "Wobbly shelf",
        "body": "Feels unstable and wobbly once you stack two of them.",
    },
    {
        "competitor_id": "trial_c3",
        "rating": 5,
        "title": "Looks premium",
        "body": "Natural finish looks premium and matches our furniture.",
    },
    {
        "competitor_id": "trial_c3",
        "rating": 5,
        "title": "Sturdy and roomy",
        "body": "Holds heavy items without bending and the capacity is great.",
    },
    {
        "competitor_id": "trial_c3",
        "rating": 4,
        "title": "Worth it",
        "body": "Worth the price, tool-free setup in about ten minutes.",
    },
]

AUDIENCES: list[tuple[tuple[str, ...], str, list[str]]] = [
    (
        ("收纳", "storage", "box", "organizer", "closet"),
        "小户型租房人群、学生宿舍、换季收纳人群",
        ["衣柜顶部", "床底", "宿舍储物"],
    ),
    (
        ("厨房", "kitchen", "cookware"),
        "家庭厨房与租房人群",
        ["台面收纳", "橱柜整理"],
    ),
    (
        ("宠物", "pet", "cat", "dog"),
        "养宠家庭与宠物出行人群",
        ["居家使用", "外出携带"],
    ),
]

DEFAULT_AUDIENCE = ("跨境目标市场用户（试用样本推断，需人工确认）", ["家庭日常使用"])


def audience(title: str, category: str) -> tuple[str, list[str]]:
    """按标题/类目关键词给一个试用人人群与场景，命中不了就用通用兜底。"""

    text = f"{title} {category}".lower()
    for keys, target_user, scenarios in AUDIENCES:
        if any(key in text for key in keys):
            return target_user, scenarios
    return DEFAULT_AUDIENCE
