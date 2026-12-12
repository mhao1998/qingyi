"""库存补货 CSV 的单元测试。"""

from __future__ import annotations

from datetime import date
import unittest

from app.amazon.inventory import parse_inventory_csv


class InventoryCsvTest(unittest.TestCase):
    def test_stockout_risk(self) -> None:
        csv_text = (
            "sku,on_hand,inbound,units_sold_30d,lead_time_days,safety_days,moq,pack_size\n"
            "BOX-60L,100,50,900,20,10,100,50\n"
        )
        result = parse_inventory_csv(csv_text, today=date(2026, 12, 9))
        row = result["rows"][0]
        self.assertEqual(row["daily_sales"], 30)
        self.assertEqual(row["cover_days"], 5.0)
        self.assertEqual(row["reorder_point"], 900)
        self.assertEqual(row["suggested_qty"], 750)
        self.assertEqual(row["status"], "断货风险")
        self.assertEqual(row["stockout_date"], "2026-12-14")

    def test_overstock(self) -> None:
        csv_text = "sku,on_hand,inbound,units_sold_30d,lead_time_days\nSKU-1,1200,0,300,15\n"
        row = parse_inventory_csv(csv_text)["rows"][0]
        self.assertEqual(row["cover_days"], 120.0)
        self.assertEqual(row["suggested_qty"], 0)
        self.assertEqual(row["status"], "库存偏高")

    def test_chinese_headers(self) -> None:
        csv_text = "商品编码,可售库存,在途,30天销量,备货天数\nBOX-1,200,100,300,15\n"
        result = parse_inventory_csv(csv_text)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["rows"][0]["sku"], "BOX-1")

    def test_missing_columns(self) -> None:
        with self.assertRaises(ValueError):
            parse_inventory_csv("foo,bar\n1,2\n")


if __name__ == "__main__":
    unittest.main()
