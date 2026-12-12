"""平台标准导出：Amazon flat file、Shopee 批量上传模板、图片标准化清单。

说明：列头按平台公开模板的常见字段组织，用于演示「可交接、可导入」的导出层；
真实上传前仍需用对应类目的官方模板和类目必填属性做最终校验。
"""

from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .image_check import check_image
from .image_store import object_path

RULES_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "platform_rules.json"

AMAZON_COLUMNS = [
    "SKU",
    "Product Type",
    "Item Name",
    "Brand Name",
    "Manufacturer",
    "Product Description",
    "Bullet Point 1",
    "Bullet Point 2",
    "Bullet Point 3",
    "Bullet Point 4",
    "Bullet Point 5",
    "Search Terms",
    "Standard Price",
    "Currency",
    "Quantity",
    "Item Length",
    "Item Width",
    "Item Height",
    "Item Weight",
    "Country of Origin",
    "External Product ID",
    "External Product ID Type",
    "Certification",
    "Main Image URL",
    "Other Image URL 1",
    "Other Image URL 2",
    "Other Image URL 3",
    "Other Image URL 4",
    "Other Image URL 5",
    "Other Image URL 6",
    "Browse Node",
    "Variation Theme",
    "Parentage",
    "Parent SKU",
]

SHOPEE_COLUMNS = [
    ("Product Name (ชื่อสินค้า)", "name"),
    ("Description (รายละเอียดสินค้า)", "description"),
    ("Category (หมวดหมู่)", "category"),
    ("Price (ราคา)", "price"),
    ("Stock (สต็อก)", "stock"),
    ("SKU", "sku"),
    ("Brand (แบรนด์)", "brand"),
    ("Condition (สภาพสินค้า)", "condition"),
    ("Weight (น้ำหนัก)", "weight"),
    ("Package Length (ความยาว)", "length"),
    ("Package Width (ความกว้าง)", "width"),
    ("Package Height (ความสูง)", "height"),
    ("Main Image URL (รูปหลัก)", "image1"),
    ("Image 2", "image2"),
    ("Image 3", "image3"),
    ("Image 4", "image4"),
    ("Image 5", "image5"),
    ("Image 6", "image6"),
    ("Image 7", "image7"),
    ("Image 8", "image8"),
    ("DTS (เวลาจัดส่ง)", "dts"),
    ("Parent SKU", "parent_sku"),
]


def load_rules() -> dict[str, Any]:
    return json.loads(RULES_PATH.read_text(encoding="utf-8"))


def _cell(value: Any) -> str:
    return re.sub(r"[\t\r\n]+", " ", str(value if value is not None else "")).strip()


def _trim(text: Any, limit: int) -> str:
    value = _cell(text)
    return value[:limit].rstrip()


def _category_title_limit(category: str, rules: dict[str, Any]) -> int:
    text = (category or "").lower()
    for row in rules["title_limits"]:
        if str(row["match"]).lower() in text:
            return int(row["limit"])
    return int(rules["default_title_limit"])


def _product_type(category: str) -> str:
    text = (category or "").lower()
    if "pet" in text:
        return "PET_SUPPLIES"
    if "home" in text or "kitchen" in text:
        return "HOME"
    if "electronic" in text:
        return "ELECTRONICS"
    if "beauty" in text:
        return "BEAUTY"
    return "PRODUCT"


def _spec_value(specs: dict[str, Any], *keys: str) -> str:
    for key, value in specs.items():
        label = str(key).lower()
        if any(token.lower() in label for token in keys):
            return _cell(value)
    return ""


def _image_urls(package: dict[str, Any]) -> list[str]:
    items = (package.get("image_assets") or {}).get("items") or []
    urls: list[str] = []
    for image in items:
        url = image.get("source_url") or image.get("file_url") or ""
        if url:
            urls.append(str(url))
    return urls


def _external_id_type(gtin: str) -> str:
    digits = re.sub(r"\D", "", gtin or "")
    if len(digits) == 12:
        return "UPC"
    if len(digits) == 13:
        return "EAN"
    return ""


def build_amazon_flat_file(package: dict[str, Any]) -> dict[str, Any]:
    rules = load_rules()["amazon"]
    input_data = package.get("input") or {}
    listing = package.get("listing") or {}
    specs = input_data.get("specs") or {}
    run = package.get("run") or {}
    category = str(input_data.get("category") or "")
    title_limit = _category_title_limit(category, rules)
    bullets = [_trim(item, int(rules["bullet_limit"])) for item in listing.get("bullets") or []]
    bullets = (bullets + ["", "", "", "", ""])[:5]
    image_urls = _image_urls(package)
    sku = _spec_value(specs, "商品id", "sku") or f"SKU-{run.get('id') or 'draft'}"
    gtin = _cell(input_data.get("gtin"))
    manufacturer = _cell(input_data.get("manufacturer")) or _cell(input_data.get("brand"))
    country = _cell(input_data.get("country_of_origin"))
    certification = _cell(input_data.get("certification"))

    row: dict[str, Any] = {
        "SKU": sku,
        "Product Type": _product_type(category),
        "Item Name": _trim(listing.get("title") or input_data.get("product_name"), title_limit),
        "Brand Name": _cell(input_data.get("brand")) or "Generic",
        "Manufacturer": manufacturer,
        "Product Description": _trim(listing.get("description"), int(rules["description_limit"])),
        "Search Terms": _cell(listing.get("search_terms")),
        "Standard Price": input_data.get("target_price") or "",
        "Currency": "USD",
        "Quantity": 100,
        "Item Length": _spec_value(specs, "长", "length"),
        "Item Width": _spec_value(specs, "宽", "width"),
        "Item Height": _spec_value(specs, "高", "height"),
        "Item Weight": _spec_value(specs, "重量", "weight"),
        "Country of Origin": country,
        "External Product ID": gtin,
        "External Product ID Type": _external_id_type(gtin),
        "Certification": certification,
        "Main Image URL": image_urls[0] if image_urls else "",
        "Browse Node": "",
        "Variation Theme": "",
        "Parentage": "",
        "Parent SKU": "",
    }
    for index, bullet in enumerate(bullets, start=1):
        row[f"Bullet Point {index}"] = bullet
    for index in range(6):
        row[f"Other Image URL {index + 1}"] = image_urls[index + 1] if len(image_urls) > index + 1 else ""

    checks: list[dict[str, str]] = []

    def check(field: str, status: str, message: str) -> None:
        checks.append({"field": field, "status": status, "message": message})

    title = str(row["Item Name"])
    if len(title) > title_limit:
        check("Item Name", "FAIL", f"{len(title)} 字符，超过类目上限 {title_limit}")
    else:
        check("Item Name", "PASS", f"{len(title)}/{title_limit} 字符")
    if len([b for b in bullets if b]) != 5:
        check("Bullet Point", "FAIL", "五点不足 5 条")
    else:
        check("Bullet Point", "PASS", "五点 5 条")
    search_bytes = len(str(row["Search Terms"]).encode("utf-8"))
    if search_bytes > int(rules["search_terms_bytes"]):
        check("Search Terms", "FAIL", f"{search_bytes} 字节，超过 250 字节")
    else:
        check("Search Terms", "PASS", f"{search_bytes}/250 字节")
    if row["Main Image URL"]:
        check("Main Image URL", "PASS", "已提供主图 URL")
    else:
        check("Main Image URL", "FAIL", "缺少主图 URL")

    required = list(rules["required_fields"])
    for field in required:
        if field in {"SKU", "Item Name", "Product Description", "Standard Price", "Quantity", "Main Image URL"}:
            continue
        if not str(row.get(field) or "").strip():
            level = "WARN" if field in {"Manufacturer", "Item Weight", "Country of Origin", "External Product ID"} else "FAIL"
            check(field, level, "字段为空，上传前需补充")
    if not gtin:
        check("GTIN", "WARN", "未提供 GTIN/UPC/EAN，需要申请豁免或补充条码")
    if not certification:
        check("Certification", "WARN", "未填写认证信息，按类目确认 CE/FCC/GPSR 等要求")
    if not row["Browse Node"]:
        check("Browse Node", "WARN", "未填写平台类目节点，需按站点选择")
    if len(image_urls) < int(rules["recommended_images"]):
        check("Images", "WARN", f"当前 {len(image_urls)} 张，建议至少 {rules['recommended_images']} 张")

    hard_fail = any(item["status"] == "FAIL" for item in checks)
    warn = any(item["status"] == "WARN" for item in checks)
    status = "FAIL" if hard_fail else ("WARN" if warn else "PASS")

    checklist = [
        "# Amazon Flat File 校验",
        "",
        f"- 类目：{category}",
        f"- 标题上限：{title_limit} 字符",
        f"- 五点上限：{rules['bullet_limit']} 字符/条",
        f"- 描述上限：{rules['description_limit']} 字符",
        f"- Search Terms：{rules['search_terms_bytes']} 字节",
        f"- 整体结论：**{status}**",
        "",
        "| 字段 | 状态 | 说明 |",
        "|---|---|---|",
        *[f"| {item['field']} | {item['status']} | {item['message']} |" for item in checks],
        "",
        "> 真实上传前，请用对应类目的官方 flat file 模板替换列头，并补齐类目必填属性。",
        "",
    ]

    txt = "\t".join(AMAZON_COLUMNS) + "\n" + "\t".join(_cell(row.get(col)) for col in AMAZON_COLUMNS) + "\n"
    csv_buffer = io.StringIO()
    csv_buffer.write(",".join(AMAZON_COLUMNS) + "\n")
    csv_buffer.write(",".join(f'"{_cell(row.get(col)).replace(chr(34), chr(34) * 2)}"' for col in AMAZON_COLUMNS) + "\n")

    return {
        "columns": AMAZON_COLUMNS,
        "row": row,
        "status": status,
        "checks": checks,
        "txt": txt.encode("utf-8"),
        "csv": csv_buffer.getvalue().encode("utf-8-sig"),
        "checklist": "\n".join(checklist),
    }


def build_shopee_workbook(package: dict[str, Any]) -> bytes:
    rules = load_rules()["shopee"]
    input_data = package.get("input") or {}
    listing = package.get("listing") or {}
    specs = input_data.get("specs") or {}
    run = package.get("run") or {}
    image_urls = _image_urls(package)
    bullets = [_cell(item) for item in listing.get("bullets") or []]
    description = _trim(
        "\n".join([str(listing.get("description") or ""), *[f"- {item}" for item in bullets]]),
        int(rules["description_limit"]),
    )
    title = _trim(listing.get("title") or input_data.get("product_name"), int(rules["title_limit"]))
    sku = _spec_value(specs, "商品id", "sku") or f"SKU-{run.get('id') or 'draft'}"
    values: dict[str, Any] = {
        "name": title,
        "description": description,
        "category": input_data.get("category") or "",
        "price": input_data.get("target_price") or "",
        "stock": rules["default_stock"],
        "sku": sku,
        "brand": input_data.get("brand") or "Generic",
        "condition": "New",
        "weight": _spec_value(specs, "重量", "weight"),
        "length": _spec_value(specs, "长", "length"),
        "width": _spec_value(specs, "宽", "width"),
        "height": _spec_value(specs, "高", "height"),
        "dts": rules["default_dts"],
        "parent_sku": "",
    }
    for index in range(1, int(rules["max_images"]) + 1):
        values[f"image{index}"] = image_urls[index - 1] if len(image_urls) >= index else ""

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Mass Upload"
    header_fill = PatternFill("solid", fgColor="1F4E3D")
    header_font = Font(color="FFFFFF", bold=True)
    for column_index, (header, _) in enumerate(SHOPEE_COLUMNS, start=1):
        cell = sheet.cell(row=1, column=column_index, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        sheet.column_dimensions[get_column_letter(column_index)].width = max(16, min(32, len(header) + 4))
    for column_index, (_, key) in enumerate(SHOPEE_COLUMNS, start=1):
        sheet.cell(row=2, column=column_index, value=values.get(key, ""))
    sheet.freeze_panes = "A2"

    notes = workbook.create_sheet("说明")
    note_lines = [
        ("字段", "说明"),
        ("模板口径", "按 Shopee 批量上传常见字段整理的演示模板，实际以站点后台下载的类目模板为准。"),
        ("标题上限", f"{rules['title_limit']} 字符"),
        ("描述上限", f"{rules['description_limit']} 字符"),
        ("图片数量", f"{rules['min_images']}-{rules['max_images']} 张，建议 {rules['recommended_images']} 张"),
        ("语言", "列头为泰/英双语；商品文案需按站点语言本地化后再上传。"),
        ("价格币种", "当前价格来自目标价（USD 演示值），上传前需切换为站点币种 THB。"),
        ("缺失字段", "GTIN、重量尺寸、类目节点等请在上传前补齐。"),
    ]
    for row_index, (key, value) in enumerate(note_lines, start=1):
        notes.cell(row=row_index, column=1, value=key).font = Font(bold=row_index == 1)
        notes.cell(row=row_index, column=2, value=value)
    notes.column_dimensions["A"].width = 16
    notes.column_dimensions["B"].width = 90

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def build_image_checklist(package: dict[str, Any]) -> dict[str, Any]:
    rules = load_rules()["amazon"]
    items = (package.get("image_assets") or {}).get("items") or []
    rows: list[dict[str, Any]] = []
    for image in items:
        try:
            path = object_path(image)
        except (KeyError, TypeError):
            path = None
        if not path or not path.exists():
            rows.append(
                {
                    "filename": image.get("filename") or image.get("id"),
                    "status": "MISSING",
                    "metrics": {},
                }
            )
            continue
        try:
            result = check_image(path.read_bytes(), image.get("filename") or path.name)
            rows.append(
                {
                    "filename": result["filename"] or path.name,
                    "status": result["status"],
                    "metrics": result["metrics"],
                }
            )
        except ValueError as exc:
            rows.append(
                {
                    "filename": image.get("filename") or path.name,
                    "status": "FAIL",
                    "metrics": {},
                    "error": str(exc),
                }
            )

    count = len(rows)
    levels = {row["status"] for row in rows}
    if "FAIL" in levels or "MISSING" in levels:
        status = "FAIL"
    elif "WARN" in levels or count < int(rules["recommended_images"]):
        status = "WARN"
    else:
        status = "PASS"

    lines = [
        "# 图片标准化检查",
        "",
        f"- 已选图片：{count} 张（建议 ≥{rules['recommended_images']} 张）",
        f"- 整体结论：**{status}**",
        "",
        "| 文件 | 状态 | 尺寸 | 比例 | 白底 | 主体占比 | 格式 |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        metrics = row.get("metrics") or {}
        lines.append(
            "| {filename} | {status} | {size} | {aspect} | {white} | {subject} | {fmt} |".format(
                filename=row["filename"],
                status=row["status"],
                size=f"{metrics.get('width', '—')}×{metrics.get('height', '—')}",
                aspect=metrics.get("aspect", "—"),
                white=metrics.get("white_ratio", "—"),
                subject=metrics.get("subject_ratio", "—"),
                fmt=metrics.get("format", "—"),
            )
        )
    if not rows:
        lines.append("| — | 未选择图片 | — | — | — | — | — |")
    lines.extend(
        [
            "",
            "## 仍需人工确认",
            "",
            "- 画面无文字、促销角标、Logo、水印、边框",
            "- 主图为纯白背景且商品占比 85% 左右",
            "- 图片需托管在可公开访问的 URL，平台才能抓取",
            "",
        ]
    )
    return {"status": status, "rows": rows, "markdown": "\n".join(lines)}
