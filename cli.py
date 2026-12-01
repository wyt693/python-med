"""DDXPlus 疾病诊断系统的命令行入口。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from medcore.constants import FEATURE_KEYS, FEATURE_NAMES, LABEL_NAMES
from medcore.data import load_dataset, select_examples
from medcore.model import (
    load_model,
    predict_case,
    save_model,
    train_models,
)

ROOT = Path(__file__).resolve().parent
DEFAULT_JS = ROOT / "data" / "ddxplus.js"
DEFAULT_MODEL = ROOT / "models" / "diagnosis_model.json"
DEFAULT_EXAMPLES = ROOT / "models" / "examples.json"


def progress_load(scanned, kept):
    print(f"\r已扫描 {scanned:,} 条，保留 {kept:,} 条", end="", file=sys.stderr)


def parse_evidence(values):
    evidence = {}
    for item in values or []:
        if "=" not in item:
            raise ValueError(f"证据格式应为 KEY=0/1: {item}")
        key, value = item.split("=", 1)
        key = key.strip()
        if key not in FEATURE_KEYS:
            raise ValueError(f"未知证据代码: {key}")
        value = value.strip()
        if value not in {"0", "1"}:
            raise ValueError(f"{key} 的值必须是 0 或 1")
        evidence[key] = int(value)
    return evidence


def command_train(args):
    source = Path(args.data) if args.data else DEFAULT_JS
    print(f"读取数据: {source}", file=sys.stderr)
    dataset = load_dataset(
        source,
        limit_per_class=args.limit_per_class,
        progress=progress_load if source.is_dir() else None,
    )
    print(
        f"\n训练 {len(dataset.train):,} 条，评估 {len(dataset.test):,} 条",
        file=sys.stderr,
    )

    def training_progress(*args):
        if len(args) == 1 and args[0] == "tree":
            print("正在训练 ID3 决策树...", file=sys.stderr)
        elif len(args) == 1 and args[0] == "evaluate":
            print("正在评估两种模型...", file=sys.stderr)
        elif len(args) == 2:
            current, total = args
            print(f"\r评估 {current:,}/{total:,}", end="", file=sys.stderr)

    max_depth = args.max_depth
    if max_depth is None:
        max_depth = 4 if dataset.source_kind == "course-js" else 6
    min_leaf = args.min_leaf
    if min_leaf is None:
        min_leaf = 8 if dataset.source_kind == "course-js" else 20
    model = train_models(
        dataset,
        alpha=args.alpha,
        max_depth=max_depth,
        min_leaf=min_leaf,
        evaluate_test=not args.no_evaluate,
        test_limit=args.test_limit,
        progress=training_progress,
    )
    output = Path(args.output)
    save_model(model, output)
    examples_output = (
        Path(args.examples_output)
        if args.examples_output
        else output.parent / "examples.json"
    )
    examples_output.write_text(
        json.dumps(select_examples(dataset.test), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"模型已保存: {output}")
    size = model["tree"]["size"]
    print(
        f"决策树: {size['nodes']} 节点 / {size['leaves']} 叶 / 深度 {size['depth']}"
    )
    if model["metrics"]:
        print("", file=sys.stderr)
        metrics = model["metrics"]
        print(f"贝叶斯测试准确率: {metrics['bayes_accuracy']:.2%}")
        print(f"决策树测试准确率: {metrics['tree_accuracy']:.2%}")


def load_example(case_id):
    examples = json.loads(DEFAULT_EXAMPLES.read_text(encoding="utf-8"))
    for item in examples:
        if item["id"] == case_id:
            return item
    raise ValueError(f"找不到示例病例: {case_id}")


def print_result(result):
    diseases = list(LABEL_NAMES.items())
    names = dict(diseases)
    print("\n贝叶斯网络后验")
    for label, probability in result["bayes"]["posterior"]:
        bar = "█" * max(1, round(probability * 30))
        print(f"  {names[label]:<8} {probability:7.2%}  {bar}")
    print("\n决策树预测")
    tree = result["tree"]
    print(f"  {names[tree['label']]}  (叶节点样本 {tree['n']}，置信度 {tree['confidence']:.2%})")
    if tree["path"]:
        print("  判定路径")
        for step in tree["path"]:
            key = step["feature"]
            name = FEATURE_NAMES.get(key, {"age": "年龄段", "sex": "性别"}.get(key, key))
            value = step["value"]
            if key in FEATURE_KEYS:
                shown = "是" if str(value) == "1" else ("否" if value is not None else "不知道")
            elif key == "sex":
                shown = {"M": "男", "F": "女"}.get(value, "未知")
            else:
                shown = "未知" if value is None else value
            suffix = " -> 回退" if step["fallback"] else ""
            print(f"    {name} = {shown}{suffix}")
    print("\n仅用于教学，不构成医疗建议或临床诊断依据。")


def command_predict(args):
    model = load_model(args.model)
    if args.case_id:
        case = load_example(args.case_id)
        evidence = case["evidence"]
        age = case["age"]
        sex = case["sex"]
        if args.gold:
            print(
                f"示例 {case['id']} 的金标准: {LABEL_NAMES.get(case['gold'], case['gold'])}"
            )
    else:
        evidence = parse_evidence(args.evidence)
        age = args.age
        sex = args.sex
    result = predict_case(model, evidence, age=age, sex=sex)
    if args.json:
        payload = {
            "input": {"evidence": evidence, "age": age, "sex": sex},
            "bayes_posterior": [
                {"disease": label, "name": LABEL_NAMES[label], "probability": p}
                for label, p in result["bayes"]["posterior"]
            ],
            "tree": result["tree"],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print_result(result)


def command_rules(args):
    from medcore.model import format_rules

    model = load_model(args.model)
    for item in format_rules(model):
        print(f"{item['rule']}  [n={item['n']}, {item['confidence']:.2%}]")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    train_parser = subparsers.add_parser("train", help="训练并保存模型")
    train_parser.add_argument("--data", help="ddxplus.js 文件或包含 train.csv/test.csv 的文件夹")
    train_parser.add_argument("--output", default=str(DEFAULT_MODEL))
    train_parser.add_argument("--alpha", type=float, default=1.0)
    train_parser.add_argument(
        "--max-depth",
        type=int,
        help="默认课程子集为 4，完整原始数据为 6",
    )
    train_parser.add_argument(
        "--min-leaf",
        type=int,
        help="默认课程子集为 8，完整原始数据为 20",
    )
    train_parser.add_argument("--examples-output")
    train_parser.add_argument("--limit-per-class", type=int, default=0)
    train_parser.add_argument("--test-limit", type=int, default=0)
    train_parser.add_argument("--no-evaluate", action="store_true")
    train_parser.set_defaults(func=command_train)

    predict_parser = subparsers.add_parser("predict", help="诊断一个病例")
    predict_parser.add_argument("--model", default=str(DEFAULT_MODEL))
    predict_parser.add_argument("--case-id", help="使用 models/examples.json 中的示例")
    predict_parser.add_argument(
        "--evidence", nargs="*", help="证据，例如 E_201=1 E_79=0；省略表示未知"
    )
    predict_parser.add_argument("--age", type=int)
    predict_parser.add_argument("--sex", choices=("M", "F"))
    predict_parser.add_argument("--gold", action="store_true", help="显示示例金标准")
    predict_parser.add_argument("--json", action="store_true")
    predict_parser.set_defaults(func=command_predict)

    rules_parser = subparsers.add_parser("rules", help="导出决策树 IF-THEN 规则")
    rules_parser.add_argument("--model", default=str(DEFAULT_MODEL))
    rules_parser.set_defaults(func=command_rules)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except (OSError, ValueError, FileNotFoundError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
