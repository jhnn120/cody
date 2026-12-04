from pathlib import Path

from kb_build.common import read_csv

CAUSES = ("검색", "추론", "계산", "프롬프트", "도구 정의")
COLUMNS = ["question_id", "split", "root_cause", "evidence_step", "explanation", "analyst"]


def read_rows(path):
    """편집기가 붙인 BOM을 허용한다."""
    header, rows = read_csv(path)
    header = [h.lstrip("﻿") for h in header]
    rows = [{k.lstrip("﻿"): (v or "").strip() for k, v in r.items()} for r in rows]
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise SystemExit(f"{Path(path).as_posix()}에 없는 열: {missing}")
    return rows
