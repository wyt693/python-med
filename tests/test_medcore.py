import tempfile
import unittest
from pathlib import Path

from medcore.bayes import estimate_network, infer
from medcore.constants import FEATURE_KEYS, LABEL_KEYS
from medcore.data import load_course_js
from medcore.model import evaluate, train_models
from medcore.tree import build_tree, predict, tree_size


ROOT = Path(__file__).resolve().parents[1]
JS_PATH = ROOT / "data" / "ddxplus.js"


class CoreModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = load_course_js(JS_PATH)

    def test_course_dataset_contract(self):
        self.assertEqual(len(self.dataset.train), 4000)
        self.assertEqual(len(self.dataset.test), 1000)
        self.assertEqual(len(FEATURE_KEYS), 16)
        self.assertEqual(len(LABEL_KEYS), 5)

    def test_bayes_posterior_is_distribution(self):
        network = estimate_network(self.dataset.train, FEATURE_KEYS, LABEL_KEYS)
        result = infer(network, "Disease", {"E_201": 1, "E_123": 0})
        self.assertAlmostEqual(
            sum(probability for _, probability in result["posterior"]), 1.0
        )
        self.assertEqual(len(result["trace"]), 14)

    def test_tree_checkpoint_and_unknown_fallback(self):
        tree = build_tree(
            self.dataset.train,
            list(FEATURE_KEYS) + ["age", "sex"],
            max_depth=4,
            min_leaf=8,
        )
        self.assertEqual(tree_size(tree), {"nodes": 17, "leaves": 9, "depth": 4})
        result = predict(tree, {})
        self.assertTrue(result["fallback"])

    def test_end_to_end_metrics(self):
        model = train_models(
            self.dataset,
            max_depth=4,
            min_leaf=8,
            evaluate_test=True,
        )
        self.assertGreater(model["metrics"]["bayes_accuracy"], 0.95)
        self.assertGreater(model["metrics"]["tree_accuracy"], 0.80)


if __name__ == "__main__":
    unittest.main()
