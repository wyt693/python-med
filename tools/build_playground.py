"""把已训练模型与示例病例内嵌到单文件离线 playground.html。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="models/diagnosis_model.json")
    parser.add_argument("--examples", default="models/examples.json")
    parser.add_argument("--template", default="tools/playground_template.html")
    parser.add_argument("--output", default="playground.html")
    args = parser.parse_args()

    model = json.loads((ROOT / args.model).read_text(encoding="utf-8"))
    examples = json.loads((ROOT / args.examples).read_text(encoding="utf-8"))
    template = (ROOT / args.template).read_text(encoding="utf-8")
    html = (
        template.replace("__MODEL_DATA__", json.dumps(model, ensure_ascii=False))
        .replace("__EXAMPLES_DATA__", json.dumps(examples, ensure_ascii=False))
    )
    output = ROOT / args.output
    output.write_text(html, encoding="utf-8")
    print(f"Playground 已生成: {output}")
    print(f"大小: {output.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
