"""MCP 工具检索评测：用 qrels 标注重跑 search_tools，复用五项指标。

依赖已启动的 MCP 中台（默认 http://127.0.0.1:8190）：
    py -3.11 -m app.eval.tool_search_eval
    py -3.11 -m app.eval.tool_search_eval --top-k 5 --out data/logs/tool_search_eval.json
    py -3.11 -m app.eval.tool_search_eval --min-recall 0.9   # 低于阈值退出码 1

Token 默认取环境变量 MCP_TOKEN，未设置时用演示 Token yf_mcp_dev_token。
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .retrieval_eval import score_ranking

QRELS_PATH = Path(__file__).with_name("tool_search_qrels.json")
CATALOG_TOOLS = {
    "product_search",
    "competitor_snapshot",
    "review_sample",
    "supplier_quote",
    "platform_rule_search",
    "listing_validate",
    "shopee_category_list",
    "shopee_market_overview",
    "shopee_item_ranking",
    "shopee_keyword_ranking",
    "amazon_product_search",
    "call_tool",
    "search_tools",
}


def _post(url: str, headers: dict[str, str], payload: dict[str, Any], timeout: int = 30) -> tuple[int, Any, str]:
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST")
    for key, value in headers.items():
        request.add_header(key, value)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, response.headers, response.read().decode("utf-8")


def _payload(text: str) -> dict[str, Any]:
    """兼容 SSE 与普通 JSON 两种响应。"""

    for line in reversed(text.splitlines()):
        if line.startswith("data:"):
            return json.loads(line[len("data:"):].strip())
    return json.loads(text or "{}")


class ToolSearchClient:
    def __init__(self, base_url: str, token: str, timeout: int = 30) -> None:
        self.url = base_url.rstrip("/") + "/mcp"
        self.timeout = timeout
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json; charset=utf-8",
        }

    def open(self) -> None:
        status, headers, _ = _post(
            self.url,
            self.headers,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "tool-search-eval", "version": "0"},
                },
            },
            self.timeout,
        )
        if status != 200:
            raise RuntimeError(f"initialize 失败：HTTP {status}")
        session = headers.get("Mcp-Session-Id")
        if session:
            self.headers["Mcp-Session-Id"] = session
        _post(
            self.url,
            self.headers,
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            self.timeout,
        )

    def search(self, query: str, domain: str, top_k: int) -> tuple[list[str], dict[str, Any]]:
        arguments: dict[str, Any] = {"query": query, "limit": top_k}
        if domain:
            arguments["domain"] = domain
        _, _, text = _post(
            self.url,
            self.headers,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "search_tools", "arguments": arguments},
            },
            self.timeout,
        )
        payload = _payload(text)
        if "error" in payload:
            raise RuntimeError(f"tools/call 失败：{payload['error']}")
        content = (payload.get("result") or {}).get("content") or []
        if not content:
            raise RuntimeError("tools/call 没有返回 content")
        body = json.loads(content[0].get("text") or "{}")
        tools = [row.get("name") for row in body.get("tools") or []]
        return [name for name in tools if name], body.get("retrieval") or {}


def load_qrels() -> list[dict[str, Any]]:
    return json.loads(QRELS_PATH.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="MCP 工具检索 qrels 评测")
    parser.add_argument("--base-url", default=os.environ.get("MCP_BASE_URL", "http://127.0.0.1:8190"))
    parser.add_argument("--token", default=os.environ.get("MCP_TOKEN", "yf_mcp_dev_token"))
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--out", default=str(Path("data/logs/tool_search_eval.json")))
    parser.add_argument("--min-recall", type=float, default=None, help="可选门槛：低于该 Recall 退出码 1")
    args = parser.parse_args()

    cases = load_qrels()
    top_k = max(1, min(args.top_k, 10))
    client = ToolSearchClient(args.base_url, args.token)
    try:
        client.open()
    except Exception as exc:  # noqa: BLE001
        print(f"SKIP: MCP 中台不可用（{exc}）")
        return 0

    rows: list[dict[str, Any]] = []
    totals: dict[str, list[float]] = {}
    retrieval: dict[str, Any] = {}
    for case in cases:
        expected = set(case["expected"])
        try:
            names, meta = client.search(case["query"], case.get("domain") or "", top_k)
        except Exception as exc:  # noqa: BLE001
            print(f"FAIL\t{case['query']}\t{exc}")
            return 1
        retrieval = retrieval or meta
        metrics = score_ranking(names, expected, top_k)
        for key, value in metrics.items():
            totals.setdefault(key, []).append(value)
        missing = sorted(expected - set(names))
        rows.append(
            {
                "query": case["query"],
                "domain": case.get("domain") or "",
                "expected": sorted(expected),
                "returned": names,
                "missing": missing,
                "metrics": {key: round(value, 4) for key, value in metrics.items()},
            }
        )
        mark = "PASS" if not missing else "MISS"
        print(f"{mark}\t{case['query']}\t命中 {len(expected) - len(missing)}/{len(expected)}\t{', '.join(names[:3])}")

    summary = {key: round(sum(values) / len(values), 4) for key, values in totals.items()}
    print("\n检索配置:", json.dumps(retrieval, ensure_ascii=False))
    print("汇总（逐 query 平均）:", json.dumps(summary, ensure_ascii=False))
    misses = [row for row in rows if row["missing"]]
    print(f"未完全命中 {len(misses)}/{len(rows)} 条")
    for row in misses[:5]:
        print(f"  MISS {row['query']}  缺 {row['missing']}")

    output = {
        "dataset": f"tool_search_qrels: {len(cases)} queries / {len(CATALOG_TOOLS)} catalog tools",
        "base_url": args.base_url,
        "top_k": top_k,
        "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "retrieval": retrieval,
        "metrics": summary,
        "miss_count": len(misses),
        "rows": rows,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"明细已写入 {out_path}")

    if args.min_recall is not None:
        recall_key = f"recall@{top_k}"
        if summary.get(recall_key, 0.0) < args.min_recall:
            print(f"GATE FAIL: {recall_key}={summary.get(recall_key)} < {args.min_recall}")
            return 1
        print(f"GATE PASS: {recall_key}={summary.get(recall_key)} >= {args.min_recall}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
