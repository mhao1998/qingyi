"""内容包导出：JSON / Markdown。"""

from __future__ import annotations

from typing import Any

from ..graph import repository as repo


def _render_markdown(package: dict[str, Any]) -> str:
    task = package.get("task") or {}
    brief = package.get("product_brief") or {}
    draft = package.get("listing_draft") or {}
    lines = [
        "# 跨境商品内容包",
        "",
        f"- 任务：{task.get('id')}",
        f"- 平台/站点：{task.get('platform')} / {task.get('site')}",
        f"- 类目：{task.get('category')}",
        f"- Listing 版本：r{draft.get('content_revision')}",
        "",
        "## 1. 产品方案",
        "",
        f"- 产品：{brief.get('product_name')}",
        f"- 目标用户：{brief.get('target_user')}",
        f"- 主卖点：{brief.get('core_selling_point')}",
        f"- 目标价：{brief.get('target_price')}",
        f"- 目标毛利：{brief.get('target_margin')}",
        "",
        "## 2. Listing",
        "",
        f"### 标题\n\n{draft.get('title', '')}",
        "",
        "### 五点",
        "",
    ]
    for index, bullet in enumerate(draft.get("bullet_points", []), start=1):
        lines.append(f"{index}. {bullet}")
    lines.extend(
        [
            "",
            "### 描述",
            "",
            draft.get("description", ""),
            "",
            "### Search Terms",
            "",
            draft.get("search_terms", ""),
            "",
            "## 3. 素材",
            "",
            f"### Listing 图片清单（{len(package.get('listing_images') or [])} 张）",
            "",
            "| # | 角色 | 素材 | 尺寸 | 类型 |",
            "|---|---|---|---|---|",
        ]
    )
    for index, image in enumerate(package.get("listing_images") or [], start=1):
        lines.append(
            f"| {index} | {image.get('role')} | {image.get('asset_id')} | "
            f"{image.get('width')}×{image.get('height')} | {image.get('asset_type')} |"
        )
    lines.extend(
        [
            "",
            "### 素材匹配明细",
            "",
            "| need_id | 状态 | 类型 | 素材 | 精排分 |",
            "|---|---|---|---|---:|",
        ]
    )
    for match in package.get("material_matches", []):
        lines.append(
            f"| {match.get('need_id')} | {match.get('status')} | {match.get('asset_type')} | "
            f"{match.get('material_id') or '-'} | {match.get('rerank_score')} |"
        )
    lines.extend(
        [
            "",
            "## 4. 审核问题",
            "",
            "| 级别 | 类型 | 字段 | 问题 |",
            "|---|---|---|---|",
        ]
    )
    for issue in package.get("review_issues", []):
        lines.append(
            f"| {issue.get('level')} | {issue.get('issue_type')} | "
            f"{issue.get('target_field')} | {issue.get('message')} |"
        )
    lines.extend(
        [
            "",
            "## 5. 证据索引",
            "",
            "| evidence_id | 类型 | 来源 | 原文 |",
            "|---|---|---|---|",
        ]
    )
    for evidence in package.get("evidence", []):
        quote = (evidence.get("quote") or "").replace("|", " ")[:120]
        lines.append(
            f"| {evidence.get('id')} | {evidence.get('evidence_type')} | "
            f"{evidence.get('source_url') or '-'} | {quote} |"
        )
    lines.append("")
    return "\n".join(lines)


def build_package(task_id: str, values: dict[str, Any], fmt: str = "json") -> dict[str, Any]:
    task = repo.get_task(task_id)
    if task is None:
        raise KeyError("task_not_found")

    package = {
        "task": task,
        "product_brief": values.get("product_brief"),
        "listing_draft": values.get("listing_draft"),
        "material_matches": values.get("material_matches", []),
        "listing_images": repo.list_task_images(task_id),
        "review_issues": repo.list_review_issues(task_id),
        "compliance_report": values.get("compliance_report"),
        "evidence": repo.get_evidence_for_task(task_id),
        "events": repo.list_events(task_id, 200),
        "amazon_run": values.get("amazon_run"),
    }
    if fmt == "markdown":
        package["markdown"] = _render_markdown(package)
    return package
