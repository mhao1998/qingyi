"""线上监控与 bad case 导出：纯函数校验。"""

from __future__ import annotations

import unittest

from app.eval.online import bad_cases_csv


class OnlineEvalTest(unittest.TestCase):
    def test_bad_cases_csv_has_bom_and_header(self) -> None:
        data = bad_cases_csv(
            [
                {
                    "candidate_type": "REVISION",
                    "task_id": "task_1",
                    "product_name": "测试商品",
                    "reason": "人工改写 2 次",
                    "detail": "可回流为生成评测样本",
                    "occurred_at": "2026-12-14 10:00:00",
                }
            ]
        )

        text = data.decode("utf-8-sig")
        lines = text.strip().splitlines()
        self.assertEqual(
            lines[0],
            "candidate_type,task_id,product_name,reason,detail,occurred_at",
        )
        self.assertIn("REVISION,task_1,测试商品", lines[1])
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"), "Excel 打开中文需要 BOM")


if __name__ == "__main__":
    unittest.main()
