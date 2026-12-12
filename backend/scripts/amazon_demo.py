"""Amazon 单品上架包演示。

在 backend 目录运行：

    py -3.11 scripts/amazon_demo.py
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.amazon.pipeline import build_package  # noqa: E402
from app.amazon.sample import SAMPLE  # noqa: E402


def main() -> int:
    package = build_package(SAMPLE)
    out_dir = Path(__file__).resolve().parents[2] / "data" / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d")
    json_path = out_dir / f"amazon_package_{stamp}.json"
    md_path = out_dir / f"amazon_package_{stamp}.md"
    json_path.write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(package["markdown"], encoding="utf-8")

    print(f"title: {package['listing']['title']}")
    print(f"compliance: {package['compliance']['status']} (errors={package['compliance']['error_count']})")
    print(f"keyword coverage: {package['keyword_coverage']['coverage']:.0%}")
    print(f"ACOS: {package['ads'].get('acos', 'n/a')}")
    print(f"markdown: {md_path}")
    print(f"json: {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
