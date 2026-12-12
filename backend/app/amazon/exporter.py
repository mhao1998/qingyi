"""上架包导出：把一次生成结果打成可下载的 ZIP 文件。

包内结构：
- README.md          清单、合规结论、文件说明
- listing.md         标题 / 五点 / 描述 / Search Terms / A+ 大纲
- package.json       完整结构化数据
- compliance.csv     合规检查问题
- keywords.csv       关键词覆盖
- reviews.csv        评论痛点（如有）
- ads_metrics.csv    广告指标（如有）
- ads_actions.csv    广告动作建议（如有）
- eval.md            评测指标
- images/            已选图片素材（如有）
- images.json        图片素材元数据
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from pathlib import Path
from typing import Any

from .image_store import object_path
from .platform_export import build_amazon_flat_file, build_image_checklist, build_shopee_workbook

EXPORT_DIR = Path(__file__).resolve().parents[3] / "data" / "exports" / "amazon"


def _csv_bytes(header: list[str], rows: list[list[Any]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8-sig")


def _listing_markdown(package: dict[str, Any]) -> str:
    listing = package.get("listing") or {}
    lines = [
        f"# {listing.get('title') or package.get('input', {}).get('product_name') or 'Listing'}",
        "",
        f"> 标题长度：{listing.get('title_length', 0)} 字符 · Search Terms：{listing.get('search_terms_bytes', 0)} 字节",
        "",
        "## 五点",
        "",
        *[f"{index + 1}. {bullet}" for index, bullet in enumerate(listing.get("bullets") or [])],
        "",
        "## 描述",
        "",
        str(listing.get("description") or "—"),
        "",
        "## Search Terms",
        "",
        str(listing.get("search_terms") or "—"),
        "",
        "## A+ 大纲",
        "",
        *[f"- {item}" for item in listing.get("a_plus_outline") or []],
        "",
    ]
    return "\n".join(lines)


def _eval_markdown(package: dict[str, Any]) -> str:
    metrics = package.get("eval") or {}
    lines = ["# 评测指标", ""]
    for key, value in metrics.items():
        lines.append(f"- `{key}`：{value}")
    lines.append("")
    return "\n".join(lines)


def build_package_zip(package: dict[str, Any]) -> bytes:
    listing = package.get("listing") or {}
    compliance = package.get("compliance") or {}
    coverage = package.get("keyword_coverage") or {}
    reviews = package.get("reviews") or {}
    ads = package.get("ads") or {}
    run = package.get("run") or {}
    run_id = run.get("id") or "amazon_package"
    product = str((package.get("input") or {}).get("product_name") or "amazon_listing")
    coverage_value = float(coverage.get("coverage") or 0)

    readme = [
        f"# 上架包：{product}",
        "",
        f"- 运行 ID：{run_id}",
        f"- 生成时间：{run.get('created_at') or '—'}",
        f"- 合规结论：{compliance.get('status') or '—'}"
        f"（ERROR {compliance.get('error_count', 0)} / WARNING {compliance.get('warning_count', 0)}）",
        f"- 关键词覆盖：{coverage.get('covered', 0)}/{coverage.get('total', 0)}（{coverage_value:.0%}）",
        "",
        "## 文件清单",
        "",
        "- `listing.md`：标题、五点、描述、Search Terms、A+ 大纲",
        "- `package.json`：完整结构化数据",
        "- `amazon_flat_file.txt` / `amazon_flat_file.csv`：Amazon 平铺模板",
        "- `amazon_flat_file_check.md`：平铺模板字段校验",
        "- `shopee_mass_upload.xlsx`：Shopee 批量上传模板（泰/英双语列头）",
        "- `image_checklist.md`：图片标准化检查",
        "- `compliance.csv`：合规检查问题",
        "- `keywords.csv`：关键词覆盖",
        "- `reviews.csv`：评论痛点（如有）",
        "- `ads_metrics.csv` / `ads_actions.csv`：广告指标与动作建议（如有）",
        "- `eval.md`：评测指标",
        "- `images/`：已选图片素材（如有）",
        "- `images.json`：图片素材元数据",
        "",
        "> 本包为草稿，发布前需人工审核。",
        "",
    ]

    input_keywords = list((package.get("input") or {}).get("keywords") or [])
    missing = {str(item).lower() for item in coverage.get("missing") or []}
    keyword_rows = [
        [keyword, "yes" if str(keyword).lower() not in missing else "no"]
        for keyword in input_keywords
    ]

    compliance_rows = [
        [issue.get("level", ""), issue.get("message", "")]
        for issue in compliance.get("issues") or []
    ]

    review_rows = [
        [point.get("label", ""), point.get("count", 0), point.get("share", 0)]
        for point in reviews.get("pain_points") or []
    ]

    ad_metrics = ads.get("metrics") or {
        key: ads.get(key)
        for key in ("status", "ctr", "cvr", "acos", "roas", "cpa")
        if ads.get(key) is not None
    }
    ad_metric_rows = [[key, value] for key, value in ad_metrics.items()]
    ad_action_rows = []
    for action in ads.get("actions") or []:
        if isinstance(action, dict):
            ad_action_rows.append(
                [action.get("priority", ""), action.get("action", ""), action.get("reason", "")]
            )
        else:
            ad_action_rows.append(["", str(action), ""])

    image_items = list((package.get("image_assets") or {}).get("items") or [])
    image_manifest: list[dict[str, Any]] = []
    image_files: list[tuple[str, bytes]] = []
    for image in image_items:
        record = {
            key: image.get(key)
            for key in ("id", "filename", "source", "source_url", "license_status", "created_at")
        }
        try:
            path = object_path(image)
        except (KeyError, TypeError):
            path = None
        if path and path.exists():
            record["packaged_file"] = f"images/{path.name}"
            image_files.append((f"images/{path.name}", path.read_bytes()))
        else:
            record["packaged_file"] = None
        image_manifest.append(record)

    platform_flat = build_amazon_flat_file(package)
    platform_shopee = build_shopee_workbook(package)
    image_checklist = build_image_checklist(package)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("README.md", "\n".join(readme))
        archive.writestr("listing.md", _listing_markdown(package))
        archive.writestr("package.json", json.dumps(package, ensure_ascii=False, indent=2))
        archive.writestr("amazon_flat_file.txt", platform_flat["txt"])
        archive.writestr("amazon_flat_file.csv", platform_flat["csv"])
        archive.writestr("amazon_flat_file_check.md", platform_flat["checklist"])
        archive.writestr("shopee_mass_upload.xlsx", platform_shopee)
        archive.writestr("image_checklist.md", image_checklist["markdown"])
        archive.writestr("compliance.csv", _csv_bytes(["level", "message"], compliance_rows))
        archive.writestr("keywords.csv", _csv_bytes(["keyword", "covered"], keyword_rows))
        if review_rows:
            archive.writestr("reviews.csv", _csv_bytes(["pain", "count", "share"], review_rows))
        if ad_metric_rows:
            archive.writestr("ads_metrics.csv", _csv_bytes(["metric", "value"], ad_metric_rows))
        if ad_action_rows:
            archive.writestr("ads_actions.csv", _csv_bytes(["priority", "action", "reason"], ad_action_rows))
        archive.writestr("eval.md", _eval_markdown(package))
        archive.writestr("images.json", json.dumps(image_manifest, ensure_ascii=False, indent=2))
        for name, content in image_files:
            archive.writestr(name, content)
    return buffer.getvalue()


def write_package_zip(package: dict[str, Any], run_id: str) -> Path:
    """把 ZIP 落到磁盘，返回文件路径；失败时抛 OSError 由调用方决定是否忽略。"""

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    path = EXPORT_DIR / f"{run_id}.zip"
    path.write_bytes(build_package_zip(package))
    return path
