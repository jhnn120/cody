"""도구 구현. 오류가 나도 예외를 올리지 않고 {"error": 코드}를 돌려준다."""
import json
import math
import re
from pathlib import Path

import joblib

from kb_build.common import read_csv, read_jsonl


def _number(value):
    """'2학기', '2019년', '2.5%'처럼 단위가 붙은 값도 숫자로 읽는다."""
    if isinstance(value, str):
        value = re.sub(r"(학기|년|%)\s*$", "", value.strip())
    return float(value)


class Tools:
    def __init__(self, kb_dir, k, max_rows):
        kb = Path(kb_dir)
        self.k, self.max_rows = k, max_rows
        self.chunks = {c["chunk_id"]: c for c in read_jsonl(kb / "chunks.jsonl")}
        index = joblib.load(kb / "index" / "tfidf.joblib")
        self.vectorizer, self.matrix = index["vectorizer"], index["matrix"]
        self.chunk_ids = index["chunk_ids"]
        self.columns, self.rows = read_csv(kb / "policy_table.csv")
        schema = json.loads((kb / "table_schema.json").read_text(encoding="utf-8"))["columns"]
        self.types = {c["name"]: c["type"] for c in schema}
        self.schema = schema

    def search_docs(self, query=None, k=None):
        if not isinstance(query, str) or not query.strip():
            return {"error": "EMPTY_QUERY"}
        k = k or self.k
        # TF-IDF 벡터는 L2 정규화되어 있어 내적이 코사인 유사도
        scores = (self.matrix @ self.vectorizer.transform([query]).T).toarray().ravel()
        order = sorted(range(len(scores)), key=lambda i: (-scores[i], self.chunk_ids[i]))[:k]
        return {"hits": [{"chunk_id": self.chunk_ids[i], "score": round(float(scores[i]), 4),
                          "text": self.chunks[self.chunk_ids[i]]["text"]} for i in order]}

    def _convert(self, column, value):
        if self.types.get(column) in ("integer", "number"):
            number = float(value)
            return int(number) if number.is_integer() else number
        return value

    def _matches(self, row, column, wanted):
        values = wanted if isinstance(wanted, list) else [wanted]
        if self.types.get(column) in ("integer", "number"):
            for v in values:
                try:
                    if float(row[column]) == _number(v):
                        return True
                except (TypeError, ValueError):
                    pass
            return False
        return row[column] in [str(v).strip() for v in values]

    def query_table(self, filters=None, columns=None):
        try:
            filters = json.loads(filters) if isinstance(filters, str) else (filters or {})
            columns = json.loads(columns) if isinstance(columns, str) else (columns or [])
        except json.JSONDecodeError:
            return {"error": "UNKNOWN_COLUMN"}
        if not isinstance(filters, dict) or not isinstance(columns, list):
            return {"error": "UNKNOWN_COLUMN"}
        unknown = [c for c in list(filters) + columns if c not in self.columns]
        if unknown:
            return {"error": "UNKNOWN_COLUMN", "unknown": [str(c) for c in unknown]}
        found = [r for r in self.rows
                 if all(self._matches(r, c, v) for c, v in filters.items())]
        if not found:
            return {"error": "NO_ROWS"}
        wanted = [c for c in columns if c != "row_id"]
        rows = [{"row_id": r["row_id"], **{c: self._convert(c, r[c]) for c in wanted}}
                for r in found[:self.max_rows]]
        out = {"rows": rows, "total": len(found)}
        if len(found) > len(rows):
            out["note"] = (f"{len(found)}행 중 {len(rows)}행만 표시함. 필요한 행이 없으면 "
                           "loan_year, semester 등 조건을 filters에 추가해 다시 조회한다.")
        return out

    def calculate(self, op=None, values=None):
        if op not in ("sum", "mean", "diff", "ratio", "pct_change"):
            return {"error": "UNKNOWN_OP"}
        if not isinstance(values, list) or not values or any(
                isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                for v in values):
            return {"error": "BAD_VALUES"}
        if op in ("diff", "ratio", "pct_change") and len(values) != 2:
            return {"error": "BAD_VALUES"}
        if (op == "ratio" and values[1] == 0) or (op == "pct_change" and values[0] == 0):
            return {"error": "DIVIDE_BY_ZERO"}
        if op == "sum":
            value = sum(values)
        elif op == "mean":
            value = sum(values) / len(values)
        elif op == "diff":
            value = values[0] - values[1]
        elif op == "ratio":
            value = values[0] / values[1]
        else:
            value = (values[1] - values[0]) / values[0] * 100
        return {"value": value, "op": op, "inputs": values}
