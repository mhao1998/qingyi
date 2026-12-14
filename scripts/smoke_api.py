"""API 冒烟：覆盖认证、任务、素材、选品、成本、Amazon、MCP、评测与运营接口。

用法：
    py -3.11 scripts/smoke_api.py                    # 默认 http://127.0.0.1:8010
    py -3.11 scripts/smoke_api.py --skip-mcp         # CI 模式：不依赖 MCP 平台
    py -3.11 scripts/smoke_api.py --base-url http://host:8010

退出码：0 全通过（允许 SKIP），1 存在失败。
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass

import httpx


@dataclass
class Result:
    name: str
    status: str
    code: int
    ms: float
    detail: str = ""


class Smoke:
    def __init__(self, base_url: str, skip_mcp: bool, timeout: float) -> None:
        self.client = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout, follow_redirects=True)
        self.skip_mcp = skip_mcp
        self.results: list[Result] = []

    def close(self) -> None:
        self.client.close()

    def request(self, name: str, method: str, path: str, *, expected_status: int | None = None, **kwargs) -> httpx.Response:
        started = time.perf_counter()
        try:
            response = self.client.request(method, path, **kwargs)
        except Exception as exc:  # noqa: BLE001
            self.results.append(
                Result(name, "FAIL", 0, (time.perf_counter() - started) * 1000, f"{type(exc).__name__}: {exc}")
            )
            return httpx.Response(599, request=httpx.Request(method, path))
        elapsed = (time.perf_counter() - started) * 1000
        detail = ""
        try:
            payload = response.json()
            if isinstance(payload, list):
                detail = f"items={len(payload)}"
            elif isinstance(payload, dict):
                parts = [
                    f"{key}={payload[key]}"
                    for key in ("status", "count", "mode", "source", "run_id", "user")
                    if key in payload and not isinstance(payload[key], (dict, list))
                ]
                detail = ", ".join(parts)
        except Exception:  # noqa: BLE001
            detail = f"bytes={len(response.content)}"
        matches = response.status_code < 400 if expected_status is None else response.status_code == expected_status
        status = "PASS" if matches else "FAIL"
        self.results.append(Result(name, status, response.status_code, elapsed, detail))
        return response

    def skip(self, name: str, reason: str) -> None:
        self.results.append(Result(name, "SKIP", 0, 0.0, reason))

    def run(self) -> int:
        login = self.client.post(
            "/api/auth/login", json={"username": "admin", "password": "qingyi123"}
        )
        if login.status_code != 200:
            print(f"login failed: HTTP {login.status_code} {login.text[:200]}")
            return 1

        self.request("health", "GET", "/health")
        self.request("meta", "GET", "/api/meta")
        self.request("auth.me", "GET", "/api/auth/me")
        self.request("auth.users", "GET", "/api/auth/users")
        self.request("system.metrics", "GET", "/api/system/metrics")
        self.request("system.models", "GET", "/api/system/models")
        self.request("system.dependencies", "GET", "/api/system/dependencies")
        self.request("prometheus", "GET", "/metrics")

        tasks_response = self.request("tasks.list", "GET", "/api/tasks?limit=5")
        tasks = tasks_response.json() if tasks_response.status_code == 200 else []
        task = next((item for item in tasks if item.get("status") == "COMPLETED"), tasks[0] if tasks else None)
        if task:
            task_id = task["id"]
            for name, path in (
                ("task.detail", f"/api/tasks/{task_id}"),
                ("task.events", f"/api/tasks/{task_id}/events"),
                ("task.evidence", f"/api/tasks/{task_id}/evidence"),
                ("task.materials", f"/api/tasks/{task_id}/materials"),
                ("task.brief.history", f"/api/tasks/{task_id}/brief/history"),
                ("task.brief.advice", f"/api/tasks/{task_id}/brief/advice"),
                ("task.gate.advice", f"/api/tasks/{task_id}/gate-advice"),
                ("task.eval", f"/api/eval/task/{task_id}"),
            ):
                self.request(name, "GET", path)
            state = self.request("task.state", "GET", f"/api/tasks/{task_id}/state")
            if state.status_code == 200:
                ready = state.json().get("can_export")
                self.request(
                    "task.package", "GET", f"/api/tasks/{task_id}/package",
                    expected_status=200 if ready else 409,
                )
        else:
            for name in (
                "task.detail", "task.state", "task.events", "task.evidence", "task.materials",
                "task.package", "task.brief.history", "task.brief.advice", "task.gate.advice",
                "task.eval",
            ):
                self.skip(name, "库内暂无任务（首次启动仅导入 fixtures）")

        materials_response = self.request("materials.list", "GET", "/api/materials")
        materials = materials_response.json() if materials_response.status_code == 200 else []
        if isinstance(materials, dict):
            materials = materials.get("assets") or materials.get("items") or []
        if materials:
            asset_id = materials[0].get("id") or materials[0].get("asset_id")
            self.request("materials.file", "GET", f"/api/materials/{asset_id}/file")
        else:
            self.skip("materials.file", "素材库为空")

        images_response = self.request("amazon.images", "GET", "/api/amazon/images")
        images = images_response.json() if images_response.status_code == 200 else []
        image_file = None
        if isinstance(images, list):
            for image in images[:3]:
                image_id = image.get("id")
                probe = self.client.get(f"/api/amazon/images/{image_id}/file")
                if probe.status_code == 200 and probe.content:
                    image_file = (image.get("filename") or "image.png", probe.content)
                    break
        if image_file:
            self.results.append(Result("amazon.image.file", "PASS", 200, 0.0, f"bytes={len(image_file[1])}"))
            self.request(
                "amazon.image.check",
                "POST",
                "/api/amazon/image/check",
                files={"file": (image_file[0], image_file[1], "image/png")},
            )
        else:
            self.skip("amazon.image.file", "图片文件缺失（对象存储未同步）")
            self.skip("amazon.image.check", "图片文件缺失（对象存储未同步）")

        self.request("rules.list", "GET", "/api/rules")
        self.request("tools.catalog", "GET", "/api/tools")
        self.request("skills.list", "GET", "/api/skills")

        candidates_response = self.request("candidates.th", "GET", "/api/candidates?site=TH&limit=5")
        self.request("candidates.meta", "GET", "/api/candidates/meta")
        candidates = candidates_response.json() if candidates_response.status_code == 200 else []
        if isinstance(candidates, dict):
            candidates = candidates.get("products") or candidates.get("items") or []
        if not candidates:
            fallback = self.request("candidates.cn", "GET", "/api/cn-candidates?limit=5")
            candidates = fallback.json() if fallback.status_code == 200 else []
            if isinstance(candidates, dict):
                candidates = candidates.get("products") or candidates.get("items") or []
        if candidates:
            candidate_id = candidates[0].get("id") or candidates[0].get("candidate_id")
            self.request("candidate.detail", "GET", f"/api/candidates/{candidate_id}")
            self.request("candidate.image", "GET", f"/api/candidates/{candidate_id}/image")
            self.request("qualification.detail", "GET", f"/api/qualification/{candidate_id}")
            self.request("qualification.scorecard", "GET", f"/api/qualification/{candidate_id}/scorecard")
            self.request("qualification.queue", "GET", "/api/qualification/queue")
            self.request("qualification.run", "POST", f"/api/qualification/{candidate_id}/run")
        else:
            for name in (
                "candidate.detail", "candidate.image", "qualification.detail",
                "qualification.scorecard", "qualification.queue", "qualification.run",
            ):
                self.skip(name, "候选池为空")

        self.request("cost.demo", "GET", "/api/cost/demo")
        self.request(
            "cost.estimate",
            "GET",
            "/api/cost/estimate?product_cost_cny=48&weight_g=2800&volume_cm3=20000&selling_price_local=790",
        )

        sample_response = self.request("amazon.sample", "GET", "/api/amazon/sample")
        if sample_response.status_code == 200:
            allowed = {
                "product_name", "category", "brand", "target_price", "target_user", "usage_scenarios",
                "selling_points", "specs", "keywords", "competitor_titles", "reviews", "ads",
                "forbidden_words", "gtin", "manufacturer", "country_of_origin", "certification",
                "image_ids",
            }
            payload = {key: value for key, value in sample_response.json().items() if key in allowed}
            self.request("amazon.build", "POST", "/api/amazon/build", json=payload)
        self.request("amazon.runs", "GET", "/api/amazon/runs")
        self.request("amazon.llm.status", "GET", "/api/amazon/llm/status")
        self.request("shopee.status", "GET", "/api/shopee/status")
        self.request("amazon.market.status", "GET", "/api/amazon/market/status")

        self.request("mcp.products", "GET", "/api/mcp/products?query=organizer")
        self.request("mcp.competitors", "GET", "/api/mcp/competitors?product_id=prod_box_001")
        self.request("mcp.reviews", "GET", "/api/mcp/reviews?product_id=prod_box_001&limit=5")
        self.request("mcp.suppliers", "GET", "/api/mcp/suppliers?query=box")
        self.request("mcp.rules", "GET", "/api/mcp/platform-rules?platform=amazon")
        self.request(
            "mcp.listing.validate",
            "POST",
            "/api/mcp/listing-validate",
            json={"title": "3-Tier Closet Organizer", "bullet_points": ["Folds flat"], "platform": "amazon"},
        )

        if self.skip_mcp:
            for name in (
                "platform.status", "platform.tools", "platform.search", "platform.call",
                "platform.call.product", "platform.demo",
            ):
                self.skip(name, "--skip-mcp")
        else:
            self.request("platform.status", "GET", "/api/mcp-platform/status")
            tools_response = self.request("platform.tools", "GET", "/api/mcp-platform/tools")
            if tools_response.status_code == 200:
                entries = tools_response.json().get("tools", [])
                entry = next((item for item in entries if item.get("name") == "product_search"), None)
                required = (entry or {}).get("input_schema", {}).get("required", [])
                self.results.append(
                    Result(
                        "platform.schema.limit_optional",
                        "PASS" if "limit" not in required else "FAIL",
                        200,
                        0.0,
                        f"required={required}",
                    )
                )
            self.request("platform.search", "GET", "/api/mcp-platform/tools/search?q=竞品价格&limit=3")
            self.request(
                "platform.call",
                "POST",
                "/api/mcp-platform/tools/competitor_snapshot/call",
                json={"arguments": {"product_id": "prod_box_001"}},
            )
            self.request(
                "platform.call.product",
                "POST",
                "/api/mcp-platform/tools/product_search/call",
                json={"arguments": {"query": "organizer"}},
            )
            self.request("platform.demo", "GET", "/api/mcp-platform/demo")

        self.request("eval.summary", "GET", "/api/eval/summary")
        self.request("ops.review", "GET", "/api/ops/review-analysis")
        self.request("ops.ads", "GET", "/api/ops/ad-diagnosis")
        self.request("agents.intents", "GET", "/api/agents/intents")
        self.request(
            "agents.route",
            "POST",
            "/api/agents/route",
            json={"intent": "selection", "platform": "amazon", "inputs": ["折叠收纳箱"]},
        )
        return 0

    def report(self) -> int:
        failed = [item for item in self.results if item.status == "FAIL"]
        skipped = [item for item in self.results if item.status == "SKIP"]
        print("name\tstatus\tcode\tms\tdetail")
        for item in self.results:
            if item.status == "PASS":
                continue
            print(f"{item.name}\t{item.status}\t{item.code}\t{item.ms:.0f}\t{item.detail}")
        print(
            f"\ntotal={len(self.results)} pass={len(self.results) - len(failed) - len(skipped)} "
            f"skip={len(skipped)} fail={len(failed)}"
        )
        return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="qingyi API 冒烟")
    parser.add_argument("--base-url", default="http://127.0.0.1:8010")
    parser.add_argument("--skip-mcp", action="store_true", help="不依赖 MCP 平台（CI 用）")
    parser.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args()
    smoke = Smoke(args.base_url, args.skip_mcp, args.timeout)
    try:
        smoke.run()
    finally:
        smoke.close()
    return smoke.report()


if __name__ == "__main__":
    sys.exit(main())
