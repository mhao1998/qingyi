"""页面冒烟：Playwright 登录后逐页检查标题与内容是否渲染。

用法：
    py -3.11 scripts/smoke_ui.py --base-url http://127.0.0.1:5173

未安装 playwright / chromium 时自动 SKIP（退出码 0），便于本地按需运行。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PAGES = [
    ("/tasks", "商品任务"),
    ("/selection", "选品采集池"),
    ("/qualification", "合格判定中心"),
    ("/amazon", "Amazon 单品上架包"),
    ("/eval", "评测与运营诊断"),
    ("/mcp", "MCP 工具目录"),
    ("/rules", "平台规则库"),
    ("/agents", "Agent 编排"),
]


def _screenshot(page, name: str) -> str:
    directory = Path("data/logs")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"ui-smoke-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}.png"
    page.screenshot(path=str(path), full_page=True)
    return str(path)


def main() -> int:
    parser = argparse.ArgumentParser(description="qingyi 页面冒烟")
    parser.add_argument("--base-url", default="http://127.0.0.1:5173")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--password", default="qingyi123")
    args = parser.parse_args()

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("SKIP: playwright 未安装（pip install -r scripts/requirements-smoke.txt）")
        return 0

    base = args.base_url.rstrip("/")
    failures: list[str] = []
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except Exception as exc:  # noqa: BLE001
            print(f"SKIP: chromium 不可用（{type(exc).__name__}）")
            return 0
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        try:
            page.goto(base, wait_until="domcontentloaded", timeout=30000)
            login_input = page.locator("input[placeholder='admin']")
            try:
                login_input.wait_for(state="visible", timeout=20000)
            except Exception:  # noqa: BLE001
                pass  # 已有登录态时不会渲染登录表单
            if login_input.count():
                page.fill("input[placeholder='admin']", args.username)
                page.fill("input[placeholder='请输入口令']", args.password)
                # antd 会在两个中文字之间插空格（"登 录"），按 submit 角色定位更稳
                page.locator("button[type='submit']").first.click()
                try:
                    page.wait_for_url("**/tasks", timeout=30000)
                    print("PASS login")
                except Exception:  # noqa: BLE001
                    shot = _screenshot(page, "login")
                    failures.append(f"登录后未跳转 /tasks，截图 {shot}")
                    print("FAIL login")

            for path, heading in PAGES:
                try:
                    page.goto(base + path, wait_until="domcontentloaded", timeout=30000)
                    page.get_by_text(heading, exact=False).first.wait_for(timeout=20000)
                    print(f"PASS {path}\t{heading}")
                except Exception:  # noqa: BLE001
                    shot = _screenshot(page, path)
                    failures.append(f"{path} 未渲染「{heading}」，截图 {shot}")
                    print(f"FAIL {path}\t{heading}")
        finally:
            browser.close()

    if failures:
        print("\n失败页面：")
        for item in failures:
            print(f"- {item}")
        return 1
    print(f"\n页面冒烟通过：{len(PAGES)} 个页面")
    return 0


if __name__ == "__main__":
    sys.exit(main())
