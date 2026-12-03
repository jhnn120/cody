import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

from .common import (SOURCE_FIELDS, hashed_files, load_config, read_csv, read_jsonl,
                     sha256, write_text)


def is_number(value):
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def duplicates(values):
    return [v for v, n in Counter(values).items() if n > 1]


def load(reader, path, default):
    try:
        return reader(path), None
    except Exception as e:  # 검증 도구는 읽기 실패도 결과로 보고한다
        return default, f"{type(e).__name__}: {e}"


def validate(kb):
    results = []
    check = lambda ok, name, detail="": results.append((ok, name, detail))

    chunks, chunk_err = load(read_jsonl, kb / "chunks.jsonl", [])
    (_, docs), _ = load(read_csv, kb / "documents.csv", (None, []))
    (header, rows), _ = load(read_csv, kb / "policy_table.csv", (None, []))
    schema, _ = load(lambda p: json.loads(p.read_text(encoding="utf-8")),
                     kb / "table_schema.json", {"columns": []})
    numeric = [c["name"] for c in schema["columns"] if c["type"] in ("integer", "number")]
    numeric = [c for c in numeric if c in (header or [])]

    check(bool(chunks) and chunk_err is None, "청크 읽힘", chunk_err or "")
    missing = [c.get("chunk_id") for c in chunks
               if any(not str(c.get(f) or "").strip() for f in SOURCE_FIELDS)]
    check(bool(chunks) and not missing, "청크 출처 필드", f"누락={missing[:5]}" if missing else "")
    dup = duplicates(c.get("chunk_id") for c in chunks)
    check(bool(chunks) and not dup, "chunk_id 고유성", f"중복={dup[:5]}" if dup else "")
    doc_count = len({d["doc_id"] for d in docs})
    check(doc_count >= 8, "문서 수 8 이상")
    check(len(rows) >= 100 and len(numeric) >= 3, "표 행 수 100 이상과 숫자 열 3개 이상")
    dup = duplicates(r.get("row_id") for r in rows)
    check(bool(rows) and not dup, "row_id 고유성", f"중복={dup[:5]}" if dup else "")
    bad = [(r.get("row_id"), c, r[c]) for r in rows for c in numeric if not is_number(r[c])]
    check(bool(rows) and bool(numeric) and not bad, "숫자 열 변환", f"실패={bad[:5]}" if bad else "")

    try:
        recorded = json.loads((kb / "manifest.json").read_text(encoding="utf-8"))["files"]
        wrong = sorted(f for f in set(recorded) | set(hashed_files(kb))
                       if not (kb / f).is_file() or recorded.get(f) != sha256(kb / f))
        check(not wrong, "manifest SHA-256 일치", f"불일치={wrong}" if wrong else "")
    except Exception as e:
        check(False, "manifest SHA-256 일치", f"{type(e).__name__}: {e}")

    counts = (f"documents={doc_count} chunks={len(chunks)} "
              f"table_rows={len(rows)} numeric_columns={len(numeric)}")
    return results, counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--input")
    args = ap.parse_args()
    cfg = load_config(args.config)
    kb = Path(args.input or cfg["kb_dir"])

    results, counts = validate(kb)
    lines = [f"[{'Pass' if ok else 'Fail'}] {name}" + (f" ({detail})" if detail else "")
             for ok, name, detail in results]
    code = 0 if all(ok for ok, _, _ in results) else 1
    lines += [counts, f"exit={code}"]
    text = "\n".join(lines) + "\n"
    print(text, end="")

    # 오류 데이터 검증이 정상 검증 로그를 덮어쓰지 않게 이름을 나눈다
    log = Path(cfg["log_dir"]) / ("kb_validate_invalid.log" if args.input else "kb_validate.log")
    log.parent.mkdir(parents=True, exist_ok=True)
    write_text(log, text)
    sys.exit(code)


if __name__ == "__main__":
    main()
