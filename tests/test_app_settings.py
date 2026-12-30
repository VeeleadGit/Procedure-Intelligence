import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.update(SHAREPOINT_SITE_URL="https://contoso.sharepoint.com/sites/Proc", AZURE_OPENAI_ENDPOINT="https://x.openai.azure.com/",
                  AZURE_OPENAI_DEPLOYMENT="gpt-5-mini", WEBSITE_HOSTNAME="func-new.azurewebsites.net")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from core import app_settings, config  # noqa: E402


class Response:
    def raise_for_status(self): pass


class FakeList:
    """Stands in for the App Configuration list."""
    site_id = "site"

    def __init__(self, rows):
        self.rows = {i: {"id": str(i), **r} for i, r in enumerate(rows)}
        self.writes = 0

    def _headers(self): return {}
    def list_id(self, path): return "list"
    def get_list_items(self, _): return list(self.rows.values())

    def patch(self, url, json, **_):
        self.rows[int(url.split("/")[-2])].update(json)
        self.writes += 1
        return Response()

    def post(self, url, json, **_):
        n = len(self.rows)
        self.rows[n] = {"id": str(n), **json["fields"]}
        self.writes += 1
        return Response()

    def value(self, key):
        return next(json.loads(r["PI_ConfigValue"]) for r in self.rows.values() if r["PI_ConfigKey"] == key)


def row(key, value):
    return {"PI_ConfigKey": key, "PI_ConfigValue": value if isinstance(value, str) else json.dumps(value)}


class SaveAppSettings(unittest.TestCase):
    def save(self, site, installed="2026-01-02T00:00:00Z", key="KEY", test_ai=lambda: "ok"):
        with patch.object(config, "INSTALLED_AT", installed), \
             patch.object(config, "FUNCTION_APP_RESOURCE_ID", "/subscriptions/s/func-new"), \
             patch.object(app_settings, "_own_function_key", lambda: key), \
             patch.object(app_settings.requests, "patch", site.patch), patch.object(app_settings.requests, "post", site.post):
            return app_settings.save_app_settings(site, test_ai)

    def test_empty_list_gets_all_rows(self):
        site = FakeList([])
        self.save(site)
        self.assertEqual(site.value("plantAi")["functionUrl"], "https://func-new.azurewebsites.net/api/feedback_steps")
        self.assertEqual(site.value("AIExtract")["functionUrl"], "https://func-new.azurewebsites.net/api/process_library")
        self.assertEqual(site.value("AIExtract")["functionKey"], "KEY")
        self.assertEqual(site.value("azureSetup")["stage"], "done")

    def test_other_values_are_kept(self):
        site = FakeList([row("plantAi", {"threshold": 0.75, "functionUrl": ""}), row("docTypes", {"custom": []})])
        self.save(site)
        self.assertEqual(site.value("plantAi")["threshold"], 0.75)
        self.assertEqual(site.value("docTypes"), {"custom": []})

    def test_second_run_writes_nothing_and_new_key_is_saved(self):
        site = FakeList([])
        self.save(site)
        before = site.writes
        self.save(site)
        self.assertEqual(site.writes, before)
        self.save(site, key="ROTATED")
        self.assertEqual(site.value("plantAi")["functionKey"], "ROTATED")

    def test_newer_install_is_not_overwritten(self):
        site = FakeList([row("azureSetup", {"installedAt": "2026-06-01T00:00:00Z", "functionAppName": "func-other"})])
        self.assertIn("Not saved", self.save(site))
        self.assertEqual(site.writes, 0)

    def test_new_install_is_saved_only_after_the_ai_test_passes(self):
        def broken():
            raise RuntimeError("model down")
        site = FakeList([])
        with self.assertRaises(RuntimeError):
            self.save(site, test_ai=broken)
        self.assertEqual(site.writes, 0)
        self.save(site)
        self.save(site, key="ROTATED", test_ai=broken)     # already connected: not tested again
        self.assertEqual(site.value("plantAi")["functionKey"], "ROTATED")

    def test_damaged_row_is_not_overwritten(self):
        site = FakeList([row("plantAi", "{broken")])
        with self.assertRaises(ValueError):
            self.save(site)
        self.assertEqual(site.writes, 0)


if __name__ == "__main__":
    unittest.main()
