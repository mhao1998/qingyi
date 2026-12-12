"""生成泰国站单位经济报告。

在 backend 目录运行：

    py -3.11 scripts/cost_report.py
    py -3.11 scripts/cost_report.py --platform shopee

产物默认写到 `data/reports/`：Markdown、JSON、SVG 成本瀑布图。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# 允许直接 `py -3.11 scripts/cost_report.py` 运行
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.pricing.report import write_report  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="生成跨境单位经济报告")
    parser.add_argument("--country", default="TH", help="市场画像，默认 TH")
    parser.add_argument("--platform", default="tiktok_shop", help="平台，默认 tiktok_shop")
    parser.add_argument("--out", default=None, help="输出目录，默认 data/reports")
    args = parser.parse_args()

    paths = write_report(Path(args.out) if args.out else None, platform=args.platform)
    for kind, path in paths.items():
        print(f"{kind}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
