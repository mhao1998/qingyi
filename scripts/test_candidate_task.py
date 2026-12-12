"""End-to-end smoke test for a candidate-backed task."""

from __future__ import annotations

import json

import httpx

BASE = "http://127.0.0.1:8010"


def post(path: str, body: dict) -> dict:
    response = httpx.post(f"{BASE}{path}", json=body, timeout=180)
    response.raise_for_status()
    return response.json()


def main() -> None:
    candidate = httpx.get(f"{BASE}/api/cn-candidates", timeout=20).json()["products"][0]
    task = post(
        "/api/tasks",
        {
            "candidate_id": candidate["id"],
            "platform": "shopee",
            "site": "CN",
            "locale": "zh-CN",
            "category": candidate["category"],
            "mode": "NEW_PRODUCT",
            "product_name": candidate["title"],
        },
    )
    task_id = task["id"]
    state = post(f"/api/tasks/{task_id}/run", {})
    opportunity = state["state"]["opportunity_candidates"][0]
    print("G1", state["status"], state["gate"], opportunity["price_band"])

    state = post(
        f"/api/tasks/{task_id}/gates/G1/resume",
        {"gate_code": "G1", "action": "APPROVE", "operator": "test", "reason": "candidate", "payload": {"opportunity_id": opportunity["opportunity_id"]}},
    )
    brief = state["state"]["product_brief"]
    print("G2", state["status"], state["gate"], brief["product_name"][:30])

    state = post(
        f"/api/tasks/{task_id}/gates/G2/resume",
        {"gate_code": "G2", "action": "APPROVE", "operator": "test", "reason": "candidate", "payload": {"brief_id": brief["brief_id"]}},
    )
    draft = state["state"].get("listing_draft") or {}
    print("G3", state["status"], state["gate"], "lint", len(draft.get("lint_issues") or []))

    state = post(
        f"/api/tasks/{task_id}/gates/G3/resume",
        {"gate_code": "G3", "action": "APPROVE", "operator": "test", "reason": "candidate", "payload": {"material_task_id": state["state"].get("material_task_id")}},
    )
    report = state["state"].get("compliance_report") or {}
    print("G4", state["status"], state["gate"], "compliance", report.get("status"), report.get("error_count"))

    state = post(
        f"/api/tasks/{task_id}/gates/G4/resume",
        {"gate_code": "G4", "action": "APPROVE", "operator": "test", "reason": "candidate", "payload": {}},
    )
    print("DONE", state["status"], state["current_node"], "task", task_id)
    package = httpx.get(f"{BASE}/api/tasks/{task_id}/package?format=json", timeout=60).json()
    print("PACKAGE", list(package.keys()))
    print("TITLE", (package.get("listing_draft") or {}).get("title"))


if __name__ == "__main__":
    main()
