import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class PlaygroundTests(unittest.TestCase):
    def test_playground_is_self_contained(self):
        text = (ROOT / "playground.html").read_text(encoding="utf-8")
        self.assertIn("疾病知识推理 Playground", text)
        self.assertIn("const MODEL = ", text)
        self.assertNotIn("__MODEL_DATA__", text)
        self.assertIn("var(--blue)", text)
        self.assertNotIn('src="http', text)

    def test_embedded_model_matches_saved_model(self):
        saved = json.loads(
            (ROOT / "models" / "diagnosis_model.json").read_text(encoding="utf-8")
        )
        text = (ROOT / "playground.html").read_text(encoding="utf-8")
        marker = "const MODEL = "
        start = text.index(marker) + len(marker)
        end = text.index(";\n    const EXAMPLES", start)
        embedded = json.loads(text[start:end])
        self.assertEqual(embedded["training"]["rows"], saved["training"]["rows"])
        self.assertEqual(embedded["tree"]["size"], saved["tree"]["size"])
        self.assertEqual(
            embedded["metrics"]["bayes_accuracy"],
            saved["metrics"]["bayes_accuracy"],
        )


if __name__ == "__main__":
    unittest.main()
