"""평가셋 공통 함수."""
import math

SPLIT_COUNTS = {"dev": 8, "eval": 4, "dry_run": 1}
QTYPES = ("document_fact", "table_lookup", "table_calc", "doc_plus_calc", "no_evidence")
CALC_QTYPES = ("table_calc", "doc_plus_calc")
OPS = ("sum", "mean", "diff", "ratio", "pct_change")


def compute(op, values):
    if op == "sum":
        return sum(values)
    if op == "mean":
        return sum(values) / len(values)
    if len(values) != 2:
        raise ValueError(f"{op}는 값이 2개여야 함")
    a, b = values
    if op == "diff":
        return a - b
    if op == "ratio":
        return a / b
    if op == "pct_change":
        return (b - a) / a * 100
    raise ValueError(f"알 수 없는 op: {op}")


def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def close(actual, expected, tol):
    if expected == 0:
        return abs(actual) <= 0.01
    return abs(actual - expected) <= tol * abs(expected)
