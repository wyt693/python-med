"""读取课程 ddxplus.js 或官方 DDXPlus CSV，并转换为统一病例结构。"""

from __future__ import annotations

import ast
import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from .constants import FEATURE_KEYS, LABEL_KEYS, RAW_NAME_TO_KEY, age_group


@dataclass(frozen=True, slots=True)
class Row:
    label: str
    mask: int
    age: int
    sex: str
    patient_id: str = ""

    @property
    def age_group(self) -> str:
        return age_group(self.age)

    def binary_evidence(self) -> dict[str, int]:
        return {key: (self.mask >> bit) & 1 for bit, key in enumerate(FEATURE_KEYS)}

    def decision_evidence(self) -> dict[str, object]:
        evidence: dict[str, object] = self.binary_evidence()
        evidence["age"] = self.age_group
        evidence["sex"] = self.sex
        return evidence


@dataclass(slots=True)
class Dataset:
    train: list[Row]
    test: list[Row]
    source: str
    source_kind: str
    notes: str = ""


def _parse_js_payload(source_path: Path) -> dict:
    source = source_path.read_text(encoding="utf-8-sig")
    marker = "window.DDXPLUS ="
    start = source.find(marker)
    if start < 0:
        raise ValueError(f"{source_path} 中没有 window.DDXPLUS 数据")
    start += len(marker)
    end = source.rfind(";")
    if end <= start:
        raise ValueError("课程数据文件不是有效的 DDXPLUS JSON 包装")
    return json.loads(source[start:end].strip())


def load_course_js(path: str | Path) -> Dataset:
    path = Path(path)
    raw = _parse_js_payload(path)
    diseases = [item["k"] for item in raw["diseases"]]
    features = [item["k"] for item in raw["features"]]
    if features != list(FEATURE_KEYS):
        raise ValueError("课程数据中的证据顺序与本程序不一致")
    if diseases != list(LABEL_KEYS):
        raise ValueError("课程数据中的疾病顺序与本程序不一致")

    def decode(split: str) -> list[Row]:
        rows = []
        for index, (age, sex, label_index, mask) in enumerate(raw[split]):
            rows.append(
                Row(
                    label=diseases[int(label_index)],
                    mask=int(mask),
                    age=max(0, min(110, int(round(float(age))))),
                    sex="M" if int(sex) else "F",
                    patient_id=f"{split}-{index}",
                )
            )
        return rows

    return Dataset(
        train=decode("train"),
        test=decode("test"),
        source=str(path.resolve()),
        source_kind="course-js",
        notes="课程提供的 5 类、16 个二值证据的压缩子集。",
    )


def _parse_evidence_cell(text: str) -> set[str]:
    try:
        values = ast.literal_eval(text)
        if isinstance(values, (list, tuple, set)):
            return {str(value) for value in values}
    except (ValueError, SyntaxError):
        pass
    return set(re.findall(r"E_\d+(?:_@_V_\d+)?", text))


def _read_raw_csv(
    path: Path,
    split_name: str,
    limit_per_class: int = 0,
    progress: Callable[[int, int], None] | None = None,
) -> list[Row]:
    rows: list[Row] = []
    per_class: dict[str, int] = {}
    scanned = 0
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"AGE", "SEX", "PATHOLOGY", "EVIDENCES"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"{path} 缺少必要列: {sorted(required)}")
        for patient_index, item in enumerate(reader):
            scanned += 1
            raw_label = item["PATHOLOGY"]
            label = RAW_NAME_TO_KEY.get(raw_label)
            if label is None:
                continue
            if limit_per_class and per_class.get(label, 0) >= limit_per_class:
                continue
            evidence = _parse_evidence_cell(item["EVIDENCES"])
            mask = 0
            for bit, key in enumerate(FEATURE_KEYS):
                if key in evidence:
                    mask |= 1 << bit
            age = max(0, min(110, int(round(float(item["AGE"])))))
            sex = "M" if item["SEX"].strip().upper().startswith("M") else "F"
            rows.append(
                Row(
                    label=label,
                    mask=mask,
                    age=age,
                    sex=sex,
                    patient_id=f"{split_name}-{patient_index}",
                )
            )
            per_class[label] = per_class.get(label, 0) + 1
            if progress and scanned % 100000 == 0:
                progress(scanned, len(rows))
    if progress:
        progress(scanned, len(rows))
    return rows


def load_raw_csv(
    folder: str | Path,
    limit_per_class: int = 0,
    progress: Callable[[int, int], None] | None = None,
) -> Dataset:
    folder = Path(folder)
    train_path = folder / "train.csv"
    test_path = folder / "test.csv"
    if not train_path.exists() or not test_path.exists():
        raise FileNotFoundError(
            f"{folder} 中必须同时存在 train.csv 和 test.csv"
        )
    train = _read_raw_csv(train_path, "raw-train", limit_per_class, progress)
    test = _read_raw_csv(test_path, "raw-test", limit_per_class, progress)
    return Dataset(
        train=train,
        test=test,
        source=str(folder.resolve()),
        source_kind="raw-csv",
        notes=(
            "从官方 DDXPlus train.csv/test.csv 流式筛选课程五类疾病；"
            "只使用课程约定的 16 个精确二值证据代码。"
        ),
    )


def load_dataset(
    source: str | Path,
    limit_per_class: int = 0,
    progress: Callable[[int, int], None] | None = None,
) -> Dataset:
    path = Path(source)
    if path.is_dir():
        return load_raw_csv(path, limit_per_class, progress)
    if path.suffix.lower() in {".js", ".json"}:
        return load_course_js(path)
    raise ValueError(f"无法识别数据源: {path}")


def select_examples(rows: Iterable[Row], per_disease: int = 3) -> list[dict]:
    """为 GUI 选取少量带金标准的演示病例。"""
    selected: list[Row] = []
    counts: dict[str, int] = {}
    for row in rows:
        if counts.get(row.label, 0) >= per_disease:
            continue
        selected.append(row)
        counts[row.label] = counts.get(row.label, 0) + 1
        if all(counts.get(label, 0) >= per_disease for label in LABEL_KEYS):
            break
    return [
        {
            "id": row.patient_id,
            "gold": row.label,
            "age": row.age,
            "sex": row.sex,
            "evidence": row.binary_evidence(),
        }
        for row in selected
    ]
