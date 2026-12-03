import argparse
import csv
import platform
import shutil
from importlib.metadata import version
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer

from .common import (hashed_files, load_config, read_csv, read_jsonl, sha256,
                     write_csv, write_json, write_jsonl)
from .hwpx import extract_lines

LIBRARIES = ("pyyaml", "scikit-learn", "joblib", "requests")


def split_chunks(lines, max_chars, overlap):
    # 한 줄이 max_chars보다 길면 먼저 자른다
    pieces = [line[i:i + max_chars] for line in lines for i in range(0, len(line), max_chars)]
    chunks, current, fresh = [], [], 0
    for piece in pieces:
        if fresh and len("\n".join(current + [piece])) > max_chars:
            chunks.append("\n".join(current))
            current, fresh = (current[-overlap:] if overlap else []), 0
            while current and len("\n".join(current + [piece])) > max_chars:
                current.pop(0)
        current.append(piece)
        fresh += 1
    if fresh:
        chunks.append("\n".join(current))
    return chunks


def build_documents(cfg, out):
    c = cfg["chunking"]
    chunks, docs = [], []
    for d in cfg["documents"]:
        lines = extract_lines(Path(cfg["raw_dir"]) / d["file"])
        if not lines:
            raise SystemExit(f"본문이 비어 있음: {d['file']}")
        # HWPX에는 고정된 쪽 번호가 없으므로 문서 전체를 한 쪽으로 본다
        page_id = f"{d['doc_id']}#p001"
        for n, text in enumerate(split_chunks(lines, c["max_chars"], c["overlap_lines"]), 1):
            chunks.append({
                "chunk_id": f"{d['doc_id']}#c{n:03d}", "doc_id": d["doc_id"], "text": text,
                "pages": [page_id], "source_url": d["source_url"],
                "license": d["license"], "retrieved_at": d["retrieved_at"],
            })
        docs.append([d[k] for k in ("doc_id", "title", "publisher", "source_url",
                                    "license", "retrieved_at")])
    write_jsonl(out / "chunks.jsonl", chunks)
    write_csv(out / "documents.csv",
              ["doc_id", "title", "publisher", "source_url", "license", "retrieved_at"], docs)
    return chunks


def build_table(cfg, out):
    t = cfg["table"]
    with open(Path(cfg["raw_dir"]) / t["file"], encoding=t["encoding"], newline="") as f:
        source_rows = list(csv.DictReader(f))
    columns = t["columns"]
    rows = [[f"R{n:04d}"] + [row[c["source"]].strip() for c in columns]
            for n, row in enumerate(source_rows, 1)]
    write_csv(out / "policy_table.csv", ["row_id"] + [c["name"] for c in columns], rows)
    schema = [{"name": "row_id", "type": "string", "unit": None, "description": "행 ID"}]
    schema += [{k: c[k] for k in ("name", "type", "unit", "description")} for c in columns]
    write_json(out / "table_schema.json", {"columns": schema})


def build_index(cfg, out, chunks):
    ix = cfg["index"]
    vectorizer = TfidfVectorizer(analyzer=ix["analyzer"], ngram_range=tuple(ix["ngram_range"]))
    matrix = vectorizer.fit_transform([c["text"] for c in chunks])
    index_dir = out / "index"
    index_dir.mkdir(exist_ok=True)
    joblib.dump({"vectorizer": vectorizer, "matrix": matrix,
                 "chunk_ids": [c["chunk_id"] for c in chunks]}, index_dir / "tfidf.joblib")


def write_manifest(cfg, out):
    _, docs = read_csv(out / "documents.csv")
    _, rows = read_csv(out / "policy_table.csv")
    write_json(out / "manifest.json", {
        "rules_version": cfg["rules_version"],
        "python": platform.python_version(),
        "libraries": {name: version(name) for name in LIBRARIES},
        "documents": len(docs),
        "chunks": len(read_jsonl(out / "chunks.jsonl")),
        "table_rows": len(rows),
        "files": {rel: sha256(out / rel) for rel in hashed_files(out)},
    })


def make_invalid(cfg, out):
    """정상 지식 베이스를 복사해 오류 4건을 1건씩 넣는다."""
    src = Path(cfg["kb_dir"])
    if out.resolve() == src.resolve():
        raise SystemExit("--invalid의 --output은 지식 베이스 폴더와 달라야 함")
    out.mkdir(parents=True, exist_ok=True)
    for name in ("chunks.jsonl", "documents.csv", "policy_table.csv",
                 "table_schema.json", "manifest.json"):
        shutil.copyfile(src / name, out / name)

    chunks = read_jsonl(out / "chunks.jsonl")
    chunks[0]["source_url"] = ""                        # 1) 출처 필드 누락
    chunks[2]["chunk_id"] = chunks[1]["chunk_id"]       # 2) 중복 chunk_id
    write_jsonl(out / "chunks.jsonl", chunks)

    header, rows = read_csv(out / "policy_table.csv")
    rows[0]["balance"] = "N/A"                          # 3) 숫자 열의 비숫자 값
    write_csv(out / "policy_table.csv", header, [[r[h] for h in header] for r in rows])

    write_manifest(cfg, out)
    import json
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    manifest["files"]["documents.csv"] = "0" * 64       # 4) 해시 불일치
    write_json(out / "manifest.json", manifest)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--invalid", action="store_true")
    args = ap.parse_args()
    cfg = load_config(args.config)
    out = Path(args.output)
    if args.invalid:
        make_invalid(cfg, out)
        print(f"오류 데이터 생성: {out}")
        return
    out.mkdir(parents=True, exist_ok=True)
    chunks = build_documents(cfg, out)
    build_table(cfg, out)
    build_index(cfg, out, chunks)
    write_manifest(cfg, out)
    print(f"지식 베이스 생성: {out} (chunks={len(chunks)})")


if __name__ == "__main__":
    main()
