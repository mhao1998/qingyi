"""合规审核侧工具：查看未解决的阻塞项，或把结论交回人工。

审核节点在规则重写后仍有 ERROR 时，由模型决定继续排查还是直接升级人工；
升级会写 REVIEW_ESCALATED 事件，并在 G4 建议里提示。
"""

from __future__ import annotations

from typing import Any

from ...domain.schemas import ReviewIssue
from ...graph import repository as repo

MAX_REPORTED = 6

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "list_open_issues",
        "description": "列出当前仍未解决的审核问题，按 ERROR / WARNING 汇总字段与命中规则。",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "escalate_to_manual",
        "description": "自动改写无法消除阻塞项时，把结论升级为人工复核，并说明原因。",
        "parameters": {
            "type": "object",
            "properties": {"reason": {"type": "string", "description": "为什么需要人工复核"}},
            "required": ["reason"],
        },
    },
]


def build_tools(
    task_id: str,
    issues: list[ReviewIssue],
    report: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """返回（工具集，holder）；holder.escalated 表示模型选择交回人工。"""

    holder: dict[str, Any] = {"escalated": False, "reason": ""}

    def list_open_issues(_arguments: dict[str, Any]) -> dict[str, Any]:
        errors = [issue for issue in issues if issue.level == "ERROR"]
        warnings = [issue for issue in issues if issue.level == "WARNING"]
        return {
            "status": report.get("status"),
            "error_count": len(errors),
            "warning_count": len(warnings),
            "errors": [
                {
                    "type": issue.issue_type,
                    "field": issue.target_field,
                    "message": issue.message[:160],
                    "rule_id": issue.rule_id,
                }
                for issue in errors[:MAX_REPORTED]
            ],
        }

    def escalate_to_manual(arguments: dict[str, Any]) -> dict[str, Any]:
        reason = str(arguments.get("reason") or "").strip()[:200] or "自动改写无法消除阻塞项"
        holder["escalated"] = True
        holder["reason"] = reason
        repo.record_event(
            task_id,
            "compliance_review",
            "REVIEW_ESCALATED",
            "RUNNING",
            output_summary=reason,
        )
        return {"escalated": True, "reason": reason}

    tools: dict[str, dict[str, Any]] = {
        "list_open_issues": {
            "schema": TOOL_SCHEMAS[0],
            "run": list_open_issues,
            "summary": lambda result: (
                f"{result['error_count']} ERROR / {result['warning_count']} WARNING"
            ),
        },
        "escalate_to_manual": {
            "schema": TOOL_SCHEMAS[1],
            "run": escalate_to_manual,
            "summary": lambda result: "交人工复核：" + result["reason"],
        },
    }
    return tools, holder
