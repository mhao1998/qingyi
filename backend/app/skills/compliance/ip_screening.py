"""IP 初筛：商标、专利、版权、外观。P0 用 fixture，P2 接真实检索。"""

from __future__ import annotations

import json
from pathlib import Path

from ...domain.schemas import ListingDraft, ReviewIssue

IP_PATH = Path(__file__).resolve().parents[2] / "fixtures" / "ip_records.json"


def check(draft: ListingDraft) -> list[ReviewIssue]:
    text = " ".join([draft.title, *draft.bullet_points, draft.description]).lower()
    records = json.loads(IP_PATH.read_text(encoding="utf-8"))
    issues: list[ReviewIssue] = []

    for record in records:
        if (record.get("owner") or "").upper() == "SELF":
            continue
        if not any(keyword.lower() in text for keyword in record.get("keywords", [])):
            continue
        level = "ERROR" if record.get("risk_level") == "HIGH" else "WARNING"
        issues.append(
            ReviewIssue(
                issue_id=f"issue_ip_{record['id']}",
                issue_type="IP",
                level=level,
                target_field="title/bullets/description",
                responsible_node="listing_creation",
                message=f"{record['type']} 风险：{record['name']}（{record['owner']}/{record['status']}）",
                suggestion=record.get("note", ""),
                evidence_ids=[],
            )
        )
    return issues
