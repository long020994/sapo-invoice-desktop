import unittest
from pathlib import Path
from unittest.mock import patch

import app as desktop_app


class FakeVar:
    def __init__(self, value=""):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class FakeWidget:
    def __init__(self):
        self.calls = []

    def configure(self, **kwargs):
        self.calls.append(("configure", kwargs))

    def delete(self, *args):
        self.calls.append(("delete", args))

    def insert(self, *args):
        self.calls.append(("insert", args))

    def selection_set(self, *args):
        self.calls.append(("selection_set", args))

    def activate(self, *args):
        self.calls.append(("activate", args))


class ImmediateThread:
    def __init__(self, target, daemon=True):
        self.target = target

    def start(self):
        self.target()


class ImmediateRoot:
    def __init__(self):
        self.callbacks = []

    def after(self, delay, callback):
        self.callbacks.append((delay, callback))
        callback()


class QueueWorkflowTests(unittest.TestCase):
    def make_app(self):
        instance = object.__new__(desktop_app.InvoiceDesktopApp)
        instance.files = ["invoice-1.jpg", "invoice-2.jpg", "invoice-3.pdf"]
        instance.results = []
        instance.busy = False
        instance.reanalyze_after_busy = False
        instance.mode_var = FakeVar("separate_invoices")
        instance.key_var = FakeVar("test-key")
        instance.db_var = FakeVar(str(Path(__file__)))
        instance.model_var = FakeVar("test-model")
        instance.analyze_button = FakeWidget()
        instance.file_list = FakeWidget()
        instance.invoice_discount_value_var = FakeVar("10")
        instance.invoice_discount_type_var = FakeVar("%")
        instance.root = ImmediateRoot()
        instance.set_status = lambda text: setattr(instance, "last_status", text)
        instance.refresh_results = lambda: None
        instance.show_file_preview = lambda path, file_index=0: setattr(
            instance, "last_preview", (path, file_index)
        )
        instance.clear_preview = lambda: setattr(instance, "preview_cleared", True)
        return instance

    def test_separate_mode_analyzes_only_first_file(self):
        instance = self.make_app()
        observed = {}

        def fake_analyze(paths, mode):
            observed["paths"] = list(paths)
            observed["mode"] = mode
            return [{"matched": True}]

        with patch.object(desktop_app.invoice_engine, "configure_runtime"), patch.object(
            desktop_app.invoice_engine, "analyze_paths", side_effect=fake_analyze
        ), patch.object(desktop_app.threading, "Thread", ImmediateThread):
            instance.analyze()

        self.assertEqual(observed["paths"], ["invoice-1.jpg"])
        self.assertEqual(observed["mode"], "separate_invoices")
        self.assertEqual(instance.results, [{"matched": True}])

    def test_exported_invoice_is_removed_and_next_is_prepared(self):
        instance = self.make_app()
        scheduled = []
        instance.root.after = lambda delay, callback: scheduled.append((delay, callback))
        instance.analyze = lambda: None

        instance.advance_separate_invoice("invoice-1.xlsx")

        self.assertEqual(instance.files, ["invoice-2.jpg", "invoice-3.pdf"])
        self.assertEqual(instance.results, [])
        self.assertEqual(instance.invoice_discount_value_var.get(), "")
        self.assertEqual(instance.invoice_discount_type_var.get(), "VND")
        self.assertEqual(instance.last_preview, ("invoice-2.jpg", 0))
        self.assertEqual(len(scheduled), 1)


if __name__ == "__main__":
    unittest.main()
