"""课程实验使用的疾病、证据与中文显示名称。"""

FEATURES = (
    ("E_181", "鼻塞/流涕", "symptom"),
    ("E_97", "咽痛", "symptom"),
    ("E_201", "咳嗽", "symptom"),
    ("E_77", "咳痰", "symptom"),
    ("E_66", "呼吸困难", "symptom"),
    ("E_94", "寒战", "symptom"),
    ("E_50", "多汗", "symptom"),
    ("E_144", "肌肉酸痛", "symptom"),
    ("E_161", "食欲下降", "symptom"),
    ("E_88", "乏力", "symptom"),
    ("E_219", "夜间加重", "symptom"),
    ("E_214", "哮鸣", "symptom"),
    ("E_79", "吸烟", "risk"),
    ("E_123", "COPD 史", "risk"),
    ("E_222", "二手烟", "risk"),
    ("E_41", "接触史", "risk"),
)

DISEASES = (
    ("urti", "URTI", "上呼吸道感染"),
    ("bron", "Bronchitis", "支气管炎"),
    ("pneu", "Pneumonia", "肺炎"),
    ("flu", "Influenza", "流感"),
    ("sinu", "Allergic sinusitis", "过敏性鼻窦炎"),
)

FEATURE_KEYS = tuple(item[0] for item in FEATURES)
FEATURE_NAMES = {item[0]: item[1] for item in FEATURES}
FEATURE_TYPES = {item[0]: item[2] for item in FEATURES}
LABEL_KEYS = tuple(item[0] for item in DISEASES)
LABEL_NAMES = {item[0]: item[2] for item in DISEASES}
RAW_NAME_TO_KEY = {item[1]: item[0] for item in DISEASES}
AGE_GROUPS = ("<18", "18-39", "40-64", "65+")


def age_group(age):
    """把连续年龄转成 ID3 使用的四个离散区间。"""
    if age is None:
        return None
    age = float(age)
    if age < 18:
        return "<18"
    if age < 40:
        return "18-39"
    if age < 65:
        return "40-64"
    return "65+"


def feature_value(evidence, key):
    return evidence.get(key)


def value_label(key, value):
    if value is None:
        return "不知道"
    if key in FEATURE_KEYS:
        return "是" if str(value) == "1" else "否"
    if key == "sex":
        return {"M": "男", "F": "女"}.get(str(value), "未知")
    if key == "age":
        return str(value)
    return str(value)
