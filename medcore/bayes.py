"""离散贝叶斯网络的 CPT 估计、因子运算与精确变量消元。"""

from __future__ import annotations

from collections import Counter, defaultdict
from functools import reduce

from .constants import FEATURE_KEYS
from .data import Row


def count_training_data(rows: list[Row], features=FEATURE_KEYS, labels=None):
    if not rows:
        raise ValueError("训练集不能为空")
    labels = tuple(labels or sorted({row.label for row in rows}))
    totals = Counter(row.label for row in rows)
    positive = Counter()
    for row in rows:
        for feature in features:
            if (row.mask >> FEATURE_KEYS.index(feature)) & 1:
                positive[row.label, feature] += 1
    return {label: totals[label] for label in labels}, {
        feature: {label: positive[label, feature] for label in labels}
        for feature in features
    }


def estimate_network_from_counts(
    labels,
    features,
    totals: dict[str, int],
    positive: dict[str, dict[str, int]],
    alpha: float = 1.0,
):
    """估计星形网络：Disease -> 每个二值证据。"""
    labels = tuple(labels)
    features = tuple(features)
    if not labels or not features or alpha <= 0:
        raise ValueError("类别、证据不能为空，平滑系数 alpha 必须大于 0")
    row_count = sum(int(totals.get(label, 0)) for label in labels)
    if row_count <= 0:
        raise ValueError("训练计数为空")

    prior = {
        (label,): (int(totals.get(label, 0)) + alpha)
        / (row_count + alpha * len(labels))
        for label in labels
    }
    network = {
        "Disease": {
            "parents": (),
            "domain": labels,
            "cpt": prior,
        }
    }
    for feature in features:
        cpt = {}
        for label in labels:
            count = int(totals.get(label, 0))
            yes = int(positive.get(feature, {}).get(label, 0))
            p_yes = (yes + alpha) / (count + 2 * alpha)
            cpt[label, 0] = 1.0 - p_yes
            cpt[label, 1] = p_yes
        network[feature] = {
            "parents": ("Disease",),
            "domain": (0, 1),
            "cpt": cpt,
        }
    return network


def estimate_network(rows: list[Row], features=FEATURE_KEYS, labels=None, alpha=1.0):
    labels = tuple(labels or sorted({row.label for row in rows}))
    totals, positive = count_training_data(rows, features, labels)
    return estimate_network_from_counts(labels, features, totals, positive, alpha)


def validate_network(network):
    done = set()
    for key, node in network.items():
        if not node["domain"] or len(set(node["domain"])) != len(node["domain"]):
            raise ValueError(f"{key} 的取值域为空或重复")
        if any(parent not in done for parent in node["parents"]):
            raise ValueError("网络节点必须按拓扑顺序保存，且不能有环")
        assignments = [{}]
        for parent in node["parents"]:
            assignments = [
                {**assignment, parent: value}
                for assignment in assignments
                for value in network[parent]["domain"]
            ]
        for assignment in assignments:
            total = 0.0
            for value in node["domain"]:
                cpt_key = tuple(assignment[parent] for parent in node["parents"]) + (value,)
                if cpt_key not in node["cpt"]:
                    raise ValueError(f"{key} 的 CPT 缺少 {cpt_key}")
                probability = node["cpt"][cpt_key]
                if not 0 <= probability <= 1:
                    raise ValueError(f"{key} 的 CPT 概率越界")
                total += probability
            if abs(total - 1.0) > 1e-9:
                raise ValueError(f"{key} 的 CPT 未归一化")
        done.add(key)
    return True


def restrict(scope, table, evidence):
    fixed = [(index, evidence[key]) for index, key in enumerate(scope) if key in evidence]
    remaining = [index for index, key in enumerate(scope) if key not in evidence]
    return tuple(scope[index] for index in remaining), {
        tuple(values[index] for index in remaining): probability
        for values, probability in table.items()
        if all(values[index] == value for index, value in fixed)
    }


def multiply(left, right):
    scope_a, table_a = left
    scope_b, table_b = right
    common = [(index, scope_b.index(key)) for index, key in enumerate(scope_a) if key in scope_b]
    extra = [index for index, key in enumerate(scope_b) if key not in scope_a]
    scope = scope_a + tuple(scope_b[index] for index in extra)
    table = {}
    for values_a, probability_a in table_a.items():
        for values_b, probability_b in table_b.items():
            if all(values_a[index] == values_b[position] for index, position in common):
                key = values_a + tuple(values_b[index] for index in extra)
                table[key] = probability_a * probability_b
    return scope, table


def sum_out(factor, variable):
    scope, table = factor
    index = scope.index(variable)
    result = defaultdict(float)
    for values, probability in table.items():
        result[values[:index] + values[index + 1 :]] += probability
    return scope[:index] + scope[index + 1 :], dict(result)


def infer(network, query="Disease", evidence=None, order=None):
    """限制证据，乘积因子，求和消元，最后归一化。"""
    evidence = dict(evidence or {})
    if query not in network:
        raise ValueError(f"查询变量不存在: {query}")
    if query in evidence:
        raise ValueError("查询变量不能同时作为证据")
    for key, value in evidence.items():
        if key not in network or value not in network[key]["domain"]:
            raise ValueError(f"非法证据: {key}={value}")

    hidden = [key for key in network if key != query and key not in evidence]
    order = list(hidden if order is None else order)
    if len(order) != len(hidden) or set(order) != set(hidden):
        raise ValueError("消元顺序必须恰好包含全部隐藏变量且不重复")

    factors = [
        restrict(node["parents"] + (key,), node["cpt"], evidence)
        for key, node in network.items()
    ]
    trace = []
    for variable in order:
        bucket = [factor for factor in factors if variable in factor[0]]
        product = reduce(multiply, bucket)
        reduced = sum_out(product, variable)
        trace.append(
            {
                "variable": variable,
                "input_scopes": [factor[0] for factor in bucket],
                "product_rows": len(product[1]),
                "result_scope": reduced[0],
                "result_rows": len(reduced[1]),
            }
        )
        factors = [factor for factor in factors if variable not in factor[0]]
        factors.append(reduced)

    _, final = reduce(multiply, factors)
    normalizer = sum(final.values())
    if normalizer <= 0:
        raise ValueError("证据的联合概率为零，后验无定义")
    posterior = [
        (value, final.get((value,), 0.0) / normalizer)
        for value in network[query]["domain"]
    ]
    posterior.sort(key=lambda item: -item[1])
    return {
        "posterior": posterior,
        "normalizer": normalizer,
        "trace": trace,
        "elimination_order": order,
    }
