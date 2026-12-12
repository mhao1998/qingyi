"""父图服务：启动、恢复、查询状态。

对外只暴露三个动作：
- start(task_id)：首次运行到 G1；
- resume(task_id, gate_code, payload)：恢复当前 Gate；
- get_state(task_id)：返回当前状态、等待中的 Gate 和下一步节点。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from typing import Any

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from ..config import settings
from ..domain.schemas import GateResumePayload
from . import repository as repo
from .gates import validate_gate_resume
from .parent_graph import build_parent_graph


class ListingWorkflowService:
    """单进程内复用一份图与 Checkpointer。"""

    def __init__(self) -> None:
        settings.checkpoints_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(settings.checkpoints_path), check_same_thread=False)
        self._saver = SqliteSaver(self._conn)
        self._graph = build_parent_graph(self._saver)
        self._lock = threading.RLock()

    def _config(self, task_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": task_id}}

    def start(self, task_id: str) -> dict[str, Any]:
        task = repo.get_task(task_id)
        if task is None:
            raise KeyError("task_not_found")
        if task["status"] == "CANCELLED":
            raise ValueError("task_cancelled")

        with self._lock:
            snapshot = self._graph.get_state(self._config(task_id))
            if snapshot.values:
                # 已经启动过：重试 run 不重新跑链路。
                return self._build_state(task_id, snapshot)

            repo.update_task(task_id, "RUNNING", "selection_insight")
            repo.record_event(task_id, "graph", "RUN_STARTED", "RUNNING")
            candidate = json.loads(task.get("candidate_json") or "null")
            if (
                candidate is None
                and task.get("product_name")
                and task.get("data_source") != "FIXTURE"
            ):
                # 手工建任务：用任务自身信息合成候选，避免回退到 fixtures 商品
                candidate = {
                    "id": f"manual_{task_id}",
                    "title": task["product_name"],
                    "site": task.get("site") or "US",
                    "category": task.get("category") or "general",
                    "source": "MANUAL",
                    "price": 19.99,
                    "currency": "USD",
                    "keywords": [],
                    "note": "手工创建任务，成本、目标价、卖点与规格需人工补充",
                }
            initial_state = {
                "task_id": task_id,
                "platform": task["platform"],
                "site": task["site"],
                "locale": task["locale"],
                "category": task["category"],
                "mode": task["mode"],
                "product_name": task["product_name"],
                "product_id": None,
                "competitor_asins": json.loads(task["competitor_asins_json"] or "[]"),
                "candidate": candidate,
                "status": "RUNNING",
                "current_node": "selection_insight",
                "content_revision": int(task["content_revision"] or 0),
                "gate_status": "NONE",
                "last_gate": "",
                "error_summary": "",
            }
            result = self._graph.invoke(initial_state, config=self._config(task_id))
            return self._after_invoke(task_id, result)

    def resume(
        self,
        task_id: str,
        gate_code: str,
        payload: GateResumePayload,
    ) -> dict[str, Any]:
        task = repo.get_task(task_id)
        if task is None:
            raise KeyError("task_not_found")
        if task["status"] == "CANCELLED":
            raise ValueError("task_cancelled")

        waiting = repo.get_waiting_gate(task_id)
        if waiting is None:
            raise ValueError("当前没有等待中的 Gate")
        if waiting != gate_code:
            raise ValueError(f"当前等待 {waiting}，不能恢复 {gate_code}")

        with self._lock:
            snapshot = self._graph.get_state(self._config(task_id))
            values = dict(snapshot.values or {})
            validate_gate_resume(gate_code, payload, values)

            payload_key = json.dumps(payload.payload, ensure_ascii=False, sort_keys=True)
            digest = hashlib.sha1(payload_key.encode("utf-8")).hexdigest()[:12]
            idem_key = f"gate:{task_id}:{gate_code}:{payload.action}:{digest}"
            if not repo.reserve_idempotency(idem_key, task_id, "GATE_RESUME"):
                # 已经恢复过：直接返回当前状态，不重复执行。
                return self._build_state(task_id, self._graph.get_state(self._config(task_id)))

            try:
                repo.update_task(task_id, "RUNNING", f"gate_{gate_code.lower()}")
                repo.record_event(
                    task_id,
                    f"gate_{gate_code.lower()}",
                    "GATE_RESUME_REQUESTED",
                    "RUNNING",
                    output_summary=f"{payload.action} by {payload.operator}",
                )
                result = self._graph.invoke(
                    Command(resume=payload.model_dump(mode="json")),
                    config=self._config(task_id),
                )
            except Exception:
                repo.release_idempotency(idem_key)
                raise

            return self._after_invoke(task_id, result)

    def get_state(self, task_id: str) -> dict[str, Any]:
        task = repo.get_task(task_id)
        if task is None:
            raise KeyError("task_not_found")
        with self._lock:
            snapshot = self._graph.get_state(self._config(task_id))
            return self._build_state(task_id, snapshot)

    def update_values(self, task_id: str, values: dict[str, Any]) -> dict[str, Any]:
        """把人工编辑写回图状态（不触发节点执行），用于内容改写等场景。"""

        task = repo.get_task(task_id)
        if task is None:
            raise KeyError("task_not_found")
        with self._lock:
            self._graph.update_state(self._config(task_id), values)
        return self.get_state(task_id)

    def purge(self, task_id: str) -> None:
        """删除任务的 Checkpoint 线程，避免任务删除后残留可恢复状态。"""

        with self._lock:
            self._conn.execute("DELETE FROM writes WHERE thread_id = ?", (task_id,))
            self._conn.execute("DELETE FROM checkpoints WHERE thread_id = ?", (task_id,))
            self._conn.commit()

    def _after_invoke(self, task_id: str, result: dict[str, Any]) -> dict[str, Any]:
        revision = result.get("content_revision")
        if revision is not None:
            repo.update_task_revision(task_id, int(revision))
        waiting = repo.get_waiting_gate(task_id)
        if waiting:
            repo.update_task(task_id, "WAITING_GATE", f"gate_{waiting.lower()}")
        else:
            status = result.get("status", "RUNNING")
            current_node = result.get("current_node", "UNKNOWN")
            repo.update_task(task_id, status, current_node)
        return self.get_state(task_id)

    def _build_state(self, task_id: str, snapshot) -> dict[str, Any]:
        task = repo.get_task(task_id)
        if task is None:
            raise KeyError("task_not_found")
        waiting = repo.get_waiting_gate(task_id)
        return {
            "task_id": task_id,
            "status": task["status"],
            "current_node": task["current_node"],
            "gate": {"code": waiting, "status": "WAITING"} if waiting else None,
            "next": list(snapshot.next or []),
            "state": dict(snapshot.values or {}),
        }


_service: ListingWorkflowService | None = None


def get_service() -> ListingWorkflowService:
    global _service
    if _service is None:
        _service = ListingWorkflowService()
    return _service
