"""Listing 创作侧工具：自查 lint、关键词覆盖、按问题局部改写。

工具本身是确定性函数，模型只决定「调哪个、什么时候停」；
每次调用由 tool_runner 写 TOOL_CALL / TOOL_DECISION，Agent 轨迹页能看到。
"""

from __future__ import annotations

from typing import Any

from ...domain.schemas import ListingDraft, ProductBrief
from ...services.evidence_service import validate_claims
from ..compliance import rewriter, reviewer
from . import listing_lint, spec_consistency
from .keyword_research import KeywordPlan

MAX_REPORTED = 8

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "lint_listing",
        "description": "对当前 Listing 草稿跑硬规则校验（长度、禁词、关键词覆盖、规格一致、证据），返回 ERROR/WARNING。",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "keyword_coverage",
        "description": "检查关键词计划里的主关键词与副词在标题、五点、描述、Search Terms 的覆盖情况。",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "apply_rewrite",
        "description": "按当前问题做一轮字段白名单局部改写（不整篇重写），返回改了哪些字段与剩余 ERROR 数。",
        "parameters": {"type": "object", "properties": {}},
    },
]


def _row(issue: Any) -> dict[str, Any]:
    return {
        "code": str(getattr(issue, "code", "") or getattr(issue, "issue_type", "")),
        "level": str(getattr(issue, "level", "")),
        "field": str(getattr(issue, "field", "") or getattr(issue, "target_field", "")),
        "message": str(getattr(issue, "message", ""))[:160],
    }


def build_tools(
    task_id: str,
    brief: ProductBrief,
    draft: ListingDraft,
    rules: list[dict[str, Any]],
    plan: KeywordPlan,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """返回（工具集，holder）；holder 里是改写后的草稿与自查统计。"""

    holder: dict[str, Any] = {
        "draft": draft,
        "changed_fields": [],
        "errors_before": None,
        "errors_after": None,
    }

    def _issues(current: ListingDraft) -> list[Any]:
        found: list[Any] = []
        found.extend(listing_lint.check(current, rules, plan, brief.target_locale))
        found.extend(spec_consistency.check(current, brief.spec_table))
        found.extend(validate_claims(task_id, current.claims))
        return found

    def lint_listing(_arguments: dict[str, Any]) -> dict[str, Any]:
        rows = [_row(issue) for issue in _issues(holder["draft"])]
        errors = [row for row in rows if row["level"] == "ERROR"]
        holder["errors_after"] = len(errors)
        if holder["errors_before"] is None:
            holder["errors_before"] = len(errors)
        return {
            "error_count": len(errors),
            "warning_count": len([row for row in rows if row["level"] == "WARNING"]),
            "errors": errors[:MAX_REPORTED],
        }

    def keyword_coverage(_arguments: dict[str, Any]) -> dict[str, Any]:
        current = holder["draft"]
        text = " ".join(
            [current.title, *current.bullet_points, current.description, current.search_terms]
        ).lower()
        primary = [str(item.get("keyword") or "") for item in plan.primary]
        secondary = [str(item.get("keyword") or "") for item in plan.secondary]
        return {
            "primary_missing": [word for word in primary if word and word.lower() not in text],
            "secondary_missing": [word for word in secondary if word and word.lower() not in text][:5],
            "primary_total": len(primary),
            "secondary_total": len(secondary),
        }

    def apply_rewrite(_arguments: dict[str, Any]) -> dict[str, Any]:
        issues, _report = reviewer.review(task_id, holder["draft"], brief, rules, plan)
        rewritten = rewriter.rewrite_once(holder["draft"], issues)
        if rewritten is None:
            return {"changed": False, "changed_fields": [], "remaining_errors": holder["errors_after"]}
        new_draft, changes = rewritten
        holder["draft"] = new_draft
        holder["changed_fields"] = sorted(set(holder["changed_fields"]) | set(changes))
        remaining = [row for row in (_row(issue) for issue in _issues(new_draft)) if row["level"] == "ERROR"]
        holder["errors_after"] = len(remaining)
        return {
            "changed": True,
            "changed_fields": changes,
            "remaining_errors": len(remaining),
            "remaining": remaining[:MAX_REPORTED],
        }

    tools: dict[str, dict[str, Any]] = {
        "lint_listing": {
            "schema": TOOL_SCHEMAS[0],
            "run": lint_listing,
            "summary": lambda result: (
                f"{result['error_count']} ERROR / {result['warning_count']} WARNING"
            ),
        },
        "keyword_coverage": {
            "schema": TOOL_SCHEMAS[1],
            "run": keyword_coverage,
            "summary": lambda result: (
                f"缺主词 {len(result['primary_missing'])} 个 / 缺副词 {len(result['secondary_missing'])} 个"
            ),
        },
        "apply_rewrite": {
            "schema": TOOL_SCHEMAS[2],
            "run": apply_rewrite,
            "summary": lambda result: (
                "改动 " + ", ".join(result["changed_fields"])
                if result["changed"]
                else "没有可自动改写的字段"
            ),
        },
    }
    return tools, holder
