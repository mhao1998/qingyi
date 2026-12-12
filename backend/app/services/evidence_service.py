"""Evidence Ledger 校验。

目标：
1. 每个 claim 必须有证据；
2. 证据必须存在且属于当前任务；
3. INFERENCE 不能进入最终 Listing；
4. 每个 claim 至少有一条 OWN_FACT，防止把竞品能力写成自有卖点；
5. 自有卖点里不能出现竞品品牌名。
"""

from __future__ import annotations

import re

from ..db import get_conn
from ..domain.schemas import Claim, LintIssue


def validate_claims(task_id: str, claims: list[Claim]) -> list[LintIssue]:
    issues: list[LintIssue] = []
    if not claims:
        return [LintIssue(
            code="CLAIMS_MISSING", level="ERROR", field="claims",
            message="Listing 没有任何 claim，无法追溯。",
        )]

    ids = {evidence_id for claim in claims for evidence_id in claim.evidence_ids}
    evidence_types: dict[str, str] = {}
    brands: list[str] = []
    if ids:
        placeholders = ",".join("?" for _ in ids)
        with get_conn() as conn:
            rows = conn.execute(
                f"SELECT id, evidence_type FROM evidence_item WHERE task_id = ? AND id IN ({placeholders})",
                (task_id, *ids),
            ).fetchall()
            evidence_types = {row["id"]: row["evidence_type"] for row in rows}
            brands = [
                row["brand"]
                for row in conn.execute(
                    "SELECT DISTINCT brand FROM competitor WHERE brand IS NOT NULL"
                ).fetchall()
                if row["brand"]
            ]

    for claim in claims:
        if not claim.evidence_ids:
            issues.append(LintIssue(
                code="CLAIM_WITHOUT_EVIDENCE", level="ERROR", field=claim.field,
                message=f"{claim.claim_id} 没有绑定证据。",
            ))
            continue

        missing = [evidence_id for evidence_id in claim.evidence_ids if evidence_id not in evidence_types]
        if missing:
            issues.append(LintIssue(
                code="EVIDENCE_NOT_FOUND", level="ERROR", field=claim.field,
                message=f"{claim.claim_id} 引用了不存在的证据：{', '.join(missing)}",
            ))
            continue

        types = {evidence_types[evidence_id] for evidence_id in claim.evidence_ids}
        if "INFERENCE" in types:
            issues.append(LintIssue(
                code="INFERENCE_IN_FINAL", level="ERROR", field=claim.field,
                message=f"{claim.claim_id} 引用了模型推断，不能进入最终 Listing。",
            ))
        if "OWN_FACT" not in types:
            issues.append(LintIssue(
                code="CLAIM_WITHOUT_OWN_FACT", level="ERROR", field=claim.field,
                message=f"{claim.claim_id} 没有自有事实证据，可能把竞品能力写成了自有卖点。",
            ))
        for brand in brands:
            if re.search(r"\b" + re.escape(brand) + r"\b", claim.text, re.IGNORECASE):
                issues.append(LintIssue(
                    code="COMPETITOR_BRAND_IN_OWN_CLAIM", level="ERROR", field=claim.field,
                    message=f"{claim.claim_id} 出现竞品品牌：{brand}",
                ))

    return issues
