"""Agent 路由判定：服务端确定性执行，并写入可追溯的 route 审计流水。

前端只负责提交「意图 + 平台 + 已有输入」，缺失输入、可用 Skill、置信度和
回退原因都由这里计算，避免页面展示和真实规则脱节。
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..skills.registry import list_skills

AUDIT_PATH = Path(__file__).resolve().parents[3] / "data" / "agent_routes.jsonl"

AGENT_LABELS = {
    "selection_insight": "选品洞察",
    "listing_creation": "Listing 创作",
    "material_matching": "素材匹配",
    "compliance_launch": "合规与上市",
    "ops_diagnosis": "运营诊断",
}

INTENTS: dict[str, dict[str, Any]] = {
    "selection": {
        "label": "选品分析",
        "agent": "selection_insight",
        "required": ["product"],
        "optional": [],
        "skills": [
            "market_research",
            "competitor_analysis",
            "review_insight",
            "product_strategy",
        ],
        "hard": [],
        "fallback": {
            "product": "商品数据缺失：使用快照候选并标记为 MARKET_DATA，G1 前人工确认",
        },
    },
    "content": {
        "label": "Listing 创作",
        "agent": "listing_creation",
        "required": ["product", "keywords"],
        "optional": ["rules"],
        "skills": [
            "keyword_research",
            "listing_creative",
            "listing_lint",
            "spec_consistency",
            "image_plan",
        ],
        "hard": ["product"],
        "fallback": {
            "keywords": "关键词缺失：回退类目词库，标记为推断",
            "rules": "规则缺失：默认规则包 v1，上架前复核",
        },
    },
    "material": {
        "label": "素材匹配",
        "agent": "material_matching",
        "required": ["draft"],
        "optional": ["materials"],
        "skills": ["material_need_analysis", "hybrid_recall", "rerank", "image_fallback"],
        "hard": ["draft"],
        "fallback": {
            "materials": "素材库为空：全部 need 走兜底 / 人工任务",
            "draft": "Listing 草稿缺失：G2 未通过，硬阻断",
        },
    },
    "compliance": {
        "label": "合规审核",
        "agent": "compliance_launch",
        "required": ["draft"],
        "optional": ["rules"],
        "skills": [
            "platform_compliance",
            "ip_screening",
            "claim_grounding",
            "semantic_review",
            "local_rewrite",
        ],
        "hard": ["draft"],
        "fallback": {
            "rules": "规则缺失：默认规则包并标记待复核",
            "draft": "Listing 草稿缺失：硬阻断",
        },
    },
}


def list_intents() -> list[dict[str, Any]]:
    return [
        {
            "key": key,
            "label": config["label"],
            "agent": config["agent"],
            "agent_label": AGENT_LABELS.get(config["agent"], config["agent"]),
        }
        for key, config in INTENTS.items()
    ]


def route(intent: str, platform: str, inputs: list[str]) -> dict[str, Any]:
    if intent not in INTENTS:
        raise KeyError(f"未知意图：{intent}")
    config = INTENTS[intent]
    provided = {str(item) for item in (inputs or [])}
    skill_status = {skill["name"]: skill["status"] for skill in list_skills()}

    available_skills = [
        name for name in config["skills"] if skill_status.get(name) == "ready"
    ]
    unavailable_skills = [
        {"name": name, "status": skill_status.get(name, "missing")}
        for name in config["skills"]
        if skill_status.get(name) != "ready"
    ]

    declared = list(dict.fromkeys(config["required"] + config["optional"]))
    missing_hard = [key for key in config["hard"] if key not in provided]
    missing_soft = [
        key for key in declared if key not in provided and key not in config["hard"]
    ]
    blocked = bool(missing_hard)
    confidence = max(
        0.2,
        0.94 - len(missing_soft) * 0.09 - (0.45 if missing_hard else 0),
    )
    fallback_notes = [
        config["fallback"][key]
        for key in missing_hard + missing_soft
        if config["fallback"].get(key)
    ]

    record = {
        "route_id": f"route_{uuid.uuid4().hex[:12]}",
        "intent": intent,
        "intent_label": config["label"],
        "platform": platform,
        "agent": config["agent"],
        "agent_label": AGENT_LABELS.get(config["agent"], config["agent"]),
        "inputs": sorted(provided),
        "required": declared,
        "missing_hard": missing_hard,
        "missing_soft": missing_soft,
        "available_skills": available_skills,
        "unavailable_skills": unavailable_skills,
        "blocked": blocked,
        "confidence": round(confidence, 2),
        "threshold": 0.75,
        "fallback_notes": fallback_notes,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with AUDIT_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record
