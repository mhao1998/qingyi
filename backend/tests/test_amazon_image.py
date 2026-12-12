"""主图合规检查的单元测试。"""

from __future__ import annotations

import io
import unittest

from PIL import Image, ImageDraw

from app.amazon.image_check import check_image


def _image(bg: tuple[int, int, int] | str, box: tuple[int, int, int, int], size=(1200, 1200)) -> bytes:
    image = Image.new("RGB", size, bg)
    draw = ImageDraw.Draw(image)
    draw.rectangle(box, fill=(200, 60, 40))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


class ImageCheckTest(unittest.TestCase):
    def test_white_background_passes(self) -> None:
        result = check_image(_image("white", (150, 150, 1050, 1050)), "white.png")
        self.assertEqual(result["status"], "PASS")
        self.assertGreaterEqual(result["metrics"]["white_ratio"], 0.9)

    def test_gray_background_fails(self) -> None:
        result = check_image(_image((180, 180, 180), (150, 150, 1050, 1050)), "gray.png")
        self.assertEqual(result["status"], "FAIL")

    def test_small_image_warns(self) -> None:
        result = check_image(_image("white", (50, 50, 450, 450), (500, 500)), "small.png")
        self.assertEqual(result["status"], "WARN")
        self.assertIn("size", [check["id"] for check in result["checks"]])

    def test_invalid_bytes(self) -> None:
        with self.assertRaises(ValueError):
            check_image(b"not-an-image", "bad.jpg")

    def test_manual_checks_present(self) -> None:
        result = check_image(_image("white", (150, 150, 1050, 1050)), "white.png")
        self.assertEqual({item["id"] for item in result["manual_checks"]}, {"text", "logo"})


if __name__ == "__main__":
    unittest.main()
