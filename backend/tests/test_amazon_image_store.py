"""图片素材入库、来源/授权、导出拦截的单元测试。"""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from app.amazon import image_store
from app.amazon.image_store import image_assets, list_images, save_image, update_license
from app.config import settings
from app.db import init_db


def _png() -> bytes:
    image = Image.new("RGB", (1200, 1200), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((150, 150, 1050, 1050), fill=(200, 60, 40))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


class ImageStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = settings.database_path
        self.old_dir = image_store.IMAGE_DIR
        settings.database_path = Path(self.tmp.name) / "test.db"
        image_store.IMAGE_DIR = Path(self.tmp.name) / "images"
        init_db()

    def tearDown(self) -> None:
        settings.database_path = self.old_db
        image_store.IMAGE_DIR = self.old_dir
        self.tmp.cleanup()

    def test_save_list_dedup(self) -> None:
        first = save_image(_png(), "taobao.png", source_url="https://example.com/a.png", source_site="taobao")
        self.assertFalse(first["deduped"])
        self.assertEqual(first["image"]["source_site"], "taobao")
        self.assertEqual(first["image"]["license_status"], "authorized")
        self.assertTrue((image_store.IMAGE_DIR / Path(first["image"]["object_key"]).name).exists())

        second = save_image(_png(), "taobao-copy.png", source_site="taobao")
        self.assertTrue(second["deduped"])
        self.assertEqual(len(list_images()), 1)

    def test_demo_does_not_block_export(self) -> None:
        record = save_image(_png(), "taobao.png", source_site="taobao")["image"]
        assets = image_assets([record["id"]])
        self.assertTrue(assets["export_ready"])
        self.assertEqual(assets["blocked"], [])

        update_license(record["id"], "unknown")
        assets = image_assets([record["id"]])
        self.assertTrue(assets["export_ready"])
        self.assertEqual(assets["blocked"], [])
        self.assertEqual(assets["unknown_count"], 1)

    def test_invalid_license(self) -> None:
        with self.assertRaises(ValueError):
            save_image(_png(), "x.png", license_status="stolen")


if __name__ == "__main__":
    unittest.main()
