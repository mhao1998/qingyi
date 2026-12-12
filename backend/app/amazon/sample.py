"""Amazon 单品上架包的演示输入；真实使用时换成 SP-API / 领星 / 积加导出。

当前 demo 区域：美国站；类目：Pet Supplies > Dogs。
"""

from __future__ import annotations

from .pipeline import AmazonInput

SAMPLE = AmazonInput(
    product_name="Self-Cleaning Slicker Brush for Dogs",
    category="Pet Supplies > Dogs",
    brand="PawCare",
    target_price=24.99,
    target_user="dog owners with double-coated and long-haired breeds",
    usage_scenarios=["daily grooming", "shedding season", "home cleanup"],
    selling_points=[
        "SELF-CLEANING: push the button and the bristles retract for easy hair removal",
        "REMOVES LOOSE FUR: fine bent bristles catch shedding hair before it reaches furniture",
        "GENTLE ON SKIN: rounded tips glide over the coat without scratching",
        "NON-SLIP HANDLE: ergonomic rubber grip keeps the brush steady during grooming",
        "WORKS ON ALL COAT TYPES: short, medium, and long hair for dogs and cats",
    ],
    specs={
        "Bristle type": "Fine bent wire",
        "Handle": "Non-slip rubber",
        "Weight": "180g",
        "Size": "19 x 7 cm",
        "Coat types": "Short, medium, long",
    },
    keywords=[
        "dog brush",
        "slicker brush for dogs",
        "pet grooming brush",
        "deshedding brush",
        "dog hair remover",
        "cat brush",
        "self cleaning slicker brush",
        "puppy brush",
        "grooming tool for dogs",
        "pet supplies",
    ],
    competitor_titles=[
        "Self Cleaning Slicker Brush for Dogs and Cats",
        "Pet Grooming Brush for Shedding Long Hair",
        "Deshedding Dog Brush with Retractable Bristles",
    ],
    reviews=[
        {"rating": 5, "title": "Great for shedding", "body": "Works great on my golden retriever, removes a lot of hair."},
        {"rating": 4, "title": "Easy to clean", "body": "The self-cleaning button works well and my dog tolerates it."},
        {"rating": 2, "title": "Flimsy handle", "body": "The handle cracked after two weeks of daily use."},
        {"rating": 1, "title": "Arrived damaged", "body": "One row of bristles was bent and the box was crushed."},
        {"rating": 3, "title": "Too soft for thick coats", "body": "It glides over the top coat but does not reach the undercoat."},
        {"rating": 2, "title": "Cat hates it", "body": "My cat is scared of the metal bristles, had to return it."},
        {"rating": 5, "title": "Perfect for long hair", "body": "Best brush I have used on my collie, no pulling or scratching."},
        {"rating": 4, "title": "Good value", "body": "Solid grooming tool for the price, easy to hold."},
    ],
    ads={
        "impressions": 120000,
        "clicks": 960,
        "orders": 48,
        "spend": 240,
        "sales": 1439.52,
    },
)
