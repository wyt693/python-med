"""Python 标准库 Tkinter 交互诊断界面。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from medcore.constants import FEATURES, LABEL_NAMES
from medcore.data import load_dataset, select_examples
from medcore.model import load_model, predict_case, train_models

ROOT = Path(__file__).resolve().parent
DEFAULT_MODEL = ROOT / "models" / "diagnosis_model.json"
DEFAULT_EXAMPLES = ROOT / "models" / "examples.json"
COURSE_JS = ROOT / "data" / "ddxplus.js"


def ensure_model(model_path: Path):
    if model_path.exists():
        return load_model(model_path)
    if not COURSE_JS.exists():
        raise FileNotFoundError(
            "未找到已训练模型，也没有课程 data/ddxplus.js 可用于快速训练"
        )
    dataset = load_dataset(COURSE_JS)
    model = train_models(
        dataset,
        alpha=1.0,
        max_depth=4,
        min_leaf=8,
        evaluate_test=True,
    )
    return model


def ensure_examples(model):
    if DEFAULT_EXAMPLES.exists():
        return json.loads(DEFAULT_EXAMPLES.read_text(encoding="utf-8"))
    if not COURSE_JS.exists():
        return []
    return select_examples(load_dataset(COURSE_JS).test)


class DiagnosisApp(tk.Tk):
    def __init__(self, model_path: Path):
        super().__init__()
        self.title("DDXPlus 疾病知识推理系统")
        self.geometry("1240x800")
        self.minsize(1040, 700)
        self.model = ensure_model(model_path)
        self.examples = ensure_examples(self.model)
        self.feature_vars = {}
        self.age_var = tk.StringVar(value="40")
        self.sex_var = tk.StringVar(value="未知")
        self.sample_var = tk.StringVar()
        self._build_style()
        self._build_ui()

    def _build_style(self):
        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 20, "bold"))
        style.configure("Sub.TLabel", foreground="#5f6368")
        style.configure("Input.TLabelframe.Label", font=("Microsoft YaHei UI", 11, "bold"))
        style.configure("Result.Treeview", rowheight=26)

    def _build_ui(self):
        header = ttk.Frame(self, padding=(18, 14, 18, 8))
        header.pack(fill="x")
        ttk.Label(header, text="疾病知识推理系统", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="贝叶斯网络给出后验概率；ID3 决策树给出可追溯的判定路径。",
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(4, 0))

        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=16, pady=(4, 10))
        left = ttk.Frame(body)
        right = ttk.Frame(body)
        body.add(left, weight=3)
        body.add(right, weight=4)
        self._build_inputs(left)
        self._build_results(right)

    def _build_inputs(self, parent):
        case_box = ttk.LabelFrame(parent, text="病例与人口学信息", padding=10)
        case_box.pack(fill="x", pady=(0, 8))

        sample_names = [
            f"{item['id']} · {LABEL_NAMES.get(item['gold'], item['gold'])}"
            for item in self.examples
        ]
        self.sample_combo = ttk.Combobox(
            case_box,
            textvariable=self.sample_var,
            values=sample_names,
            state="readonly",
            width=32,
        )
        self.sample_combo.grid(row=0, column=0, columnspan=3, sticky="ew", padx=(0, 6))
        ttk.Button(case_box, text="载入示例", command=self.load_sample).grid(
            row=0, column=3, padx=(0, 6)
        )
        ttk.Button(case_box, text="清空", command=self.clear_inputs).grid(
            row=0, column=4
        )
        ttk.Label(case_box, text="年龄").grid(row=1, column=0, sticky="w", pady=(10, 0))
        ttk.Entry(case_box, textvariable=self.age_var, width=8).grid(
            row=1, column=1, sticky="w", pady=(10, 0)
        )
        ttk.Label(case_box, text="性别").grid(
            row=1, column=2, sticky="e", padx=(10, 5), pady=(10, 0)
        )
        ttk.Combobox(
            case_box,
            textvariable=self.sex_var,
            values=("未知", "男", "女"),
            state="readonly",
            width=8,
        ).grid(row=1, column=3, sticky="w", pady=(10, 0))
        case_box.columnconfigure(0, weight=1)
        case_box.columnconfigure(1, weight=1)

        evidence_box = ttk.LabelFrame(parent, text="症状与风险因素", padding=10)
        evidence_box.pack(fill="both", expand=True)
        ttk.Label(
            evidence_box,
            text="“不知道”表示未观测，不会被偷偷当成阴性。",
            style="Sub.TLabel",
        ).grid(row=0, column=0, columnspan=8, sticky="w", pady=(0, 7))
        for index, (key, name, kind) in enumerate(FEATURES):
            row = 1 + index // 2
            column = (index % 2) * 4
            prefix = "风险" if kind == "risk" else "症状"
            ttk.Label(evidence_box, text=f"{prefix} · {name}").grid(
                row=row, column=column, sticky="w", padx=(0, 6), pady=4
            )
            variable = tk.StringVar(value="不知道")
            self.feature_vars[key] = variable
            ttk.Combobox(
                evidence_box,
                textvariable=variable,
                values=("不知道", "是", "否"),
                state="readonly",
                width=8,
            ).grid(row=row, column=column + 1, sticky="ew", padx=(0, 18), pady=4)
        evidence_box.columnconfigure(1, weight=1)
        evidence_box.columnconfigure(5, weight=1)

        button_row = ttk.Frame(parent)
        button_row.pack(fill="x", pady=(9, 0))
        ttk.Button(
            button_row,
            text="生成诊断与解释",
            command=self.diagnose,
        ).pack(side="left")
        ttk.Button(
            button_row,
            text="仅将阳性作为证据",
            command=self.positive_only,
        ).pack(side="left", padx=8)

    def _build_results(self, parent):
        stats = ttk.LabelFrame(parent, text="模型摘要", padding=9)
        stats.pack(fill="x", pady=(0, 8))
        training = self.model["training"]
        size = self.model["tree"]["size"]
        text = (
            f"训练样本 {training['rows']:,} · 贝叶斯 17 节点 · "
            f"决策树 {size['nodes']} 节点 / {size['leaves']} 叶"
        )
        if self.model.get("metrics"):
            metrics = self.model["metrics"]
            text += (
                f"\n测试准确率：贝叶斯 {metrics['bayes_accuracy']:.2%}，"
                f"决策树 {metrics['tree_accuracy']:.2%}"
            )
        ttk.Label(stats, text=text).pack(anchor="w")

        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True)

        bayes_tab = ttk.Frame(self.notebook, padding=8)
        tree_tab = ttk.Frame(self.notebook, padding=8)
        compare_tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(bayes_tab, text="贝叶斯网络")
        self.notebook.add(tree_tab, text="决策树路径")
        self.notebook.add(compare_tab, text="结果对照")

        self.posterior_tree = ttk.Treeview(
            bayes_tab,
            columns=("disease", "probability", "support"),
            show="headings",
            style="Result.Treeview",
        )
        self.posterior_tree.heading("disease", text="疾病")
        self.posterior_tree.heading("probability", text="后验概率")
        self.posterior_tree.heading("support", text="训练计数")
        self.posterior_tree.column("disease", width=150)
        self.posterior_tree.column("probability", width=100, anchor="center")
        self.posterior_tree.column("support", width=90, anchor="center")
        self.posterior_tree.pack(fill="x")
        ttk.Label(
            bayes_tab,
            text="变量消元记录",
            font=("Microsoft YaHei UI", 10, "bold"),
        ).pack(anchor="w", pady=(10, 4))
        self.bayes_text = tk.Text(bayes_tab, height=12, wrap="word", relief="solid", borderwidth=1)
        self.bayes_text.pack(fill="both", expand=True)

        self.tree_text = tk.Text(tree_tab, wrap="word", relief="solid", borderwidth=1)
        self.tree_text.pack(fill="both", expand=True)
        self.compare_text = tk.Text(compare_tab, wrap="word", relief="solid", borderwidth=1)
        self.compare_text.pack(fill="both", expand=True)

    def _read_inputs(self):
        evidence = {}
        for key, variable in self.feature_vars.items():
            value = variable.get()
            if value == "是":
                evidence[key] = 1
            elif value == "否":
                evidence[key] = 0
        age_text = self.age_var.get().strip()
        age = None
        if age_text:
            age = float(age_text)
            if not 0 <= age <= 110:
                raise ValueError("年龄应在 0 到 110 之间")
        sex = {"男": "M", "女": "F"}.get(self.sex_var.get())
        return evidence, age, sex

    def diagnose(self):
        try:
            evidence, age, sex = self._read_inputs()
            result = predict_case(self.model, evidence, age=age, sex=sex)
            self._render_result(result)
        except (ValueError, TypeError) as error:
            messagebox.showerror("输入错误", str(error))

    def _render_result(self, result):
        for item in self.posterior_tree.get_children():
            self.posterior_tree.delete(item)
        for label, probability in result["bayes"]["posterior"]:
            bar = "█" * max(1, round(probability * 24))
            self.posterior_tree.insert(
                "",
                "end",
                values=(LABEL_NAMES[label], f"{probability:.2%} {bar}", self.model["bayes"]["training_counts"][label]),
            )

        self.bayes_text.delete("1.0", "end")
        self.bayes_text.insert(
            "end",
            f"已观测 {len(result['evidence'])}/16 项二元证据；"
            f"P(证据) = {result['bayes']['normalizer']:.6g}。\n\n",
        )
        for index, step in enumerate(result["bayes"]["trace"], 1):
            self.bayes_text.insert(
                "end",
                f"{index:02d}. 消去 {step['variable']}："
                f"{step['product_rows']} 行因子 -> {step['result_rows']} 行\n",
            )
        self.bayes_text.insert(
            "end",
            "\n未知证据被精确求和消去；“不知道”不是“没有症状”。",
        )

        self.tree_text.delete("1.0", "end")
        tree = result["tree"]
        self.tree_text.insert(
            "end",
            f"分类结果：{LABEL_NAMES[tree['label']]}\n"
            f"叶节点训练样本：{tree['n']} · 叶内多数类比例：{tree['confidence']:.2%}\n"
            f"未知值回退：{'是' if tree['fallback'] else '否'}\n\n判定路径\n",
        )
        if not tree["path"]:
            self.tree_text.insert("end", "根节点直接给出分类。\n")
        for index, step in enumerate(tree["path"], 1):
            key = step["feature"]
            value = step["value"]
            name = next(
                (item[1] for item in FEATURES if item[0] == key),
                {"age": "年龄段", "sex": "性别"}.get(key, key),
            )
            if key in self.feature_vars:
                shown = "是" if str(value) == "1" else ("否" if value is not None else "不知道")
            elif key == "sex":
                shown = {"M": "男", "F": "女"}.get(value, "未知")
            else:
                shown = "不知道" if value is None else value
            self.tree_text.insert(
                "end",
                f"{index}. {name} = {shown}"
                f"{'（无可走分支，回退）' if step['fallback'] else ''}\n",
            )
        self.tree_text.insert(
            "end",
            "\n叶内多数类比例是训练频率，不是临床确诊概率。",
        )

        self.compare_text.delete("1.0", "end")
        bayes_label, bayes_probability = result["bayes"]["posterior"][0]
        self.compare_text.insert(
            "end",
            "同一份输入的两类表达\n\n"
            f"贝叶斯网络：{LABEL_NAMES[bayes_label]}，后验 {bayes_probability:.2%}\n"
            f"决策树：{LABEL_NAMES[tree['label']]}，{len(tree['path'])} 个路径条件\n\n"
            "贝叶斯网络使用 16 个二值证据和疾病先验，通过 CPT 与变量消元得到条件概率。\n"
            "决策树额外使用年龄分组和性别，通过信息增益逐层选择规则；"
            "遇到未观测特征时停在当前节点并回退多数类。\n\n"
            "两个模型采用不同特征集合和假设，结论不需要一致。",
        )
        self.notebook.select(0)

    def load_sample(self):
        selection = self.sample_var.get()
        if not selection:
            return
        sample_id = selection.split(" · ", 1)[0]
        sample = next(item for item in self.examples if item["id"] == sample_id)
        for key, variable in self.feature_vars.items():
            variable.set("是" if sample["evidence"].get(key) == 1 else "否")
        self.age_var.set(str(sample["age"]))
        self.sex_var.set({"M": "男", "F": "女"}.get(sample["sex"], "未知"))
        self.diagnose()

    def clear_inputs(self):
        for variable in self.feature_vars.values():
            variable.set("不知道")
        self.age_var.set("40")
        self.sex_var.set("未知")
        self.sample_var.set("")

    def positive_only(self):
        for key, variable in self.feature_vars.items():
            if variable.get() == "否":
                variable.set("不知道")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=str(DEFAULT_MODEL))
    args = parser.parse_args()
    app = DiagnosisApp(Path(args.model))
    app.mainloop()


if __name__ == "__main__":
    main()
