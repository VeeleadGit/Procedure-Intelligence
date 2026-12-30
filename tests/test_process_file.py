import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("SHAREPOINT_SITE_URL", "https://contoso.sharepoint.com/sites/Proc")
os.environ.setdefault("AZURE_OPENAI_ENDPOINT", "https://x.openai.azure.com/")
os.environ.setdefault("AZURE_OPENAI_DEPLOYMENT", "gpt-5-mini")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import function_app  # noqa: E402

STEPS = [{"title": "Wear gloves", "rowType": "SafetyCheck", "description": "Put on gloves."},
         {"title": "Read the fault code", "rowType": "Step", "description": "Note the code.", "expectedResult": "Code is shown"}]


class FakeGraph:
    def __init__(self, status="", locked=False):
        self.status, self.locked, self.rows, self.marks = status, locked, [], []

    def get_file_metadata(self, _): return {"AIProcessed": self.status}
    def download_file_bytes(self, _): return b"1. Wear gloves. 2. Read the fault code."
    def insert_procedure_step(self, row): self.rows.append(row)

    def mark_file_processed(self, _, status_text):
        self.marks.append(status_text)
        return not self.locked


class FakeAI:
    def __init__(self, **result): self.result = result
    def process_document(self, *_): return self.result


class ProcessFile(unittest.TestCase):
    def run_file(self, graph, name="SOP-008_RevB.txt", **result):
        return function_app.process_file(graph, FakeAI(**(result or {"isProcedure": True, "steps": STEPS})), "CS-50", {"name": name, "id": "1"})

    def test_steps_are_saved_unapproved_and_file_is_marked(self):
        graph = FakeGraph()
        result = self.run_file(graph)
        self.assertEqual(result["stepsCreated"], 2)
        self.assertEqual([r["PI_StepId"] for r in graph.rows], ["SOP-008.B.001", "SOP-008.B.002"])
        self.assertTrue(all(r["PI_Approved"] is False for r in graph.rows))
        self.assertEqual(graph.marks, ["AI processing", "AI processed over"])

    def test_finished_locked_and_unsupported_files_save_nothing(self):
        for graph, name in ((FakeGraph(status="AI processed over"), "a.txt"), (FakeGraph(status="AI skipped: not a procedure"), "a.txt"),
                            (FakeGraph(locked=True), "a.txt"), (FakeGraph(), "sheet.xlsx")):
            self.assertIsNone(self.run_file(graph, name))
            self.assertEqual(graph.rows, [])

    def test_document_without_steps_is_marked_skipped(self):
        graph = FakeGraph()
        self.assertEqual(self.run_file(graph, isProcedure=False, steps=[])["skipped"], "not a procedure")
        self.assertEqual((graph.rows, graph.marks[-1]), ([], "AI skipped: not a procedure"))


if __name__ == "__main__":
    unittest.main()
