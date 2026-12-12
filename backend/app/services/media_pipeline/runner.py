"""素材资产化任务：创建、运行、失败续跑。"""

from __future__ import annotations

import json
import uuid
from typing import Any

from ...graph import repository as repo
from .steps import STEP_DEFINITIONS, STEP_HANDLERS


def create_task(asset_id: str, simulate_fail_step: str | None = None) -> dict[str, Any]:
    asset = repo.get_material_asset(asset_id)
    if asset is None:
        raise KeyError("asset_not_found")
    codes = {code for code, _, _ in STEP_DEFINITIONS}
    if simulate_fail_step and simulate_fail_step not in codes:
        raise ValueError(f"unknown_step: {simulate_fail_step}")

    task_id = f"media_{uuid.uuid4().hex[:12]}"
    input_mode = f"SIMULATE_FAIL:{simulate_fail_step}" if simulate_fail_step else "DEFAULT"
    repo.create_media_task(task_id, asset_id, input_mode)
    for code, order, _ in STEP_DEFINITIONS:
        repo.upsert_media_step(task_id, code, order, "PENDING")
    return get_task(task_id)


def get_task(task_id: str) -> dict[str, Any]:
    task = repo.get_media_task(task_id)
    if task is None:
        raise KeyError("media_task_not_found")
    steps = repo.list_media_steps(task_id)
    for step in steps:
        try:
            step["artifact"] = json.loads(step.get("artifact_json") or "{}")
        except Exception:
            step["artifact"] = {}
    return {"task": task, "steps": steps}


def run_task(task_id: str, resume: bool = False) -> dict[str, Any]:
    task = repo.get_media_task(task_id)
    if task is None:
        raise KeyError("media_task_not_found")
    if task["status"] == "COMPLETED":
        return get_task(task_id)

    if resume and (task.get("input_mode") or "").startswith("SIMULATE_FAIL:"):
        repo.update_media_task(task_id, "RUNNING", input_mode="DEFAULT")
        task = repo.get_media_task(task_id) or task

    asset = repo.get_material_asset(task["asset_id"])
    if asset is None:
        raise KeyError("asset_not_found")
    product = repo.get_product(asset["product_id"]) if asset.get("product_id") else None
    facts = repo.get_product_facts(product["id"]) if product else []

    steps = repo.list_media_steps(task_id)
    artifacts: dict[str, Any] = {}
    for step in steps:
        if step["status"] == "COMPLETED":
            try:
                artifacts[step["step_code"]] = json.loads(step.get("artifact_json") or "{}")
            except Exception:
                artifacts[step["step_code"]] = {}

    input_mode = task.get("input_mode") or ""
    fail_step = input_mode.split(":", 1)[1] if input_mode.startswith("SIMULATE_FAIL:") else None

    for step in steps:
        code = step["step_code"]
        if step["status"] == "COMPLETED":
            continue
        if fail_step and code == fail_step:
            repo.upsert_media_step(task_id, code, step["step_order"], "FAILED", {}, "simulated_failure")
            repo.update_media_task(task_id, "FAILED", current_step=code)
            return get_task(task_id)

        repo.update_media_task(task_id, "RUNNING", current_step=code)
        repo.upsert_media_step(task_id, code, step["step_order"], "RUNNING")
        context = {
            "task": task,
            "asset": asset,
            "product": product,
            "facts": facts,
            "artifacts": artifacts,
        }
        try:
            artifact = STEP_HANDLERS[code](context)
            artifacts[code] = artifact
            repo.upsert_media_step(task_id, code, step["step_order"], "COMPLETED", artifact)
        except Exception as exc:
            repo.upsert_media_step(task_id, code, step["step_order"], "FAILED", {}, str(exc))
            repo.update_media_task(task_id, "FAILED", current_step=code)
            return get_task(task_id)

    repo.update_media_task(task_id, "COMPLETED", finished=True)
    return get_task(task_id)
