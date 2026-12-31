import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("SHAREPOINT_SITE_URL", "https://contoso.sharepoint.com/sites/Proc")
os.environ.setdefault("AZURE_OPENAI_ENDPOINT", "https://x.openai.azure.com/")
os.environ.setdefault("AZURE_OPENAI_DEPLOYMENT", "gpt-5-mini")
sys.path.insert(0, str(ROOT / "src"))
from core import app_settings, graph_service  # noqa: E402

FILE = {"id": "1", "name": "SOP 1.docx", "file": {}, "parentReference": {"driveId": "D"}}


class Response:
    def __init__(self, status, data): self.status_code, self.data = status, data
    def raise_for_status(self): pass
    def json(self): return self.data


class FindDocument(unittest.TestCase):
    def find(self, address, status=200, data=FILE):
        graph, calls = graph_service.GraphService(), []
        graph._drive_id = "D"
        with patch.object(graph, "_headers", dict), \
             patch.object(graph_service.requests, "get", lambda url, **_: calls.append(url) or Response(status, data)):
            return graph.get_file_by_url(address), calls[0]

    def test_a_library_address_is_opened_inside_the_library(self):
        for address in ("https://contoso.sharepoint.com/sites/Proc/Procedures/Model%20A/SOP%201.docx?web=1",
                        "https://CONTOSO.sharepoint.com/sites/proc/procedures/Model A/SOP 1.docx"):
            self.assertIn("/drives/D/root:/Model%20A/SOP%201.docx?", self.find(address)[1])

    def test_other_links_still_work(self):
        self.assertIn("/shares/u!", self.find("https://contoso.sharepoint.com/:w:/s/Proc/abc")[1])

    def test_missing_or_foreign_documents_are_refused(self):
        with self.assertRaises(ValueError):
            self.find("https://contoso.sharepoint.com/sites/Proc/Procedures/x.docx", status=404)
        with self.assertRaises(ValueError):
            self.find("https://contoso.sharepoint.com/sites/Other/x.docx", data={**FILE, "parentReference": {"driveId": "other"}})


class SetupPage(unittest.TestCase):
    config = json.loads((ROOT / "installer/installer.config.json").read_text())
    release = json.loads((ROOT / "infra/release.json").read_text())

    def test_page_and_app_check_the_same_columns(self):
        self.assertEqual(self.config["lists"], app_settings.REQUIRED_COLUMNS)

    def test_page_installs_this_version(self):
        self.assertEqual(self.config["templateVersion"], self.release["tag"])
        self.assertEqual(self.config["templateUrl"], f"https://raw.githubusercontent.com/{self.release['repo']}/{self.release['tag']}/infra/azuredeploy.json")


if __name__ == "__main__":
    unittest.main()
