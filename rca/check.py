"""python -m rca.check --config configs/rca.yaml"""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from kb_build.common import load_config, read_csv, read_jsonl

from .common import CAUSES, read_rows


def main():
    ap = argparse.ArgumentParser(prog="python -m rca.check")
    ap.add_argument("--config", required=True)
    cfg = load_config(ap.parse_args().config)
    rows = read_rows(cfg["analysis"])

    failed = {}
    for split, run in cfg["runs"].items():
        for f in read_csv(Path(run) / "failures.csv")[1]:
            failed[f["question_id"]] = (split, Path(run))
    count = Counter(r["question_id"] for r in rows)

    def step_exists(r):
        if r["question_id"] not in failed:
            return False
        path = failed[r["question_id"]][1] / "traces" / f"{r['question_id']}.jsonl"
        return path.exists() and r["evidence_step"] in {str(s["step"]) for s in read_jsonl(path)}

    # 개인 진행이면 README에 '모듈 2: 이름' 줄이 없고, 분석자 구분 규칙은 생략 대상
    owner = re.search(r"모듈 2\s*:\s*(\S+)", Path(cfg["readme"]).read_text(encoding="utf-8"))
    checks = [
        ("틀린 질문마다 분류 행이 정확히 하나",
         sorted([q for q in failed if count[q] != 1] + [q for q in count if q not in failed])),
        ("root_cause 값", [r["question_id"] for r in rows if r["root_cause"] not in CAUSES]),
        ("evidence_step이 실행 기록에 존재",
         [r["question_id"] for r in rows if not step_exists(r)]),
        ("explanation이 비어 있지 않음",
         [r["question_id"] for r in rows if not r["explanation"]]),
        ("analyst가 모듈 2 담당자와 다름",
         [r["question_id"] for r in rows if owner and r["analyst"] == owner.group(1)]),
    ]
    ok = True
    for name, bad in checks:
        ok &= not bad
        extra = f" ({len(bad)}건: {bad[:6]})" if bad else ""
        if name.startswith("analyst") and not owner:
            extra = " (개인 진행: README에 모듈 2 담당자 없음)"
        print(f"[{'Fail' if bad else 'Pass'}] {name}{extra}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
