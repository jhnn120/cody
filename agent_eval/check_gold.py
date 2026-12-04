import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from kb_build.common import load_config, read_csv, read_jsonl, sha256, write_text

from .gold import CALC_QTYPES, OPS, QTYPES, SPLIT_COUNTS, close, compute, is_number

CHECKS = ("question_id 짝 일치", "qtype 값", "분할별 유형별 수량", "evidence_ids 존재",
          "calc_spec 재계산", "no_evidence 규칙", "분할 사이 질문 겹침 0", "manifest SHA-256 일치")


def check(cfg):
    eval_dir, kb = Path(cfg["eval_dir"]), Path(cfg["kb_dir"])
    errors = {name: [] for name in CHECKS}
    pages = {p for c in read_jsonl(kb / "chunks.jsonl") for p in c["pages"]}
    table = {r["row_id"]: r for r in read_csv(kb / "policy_table.csv")[1]}
    sentences = {}

    for split, per_type in SPLIT_COUNTS.items():
        q_path = eval_dir / f"questions_{split}.jsonl"
        g_path = eval_dir / f"gold_{split}.jsonl"
        if not q_path.is_file() or not g_path.is_file():
            for name in ("question_id 짝 일치", "분할별 유형별 수량"):
                errors[name].append(f"{split} 파일 없음")
            continue
        questions, golds = read_jsonl(q_path), read_jsonl(g_path)

        q_ids = [q["question_id"] for q in questions]
        g_ids = [g["question_id"] for g in golds]
        pattern = all(i.startswith(f"{split}_q") and len(i) == len(split) + 5 for i in q_ids)
        if sorted(q_ids) != sorted(g_ids) or len(set(q_ids)) != len(q_ids) or not pattern:
            errors["question_id 짝 일치"].append(split)

        counts = Counter(g.get("qtype") for g in golds)
        if any(counts[t] != per_type for t in QTYPES):
            errors["분할별 유형별 수량"].append(f"{split}:{dict(counts)}")

        for q in questions:
            key = " ".join(q["question"].split())
            if sentences.setdefault(key, split) != split:
                errors["분할 사이 질문 겹침 0"].append(q["question_id"])

        for g in golds:
            check_one(g, pages, table, errors)

    try:
        recorded = json.loads((eval_dir / "manifest.json").read_text(encoding="utf-8"))
        for split in SPLIT_COUNTS:
            for kind in ("questions", "gold"):
                path = eval_dir / f"{kind}_{split}.jsonl"
                if not path.is_file() or recorded.get(path.as_posix()) != sha256(path):
                    errors["manifest SHA-256 일치"].append(path.name)
    except (OSError, ValueError) as e:
        errors["manifest SHA-256 일치"].append(type(e).__name__)
    return errors


def check_one(g, pages, table, errors):
    qid, qtype = g.get("question_id"), g.get("qtype")
    if qtype not in QTYPES:
        errors["qtype 값"].append(qid)
    evidence = g.get("evidence_ids") or []
    if any(e not in pages and e not in table for e in evidence):
        errors["evidence_ids 존재"].append(qid)

    spec, expected, tol = g.get("calc_spec"), g.get("expected"), g.get("tol")
    if qtype in CALC_QTYPES:
        try:
            if spec["op"] not in OPS:
                raise ValueError("op")
            values = [float(table[r][spec["column"]]) for r in spec["row_ids"]]
            ref = compute(spec["op"], values)
            if not (is_number(tol) and 0 <= tol <= 0.01
                    and any(is_number(x) and close(ref, x, tol) for x in expected)):
                errors["calc_spec 재계산"].append(f"{qid}:참조값={ref}")
        except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
            errors["calc_spec 재계산"].append(f"{qid}:{type(e).__name__}")
    elif spec is not None:
        errors["calc_spec 재계산"].append(f"{qid}:계산 유형이 아닌데 calc_spec 있음")

    abstain = g.get("abstain_expected")
    if qtype == "no_evidence":
        if abstain is not True or evidence != []:
            errors["no_evidence 규칙"].append(qid)
    elif abstain is not False or not evidence or not expected \
            or not (is_number(tol) and 0 <= tol <= 0.01):
        errors["no_evidence 규칙"].append(f"{qid}:답이 있는 질문의 필드 확인")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    cfg = load_config(ap.parse_args().config)
    errors = check(cfg)
    lines = [f"[{'Fail' if bad else 'Pass'}] {name}" + (f" ({bad[:5]})" if bad else "")
             for name, bad in errors.items()]
    code = 1 if any(errors.values()) else 0
    lines.append(f"exit={code}")
    text = "\n".join(lines) + "\n"
    print(text, end="")
    log = Path(cfg["log_dir"]) / "check_gold.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    write_text(log, text)
    sys.exit(code)


if __name__ == "__main__":
    main()
