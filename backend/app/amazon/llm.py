"""OpenAI 兼容的 Listing 生成：A/B 两版 + Token 统计。

模型地址、Key、模型名优先读 MCP 管理台的「上游 API → model」（改完 30 秒内生效，免重启），
读不到时回退 `backend/.env`；只有 `YF_MODEL_MODE=live` 且拿到 Key 与地址时才真正请求。
失败抛 LLMError，由 API 返回 502。
"""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from ..config import settings
from ..services import upstream

FORBIDDEN_IN_PROMPT = "best, #1, 100%, guaranteed, cure, FDA, waterproof（除非规格里有）"

# 每个 Agent / 建议层可以单独配模型：model_<profile>，留空即跟随默认 model
PROFILES = ("default", "listing", "material", "compliance", "advice")


class LLMError(RuntimeError):
    pass


def _provider_key(profile: str) -> str:
    return "model" if profile in ("", "default") else f"model_{profile}"


def _config(profile: str = "default") -> dict[str, str]:
    """当前生效的模型配置：专属配置 → 默认 model → .env，逐级回退。"""

    from ..services.agent_profiles import ROLES, policy, zhongkey_key
    if profile in ROLES and policy(profile)["provider"]=="zhongkey":
        return dict(profile=profile,base_url="https://www.zhongkey.com/v1",api_key=zhongkey_key(),
                    model="gpt-6.3-astra",source="zhongkey",inherited="0")
    key = _provider_key(profile)
    resolved = upstream.current(key, project=settings.project)
    inherited = False
    if key != "model" and not resolved.base_url:
        resolved = upstream.current("model", project=settings.project)
        inherited = True
    return {
        "profile": profile or "default",
        "base_url": (resolved.base_url or settings.model_base_url).strip(),
        "api_key": (resolved.api_key if resolved.base_url else settings.model_api_key).strip(),
        "model": (resolved.model or settings.model_name).strip(),
        "source": resolved.source if resolved.base_url else "env",
        "inherited": "1" if inherited else "0",
    }


def available(profile: str = "default") -> bool:
    if settings.model_mode != "live":
        return False
    from ..services.agent_profiles import policy, ROLES
    if profile in ROLES and not policy(profile)["enabled"]: return False
    config = _config(profile)
    return bool(config["api_key"]) and bool(config["base_url"])


def describe(profile: str = "default") -> dict[str, Any]:
    """给状态接口用：当前用哪个模型、配置来自平台还是 .env、是否跟随默认。"""

    if settings.model_mode != "live":
        return {
            "profile": profile or "default",
            "available": False,
            "mode": settings.model_mode,
            "model": "",
            "base_url": "",
            "source": "env",
            "inherited": False,
        }
    config = _config(profile)
    return {
        "profile": config["profile"],
        "available": bool(config["api_key"]) and bool(config["base_url"]),
        "mode": settings.model_mode,
        "model": config["model"],
        "base_url": config["base_url"],
        "source": config["source"],
        "inherited": config["inherited"] == "1",
    }


def describe_all() -> list[dict[str, Any]]:
    """每个 Agent / 建议层的模型配置汇总，供状态接口和管理台排查。"""

    return [describe(profile) for profile in PROFILES]


def model_name(profile: str = "default") -> str:
    """当前实际会用于该 profile 的模型名；mock 模式下为空。"""

    return str(describe(profile)["model"])


def _strip_json(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        raise LLMError("模型没有返回 JSON")
    return cleaned[start : end + 1]


def _truncate_utf8(text: str, limit: int) -> str:
    encoded = text.encode("utf-8")
    if len(encoded) <= limit:
        return text
    return encoded[:limit].decode("utf-8", "ignore")


def normalize_listing(payload: dict[str, Any]) -> dict[str, Any]:
    title = str(payload.get("title") or "").strip()
    bullets = payload.get("bullets") or []
    description = str(payload.get("description") or "").strip()
    search_terms = str(payload.get("search_terms") or "").strip()
    a_plus = payload.get("a_plus_outline") or []

    if not title:
        raise LLMError("模型返回缺少 title")
    if not isinstance(bullets, list) or len(bullets) < 5:
        raise LLMError("模型返回的五点不足 5 条")
    bullets = [str(item).strip() for item in bullets[:5] if str(item).strip()]
    if len(bullets) < 5:
        raise LLMError("模型返回的五点为空")
    if not description:
        raise LLMError("模型返回缺少 description")

    title = title[:200]
    search_terms = _truncate_utf8(search_terms, 250)
    return {
        "title": title,
        "bullets": bullets,
        "description": description,
        "search_terms": search_terms,
        "a_plus_outline": [str(item).strip() for item in a_plus[:5] if str(item).strip()],
        "title_length": len(title),
        "search_terms_bytes": len(search_terms.encode("utf-8")),
    }


def _prompt(data: Any, variant: str) -> str:
    reviews = "\n".join(
        f"{review.get('rating')}星：{str(review.get('body') or '')[:120]}"
        for review in (data.reviews or [])[:6]
    )
    style = (
        "关键词覆盖优先：把给出的关键词自然融进标题、五点和 Search Terms，不要堆砌。"
        if variant == "A"
        else "转化优先：先打差评里的痛点，利益前置，关键词够用即可，不要为了覆盖牺牲可读性。"
    )
    return f"""为下面的 Amazon 商品写一份 Listing 草稿。

商品：{data.product_name}
品牌：{data.brand or "无"}
类目：{data.category}
目标用户：{data.target_user or "未指定"}
使用场景：{", ".join(data.usage_scenarios) or "未指定"}
卖点：{"; ".join(data.selling_points)}
规格：{json.dumps(data.specs, ensure_ascii=False)}
关键词：{", ".join(data.keywords)}
差评样本：
{reviews or "无"}

风格：{style}

硬性要求：
1. title 不超过 200 字符，包含品牌（如有）、产品类型、核心关键词和 1-2 个关键规格。
2. bullets 必须正好 5 条，每条以大写卖点标签开头，例如 "60L CAPACITY: ..."。
3. description 2-4 句，不重复五点原句。
4. search_terms 不超过 250 字节，不重复标题/五点已有的词。
5. a_plus_outline 3 条，写模块主题即可。
6. 禁止出现：{FORBIDDEN_IN_PROMPT}。
7. 文案里的数字必须来自规格，不要编造。

只返回 JSON，不要 Markdown：
{{"title":"...","bullets":["...","...","...","...","..."],"description":"...","search_terms":"...","a_plus_outline":["...","...","..."]}}"""


def chat(
    messages: list[dict[str, str]],
    temperature: float = 0.4,
    max_tokens: int = 1400,
    profile: str = "default",
) -> tuple[str, dict[str, int]]:
    if not available(profile):
        raise LLMError("未启用 live 模型：检查 YF_MODEL_MODE，以及 MCP 管理台或 .env 里的模型地址/Key")
    config = _config(profile)
    from ..services.agent_profiles import policy, ROLES
    if profile in ROLES:
        rule = policy(profile)
        if not rule["enabled"]: raise LLMError("该节点已关闭模型")
        if rule["instruction"]:
            messages = [{"role":"system","content":"业务偏好（遵守原任务格式和审批约束）："+rule["instruction"]}, *messages]
    url = config["base_url"].rstrip("/") + "/chat/completions"

    def _request(tokens: int) -> tuple[str, dict[str, int], str | None]:
        try:
            response = httpx.post(
                url,
                headers={
                    "Authorization": f"Bearer {config['api_key']}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": config["model"],
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": tokens,
                },
                timeout=90,
            )
        except httpx.HTTPError as exc:
            raise LLMError(f"模型请求失败：{type(exc).__name__}") from exc

        if response.status_code >= 400:
            raise LLMError(f"模型返回 HTTP {response.status_code}")

        payload = response.json()
        try:
            choice = payload["choices"][0]
            content = choice["message"].get("content") or ""
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise LLMError("模型响应结构异常") from exc
        usage = payload.get("usage") or {}
        return content, {
            "prompt_tokens": int(usage.get("prompt_tokens") or 0),
            "completion_tokens": int(usage.get("completion_tokens") or 0),
            "total_tokens": int(usage.get("total_tokens") or 0),
        }, choice.get("finish_reason")

    content, usage, finish = _request(max_tokens)
    # 推理类模型会先花 token 思考：内容被长度截断时放大预算重试一次
    if not content.strip() and finish == "length" and max_tokens < 4000:
        content, usage, _finish = _request(min(4000, max_tokens * 2))
    return content, usage


def generate_listing(data: Any, variant: str) -> dict[str, Any]:
    content, usage = chat(
        [
            {
                "role": "system",
                "content": "你是资深 Amazon 跨境 Listing 运营，只输出严格 JSON，不解释。",
            },
            {"role": "user", "content": _prompt(data, variant)},
        ],
        profile="listing",
        temperature=0.3 if variant == "A" else 0.7,
        max_tokens=1400,
    )
    listing = normalize_listing(json.loads(_strip_json(content)))
    return {"listing": listing, "usage": usage}
