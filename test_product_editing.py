import unittest
from unittest.mock import patch

import app as desktop_app
import invoice_engine
import sapo_direct


class ProductEditingTests(unittest.TestCase):
    def test_sequence_uses_latest_live_and_pending_codes(self):
        instance = object.__new__(desktop_app.InvoiceDesktopApp)
        instance.results = [{"sku": "14455", "new_product": True}]
        instance._live_sku_records = [{"sku": "14454"}]
        with patch.object(invoice_engine.product_index, "products", [{"sku": "14444"}]):
            self.assertEqual(instance.suggest_next_numeric_sku(), "14456")

    def test_live_duplicate_blocks_creation_before_write(self):
        client = object.__new__(sapo_direct.SapoApiClient)
        with patch.object(sapo_direct, "download_products", return_value=[{
            "id": 1, "variants": [{"id": 2, "sku": "14455"}]
        }]), patch.object(client, "request_json") as request:
            with self.assertRaisesRegex(ValueError, "đã tồn tại"):
                client.create_product("New", "14455")
            request.assert_not_called()

    def test_product_index_recovers_image_url_from_sapo_images(self):
        index = invoice_engine.ProductIndex([{
            "variant_id": 7,
            "name": "Sản phẩm có ảnh",
            "images": [{"src": "https://cdn.example/product.jpg"}],
        }])

        self.assertEqual(
            index.products[0]["image_url"],
            "https://cdn.example/product.jpg",
        )

    def test_public_suggestion_keeps_editing_metadata(self):
        suggestion = invoice_engine.public_suggestion({
            "item": {
                "variant_id": 9,
                "product_id": 3,
                "name": "Sản phẩm",
                "unit_name": "Chai",
                "image_url": "https://cdn.example/image.jpg",
            },
            "score": 100,
            "price_diff": 0,
        })

        self.assertEqual(suggestion["product_id"], 3)
        self.assertEqual(suggestion["unit_name"], "Chai")
        self.assertEqual(suggestion["image_url"], "https://cdn.example/image.jpg")

    def test_new_sku_sequence_starts_at_14444_and_ignores_large_numeric_skus(self):
        instance = object.__new__(desktop_app.InvoiceDesktopApp)
        products = [
            {"sku": "14443"},
            {"sku": "142145"},
            {"sku": "8936012345678"},
        ]

        with patch.object(invoice_engine.product_index, "products", products):
            self.assertEqual(instance.suggest_next_numeric_sku(), "14444")
            self.assertEqual(instance.suggest_next_numeric_sku(), "14445")

    def test_changed_product_name_is_sent_to_sapo(self):
        class Client:
            def __init__(self):
                self.product_updates = []

            def put_product(self, product_id, fields):
                self.product_updates.append((product_id, fields))
                return {"product": {"id": product_id, **fields}}

        client = Client()
        item = {
            "matched": True,
            "variant_id": 20,
            "product_id": 10,
            "sapo_name": "Tên sản phẩm mới",
            "product_name_changed": True,
        }

        sapo_direct.sync_invoice_products(client, [item])

        self.assertEqual(client.product_updates, [(10, {"name": "Tên sản phẩm mới"})])
        self.assertFalse(item["product_name_changed"])


if __name__ == "__main__":
    unittest.main()
