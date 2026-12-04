import unittest
from unittest.mock import patch

import app as desktop_app
import invoice_engine
import sapo_direct


class ProductEditingTests(unittest.TestCase):
    def test_catalog_creation_saves_cost_before_success(self):
        instance = object.__new__(desktop_app.InvoiceDesktopApp)
        instance.root = None
        details = dict(name="Test", sku="99999", barcode="99999", sale_price=60000,
                       cost_price=42000, unit_name="Cái", image_url="")
        api = unittest.mock.Mock()
        api.create_product.return_value = ({"id": 1, "name": "Test"}, {"id": 2, "price": 60000})
        api.put_variant.return_value = {"variant": {"id": 2, "cost": 42000}}
        with patch.object(instance, "open_new_product_dialog", return_value=details), \
             patch.object(instance, "get_sapo_config", return_value={"store": "test"}), \
             patch.object(sapo_direct, "SapoApiClient", return_value=api), \
             patch.object(instance, "_save_catalog_record") as save, \
             patch.object(instance, "set_status"), \
             patch.object(desktop_app.messagebox, "showinfo"), \
             patch.object(desktop_app.messagebox, "showerror") as error:
            instance.create_catalog_product()
        error.assert_not_called()
        api.put_variant.assert_called_once_with(2, {"cost": "42000"})
        self.assertEqual(save.call_args.args[0]["cost"], 42000)

    def test_create_sends_cost_separately_from_sale(self):
        client = object.__new__(sapo_direct.SapoApiClient)
        with patch.object(invoice_engine.product_index, "products", []), patch.object(
            client, "request_json", return_value={"product": {"id": 1, "variants": [{"id": 2}]}}
        ) as request:
            client.create_product("Test", "99999", sale_price=60000, cost_price=42000)
        fields = request.call_args.kwargs["payload"]["product"]["variants"][0]
        self.assertNotIn("cost", fields)
        self.assertEqual(fields["price"], "60000")

    def test_cost_written_to_inventory_and_read_back(self):
        client = object.__new__(sapo_direct.SapoApiClient)
        calls = []
        def request(method, path, params=None, payload=None):
            calls.append((method, path, payload))
            if path == "/admin/variants/2.json":
                return {"variant": {"id": 2, "inventory_item_id": 99, "price": 60000}}
            return {"inventory_item": {"id": 99, "cost_price": 42000}}
        with patch.object(client, "request_json", side_effect=request):
            result = client.put_variant(2, {"cost": "42000", "price": "60000"})
        self.assertEqual(calls[0][2], {"variant": {"id": 2, "price": "60000"}})
        self.assertEqual(calls[1], ("PUT", "/admin/inventory_items/99.json", {"inventory_item": {"id": 99, "cost_price": 42000}}))
        self.assertEqual(calls[2][:2], ("GET", "/admin/inventory_items/99.json"))
        self.assertEqual(result["variant"]["cost"], 42000)

    def test_inventory_missing_cost_is_not_success_even_for_zero(self):
        client = object.__new__(sapo_direct.SapoApiClient)
        with patch.object(client, "request_json", side_effect=[
            {"variant": {"id": 2, "inventory_item_id": 99}},
            {"inventory_item": {"cost_price": 0}}, {"inventory_item": {}},
        ]):
            with self.assertRaisesRegex(RuntimeError, "giá vốn"):
                client.put_variant(2, {"cost": 0})

    def test_failed_cost_verification_retains_created_id_for_retry(self):
        client = unittest.mock.Mock()
        client.create_product.return_value = ({"id": 1}, {"id": 2, "cost": 0})
        client.get_variant.return_value = {"variant": {"id": 2, "cost": 0}}
        client.put_variant.return_value = {"variant": {"id": 2, "cost": 0}}
        row = {"new_product": True, "matched": True, "price": 42000, "new_sale_price": 60000}
        with self.assertRaisesRegex(RuntimeError, "giá vốn"):
            sapo_direct.sync_invoice_products(client, [row])
        self.assertFalse(row["new_product"])
        self.assertEqual(row["variant_id"], 2)
        self.assertTrue(row["initial_cost_pending"])
        client.put_variant.return_value = {"variant": {"id": 2, "cost": 42000}}
        sapo_direct.sync_invoice_products(client, [row])
        self.assertEqual(client.create_product.call_count, 1)
        self.assertEqual(row["system_cost"], 42000)

    def test_image_upload_requires_sapo_confirmation(self):
        client = object.__new__(sapo_direct.SapoApiClient)
        with patch.object(client, "request_json", return_value={"image": {"id": 55, "src": "https://x/image.jpg"}}):
            response = client.add_product_image(10, "https://x/image.jpg")
        self.assertEqual(response["image"]["id"], 55)

    def test_image_upload_fails_when_sapo_does_not_confirm_it(self):
        client = object.__new__(sapo_direct.SapoApiClient)
        with patch.object(client, "request_json", return_value={}), patch.object(
            client, "get_product", return_value={"product": {"images": []}}
        ), patch.object(sapo_direct.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "chưa xác nhận ảnh"):
                client.add_product_image(10, "https://x/image.jpg")

    def test_sequence_uses_latest_live_and_pending_codes(self):
        instance = object.__new__(desktop_app.InvoiceDesktopApp)
        instance.results = [{"sku": "14455", "new_product": True}]
        instance._live_sku_records = [{"sku": "14454"}]
        with patch.object(invoice_engine.product_index, "products", [{"sku": "14444"}]):
            self.assertEqual(instance.suggest_next_numeric_sku(), "14456")

    def test_local_duplicate_blocks_creation_without_network(self):
        client = object.__new__(sapo_direct.SapoApiClient)
        with patch.object(invoice_engine.product_index, "products", [{"sku": "14455"}]), patch.object(client, "request_json") as request:
            with self.assertRaisesRegex(ValueError, "đã tồn tại"):
                client.create_product("New", "14455", cost_price=42000)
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

    def test_unit_only_change_is_sent_to_variant(self):
        class Client:
            def __init__(self):
                self.variant_updates = []

            def put_variant(self, variant_id, fields):
                self.variant_updates.append((variant_id, fields.copy()))
                return {"variant": {"id": variant_id, **fields}}

        client = Client()
        item = {
            "matched": True,
            "variant_id": 20,
            "product_id": 10,
            "unit_name": "Chai",
            "unit_changed": True,
            "system_sale_price": 50000,
            "new_sale_price": 50000,
        }

        sapo_direct.sync_invoice_products(client, [item])

        self.assertEqual(client.variant_updates, [(20, {"unit": "Chai"})])
        self.assertFalse(item["unit_changed"])

    def test_sync_stops_when_sapo_does_not_persist_name(self):
        class Client:
            def put_product(self, product_id, fields):
                return {"product": {"id": product_id, "name": "Tên cũ"}}

            def get_product(self, product_id):
                return {"product": {"id": product_id, "name": "Tên cũ"}}

        item = {
            "matched": True,
            "variant_id": 20,
            "product_id": 10,
            "sapo_name": "Tên mới",
            "product_name_changed": True,
        }

        with self.assertRaisesRegex(RuntimeError, "tên sản phẩm"):
            sapo_direct.sync_invoice_products(Client(), [item])

        self.assertTrue(item["product_name_changed"])


if __name__ == "__main__":
    unittest.main()
