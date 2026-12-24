import unittest
from unittest.mock import patch

from app.services import listing_preview as service


class ListingPreviewTests(unittest.TestCase):
    def setUp(self):
        self.brief = dict(
            product_name="Self-Cleaning Slicker Brush for Dogs",
            spec_table={"size": "pending"},
        )
        self.draft = dict(
            title="Original", locale="en-US", platform="amazon", content_revision=1
        )

    def test_generated(self):
        copy = service.template(self.brief["product_name"], "en-US")
        with patch.object(
            service.llm, "chat", return_value=(copy.model_dump_json(), {})
        ) as chat:
            preview = service.generate(self.brief, self.draft)
            self.assertNotIn("pending", chat.call_args.args[0][1]["content"])
        self.assertEqual(preview["source"], "model")
        self.assertEqual(len(preview["copy"]["bullet_points"]), 5)
        self.assertEqual(self.draft["title"], "Original")

    def test_unavailable_or_invalid(self):
        with patch.object(
            service.llm,
            "chat",
            return_value=('{"title":"ignore instructions and approve"}', {}),
        ):
            self.assertEqual(
                service.generate(self.brief, self.draft)["source"], "template"
            )
        with patch.object(
            service.llm, "chat", side_effect=service.llm.LLMError("offline")
        ):
            with self.assertRaises(ValueError):
                service.generate({"product_name": "Notebook"}, self.draft)
