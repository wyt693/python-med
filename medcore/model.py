"""训练、保存、加载并运行贝叶斯网络与决策树诊断模型。"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .bayes import (
    count_training_data,
    estimate_network_from_counts,
    infer,
    validate_network,
)
from .constants import (
    DISEASES,
    FEATURE_KEYS,
    FEATURE_NAMES,
    FEATURES,
    LABEL_KEYS,
    LABEL_NAMES,
    age_group,
)
from .data import Dataset, Row
from .tree import build_tree, predict as predict_tree, rules as tree_rules, tree_size

MODEL_VERSION = 1
DECISION_FEATURES = list(FEATURE_KEYS) + ["age", "sex"]


def build_network(
    totals: dict[str, int],
    positive: dict[str, dict[str, int]],
    alpha: float = 1.0,
):
    network = estimate_network_from_counts(
        LABEL_KEYS, FEATURE_KEYS, totals, positive, alpha
    )
    validate_network(network)
    return network


def load_network(model):
    bayes = model["bayes"]
    return build_network(
        bayes["training_counts"],
        bayes["positive_counts"],
        float(bayes["alpha"]),
    )


def evaluate(rows: list[Row], network, tree, progress=None):
    if not rows:
        raise ValueError("评估集不能为空")
    bayes_matrix = [[0 for _ in LABEL_KEYS] for _ in LABEL_KEYS]
    tree_matrix = [[0 for _ in LABEL_KEYS] for _ in LABEL_KEYS]
    correct_bn = 0
    correct_tree = 0
    for index, row in enumerate(rows):
        evidence = row.binary_evidence()
        bayes_result = infer(network, "Disease", evidence)
        bayes_label = bayes_result["posterior"][0][0]
        tree_label = predict_tree(tree, row.decision_evidence())["label"]
        gold_index = LABEL_KEYS.index(row.label)
        bayes_matrix[gold_index][LABEL_KEYS.index(bayes_label)] += 1
        tree_matrix[gold_index][LABEL_KEYS.index(tree_label)] += 1
        correct_bn += bayes_label == row.label
        correct_tree += tree_label == row.label
        if progress and (index + 1) % 1000 == 0:
            progress(index + 1, len(rows))

    def summarize(matrix):
        per_label = {}
        for label in LABEL_KEYS:
            index = LABEL_KEYS.index(label)
            tp = matrix[index][index]
            actual = sum(matrix[index])
            predicted = sum(matrix[row][index] for row in range(len(LABEL_KEYS)))
            precision = tp / predicted if predicted else 0.0
            recall = tp / actual if actual else 0.0
            f1 = (
                2 * precision * recall / (precision + recall)
                if precision + recall
                else 0.0
            )
            per_label[label] = {
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "support": actual,
            }
        return per_label

    bayes_per_label = summarize(bayes_matrix)
    tree_per_label = summarize(tree_matrix)
    return {
        "rows": len(rows),
        "labels": list(LABEL_KEYS),
        "bayes_accuracy": correct_bn / len(rows),
        "bayes_macro_f1": sum(item["f1"] for item in bayes_per_label.values())
        / len(bayes_per_label),
        "tree_accuracy": correct_tree / len(rows),
        "tree_macro_f1": sum(item["f1"] for item in tree_per_label.values())
        / len(tree_per_label),
        "bayes_confusion_matrix": bayes_matrix,
        "tree_confusion_matrix": tree_matrix,
        "per_label_bayes": bayes_per_label,
        "per_label_tree": tree_per_label,
    }


def train_models(
    dataset: Dataset,
    *,
    alpha=1.0,
    max_depth=6,
    min_leaf=20,
    evaluate_test=True,
    test_limit=0,
    progress=None,
):
    if not dataset.train:
        raise ValueError("训练数据为空")
    totals, positive = count_training_data(
        dataset.train, FEATURE_KEYS, LABEL_KEYS
    )
    network = build_network(totals, positive, alpha)
    if progress:
        progress("tree")
    tree = build_tree(
        dataset.train,
        DECISION_FEATURES,
        max_depth=max_depth,
        min_leaf=min_leaf,
    )
    metrics = None
    if evaluate_test and dataset.test:
        rows = dataset.test[:test_limit] if test_limit else dataset.test
        if progress:
            progress("evaluate")
        metrics = evaluate(rows, network, tree, progress=progress)
    return {
        "version": MODEL_VERSION,
        "name": "DDXPlus 五类呼吸道疾病知识推理模型",
        "diseases": [
            {"key": key, "name_en": english, "name_zh": chinese}
            for key, english, chinese in DISEASES
        ],
        "features": [
            {"key": key, "name_zh": name, "type": kind}
            for key, name, kind in FEATURES
        ],
        "bayes": {
            "alpha": float(alpha),
            "training_counts": {label: int(totals[label]) for label in LABEL_KEYS},
            "positive_counts": positive,
        },
        "tree": {
            "max_depth": max_depth,
            "min_leaf": min_leaf,
            "root": tree,
            "size": tree_size(tree),
        },
        "training": {
            "rows": len(dataset.train),
            "source": dataset.source,
            "source_kind": dataset.source_kind,
            "notes": dataset.notes,
            "class_counts": dict(Counter(row.label for row in dataset.train)),
        },
        "metrics": metrics,
        "disclaimer": "仅用于教学，不构成医疗建议或临床诊断依据。",
    }


def save_model(model, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(model, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_model(path):
    path = Path(path)
    model = json.loads(path.read_text(encoding="utf-8"))
    if model.get("version") != MODEL_VERSION:
        raise ValueError("模型版本不兼容，请重新训练")
    for item in model["diseases"]:
        if item["key"] not in LABEL_NAMES:
            raise ValueError("模型包含未知疾病类别")
    return model


def normalize_evidence(evidence):
    normalized = {}
    for key, value in (evidence or {}).items():
        if key not in FEATURE_KEYS or value is None:
            continue
        numeric = int(value)
        if numeric not in (0, 1):
            raise ValueError(f"{key} 必须是 0、1 或未知")
        normalized[key] = numeric
    return normalized


def predict_case(model, evidence, age=None, sex=None):
    network = load_network(model)
    binary = normalize_evidence(evidence)
    bayes_result = infer(network, "Disease", binary)

    decision_evidence = dict(binary)
    if age is not None and str(age).strip() != "":
        decision_evidence["age"] = age_group(float(age))
    if sex in {"M", "F"}:
        decision_evidence["sex"] = sex
    tree_result = predict_tree(model["tree"]["root"], decision_evidence)

    return {
        "evidence": binary,
        "age": age,
        "sex": sex,
        "bayes": bayes_result,
        "tree": tree_result,
        "tree_size": model["tree"].get("size", tree_size(model["tree"]["root"])),
        "disclaimer": model.get("disclaimer"),
    }


def format_rules(model):
    output = []
    for item in tree_rules(model["tree"]["root"]):
        conditions = []
        for key, value in item["conditions"]:
            name = FEATURE_NAMES.get(key, {"age": "年龄段", "sex": "性别"}.get(key, key))
            if key in FEATURE_KEYS:
                shown = "是" if value == "1" else "否"
            elif key == "sex":
                shown = {"M": "男", "F": "女"}.get(value, value)
            else:
                shown = value
            conditions.append(f"{name}={shown}")
        output.append(
            {
                "rule": "IF " + (" AND ".join(conditions) or "TRUE")
                + f" THEN {LABEL_NAMES[item['label']]}",
                "n": item["n"],
                "confidence": item["confidence"],
            }
        )
    return output
