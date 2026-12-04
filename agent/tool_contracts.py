"""도구 3개의 입력 타입, 출력 타입, 오류 코드."""
from typing import Any, TypedDict


# --- search_docs ------------------------------------------------------------
class SearchDocsInput(TypedDict):
    query: str
    k: int


class SearchHit(TypedDict):
    chunk_id: str
    score: float
    text: str


SEARCH_DOCS_ERRORS = ("EMPTY_QUERY",)


# --- query_table ------------------------------------------------------------
class QueryTableInput(TypedDict):
    filters: dict[str, Any]  # {열 이름: 값 또는 값 목록}
    columns: list[str]


class TableRow(TypedDict, total=False):
    row_id: str  # 그 밖의 키는 요청한 열


QUERY_TABLE_ERRORS = ("UNKNOWN_COLUMN", "NO_ROWS")


# --- calculate --------------------------------------------------------------
class CalculateInput(TypedDict):
    op: str  # sum, mean, diff, ratio, pct_change
    values: list[float]


class CalculateOutput(TypedDict):
    value: float
    op: str
    inputs: list[float]


CALCULATE_ERRORS = ("UNKNOWN_OP", "DIVIDE_BY_ZERO", "BAD_VALUES")

# 명세에 없는 도구를 요청한 경우
UNKNOWN_TOOL = "UNKNOWN_TOOL"


def _tool(name, description, properties, required):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": required}}}


SEARCH_DOCS_SPEC = _tool(
    "search_docs", "정책 문서에서 질문과 관련된 부분을 찾는다.",
    {"query": {"type": "string", "description": "검색어"}}, ["query"])

QUERY_TABLE_SPEC = _tool(
    "query_table",
    "지표 표에서 조건에 맞는 행을 조회한다. 결과는 최대 30행이므로 아는 조건"
    "(product, region, loan_year, semester, interest_rate)을 모두 filters에 넣는다.",
    {"filters": {"type": "object", "description":
                 "{열 이름: 값} 형식의 조건. loan_year, semester, interest_rate는 단위 없는 숫자. "
                 "예: {\"loan_year\": 2017, \"semester\": 2}"},
     "columns": {"type": "array", "items": {"type": "string"}, "description": "가져올 열 이름"}},
    ["filters", "columns"])

CALCULATE_SPEC = _tool(
    "calculate",
    "계산한다. diff=첫째-둘째, ratio=첫째/둘째, pct_change=(둘째-첫째)/첫째*100.",
    {"op": {"type": "string", "enum": ["sum", "mean", "diff", "ratio", "pct_change"]},
     "values": {"type": "array", "items": {"type": "number"}}},
    ["op", "values"])

ANSWER_SPEC = _tool(
    "answer", "최종 답을 제출한다.",
    {"final_value": {"type": "string", "description": "답의 핵심 값만. 단위와 쉼표 없이. 답할 수 없으면 빈 문자열"},
     "answer_text": {"type": "string", "description": "한두 문장 설명"},
     "citations": {"type": "array", "items": {"type": "string"},
                   "description": "근거로 쓴 chunk_id 또는 row_id"},
     "abstained": {"type": "boolean", "description": "자료에 근거가 없어 답하지 않으면 true"}},
    ["final_value", "answer_text", "citations", "abstained"])
