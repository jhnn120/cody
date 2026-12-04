"""python -m agent_eval --config configs/eval.yaml --run <실행 폴더> --gold <정답> --output <폴더>
모델과 네트워크 없이 답변, 실행 기록, 정답, 지식 베이스 파일만 읽는다."""
import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from kb_build.common import load_config, read_csv, read_jsonl, sha256, write_csv, write_json

from .gold import CALC_QTYPES, QTYPES, close, compute, is_number

COMMON_KEYS = ("trace_id", "question_id", "step", "kind", "started_at", "duration_ms")
KIND_KEYS = {
    "question": ("text",),
    "model_call": ("prompt_version", "prompt_sha256", "model", "params",
                   "cache_hit", "response_text", "requested"),
    "tool_call": ("tool", "args", "result", "error"),
    "answer": ("final_value", "answer_text", "citations", "abstained"),
}


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def trace_ok(spans, question_id):
    if not spans:
        return False
    for step, s in enumerate(spans, 1):
        kind = s.get("kind")
        if kind not in KIND_KEYS or s.get("step") != step or s.get("question_id") != question_id:
            return False
        if any(k not in s for k in COMMON_KEYS + KIND_KEYS[kind]):
            return False
    kinds = [s["kind"] for s in spans]
    return (kinds[0] == "question" and kinds[-1] == "answer"
            and kinds.count("question") == 1 and kinds.count("answer") == 1)


def retrieved_ids(spans):
    """검색과 표 조회 결과에 나온 ID."""
    found = set()
    for s in spans:
        if s.get("kind") == "tool_call" and s.get("tool") in ("search_docs", "query_table") \
                and not s.get("error") and isinstance(s.get("result"), list):
            found.update(s["result"])
    return found


def last_calc_value(spans):
    calls = [s for s in spans if s.get("kind") == "tool_call" and s.get("tool") == "calculate"]
    if not calls or calls[-1].get("error"):
        return None
    value = (calls[-1].get("result") or {}).get("value")
    return value if is_number(value) else None


def matches(value, expected, tol):
    for e in expected:
        if is_number(e):
            if is_number(value) and close(value, e, tol):
                return True
        elif isinstance(value, str) and " ".join(value.split()) == " ".join(str(e).split()):
            return True
    return False


def score(gold, answer, spans, pages, rows):
    qid = gold["question_id"]
    calc = gold["qtype"] in CALC_QTYPES
    r = {"correct": False, "grounded": False, "calc_ok": None,
         "trace_ok": answer is not None and trace_ok(spans, qid),
         "invalid": [], "citations": 0}
    if calc:
        spec = gold["calc_spec"]
        reference = compute(spec["op"], [float(rows[i][spec["column"]]) for i in spec["row_ids"]])
        value = last_calc_value(spans)
        r["calc_ok"] = value is not None and close(value, reference, gold["tol"])
    if answer is None:
        return r
    citations = answer.get("citations") or []
    available = retrieved_ids(spans)
    r["citations"] = len(citations)
    r["invalid"] = [c for c in citations if c not in available]
    if answer.get("abstained"):
        r["correct"] = bool(gold["abstain_expected"])
        r["grounded"] = not citations
    else:
        r["correct"] = (not gold["abstain_expected"]
                        and matches(answer.get("final_value"), gold["expected"], gold["tol"]))
        evidence = set(gold["evidence_ids"])
        supported = any(c in evidence or evidence & set(pages.get(c, [])) for c in citations)
        r["grounded"] = bool(citations) and not r["invalid"] and supported
    return r


def rate(results, key):
    return round(sum(bool(r[key]) for r in results) / len(results), 4) if results else None


def summarize(results, qtype=None):
    out = {"n": len(results), "answer_accuracy": rate(results, "correct"),
           "groundedness": rate(results, "grounded")}
    calc = [r for r in results if r["calc_ok"] is not None]
    if calc:
        out["calc_accuracy"] = rate(calc, "calc_ok")
    if qtype == "no_evidence":
        out["abstain_accuracy"] = out["answer_accuracy"]
    return out


def gate(name, count, total):
    return {"name": name, "count": count, "value": round(count / total, 4) if total else 0,
            "threshold": 0, "passed": count == 0}


def record_run(cfg, output):
    """eval 정답을 읽기 전에 코드, 설정, 프롬프트 버전과 동결 해시를 남긴다."""
    path = Path(output) / "eval_run_before.json"
    if path.exists():
        sys.exit(f"이미 기록이 있어 덮어쓰지 않음: {path}")

    def git(*args):
        return subprocess.run(["git", *args], capture_output=True, text=True,
                              encoding="utf-8", check=True).stdout.strip()

    dirty = git("status", "--porcelain", "--", "agent", "agent_eval", "kb_build",
                "configs", "prompts")
    if dirty:
        sys.exit("커밋하지 않은 코드, 설정, 프롬프트가 있음. 먼저 커밋하세요:\n" + dirty)
    agent_config = cfg.get("agent_config", "configs/agent.yaml")
    prompt_file = load_config(agent_config)["prompts"]["agent"]["file"]
    manifest = json.loads((Path(cfg["eval_dir"]) / "manifest.json").read_text(encoding="utf-8"))
    key = (Path(cfg["eval_dir"]) / "gold_eval.jsonl").as_posix()
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, {"code_commit": git("rev-parse", "HEAD"),
                      "config_sha256": sha256(agent_config),
                      "prompt_sha256": sha256(prompt_file),
                      "gold_sha256": manifest[key], "recorded_at": now_utc()})
    print(f"실행 전 기록: {path}")


def main():
    ap = argparse.ArgumentParser(prog="python -m agent_eval")
    for name in ("--config", "--run", "--gold", "--output"):
        ap.add_argument(name, required=True)
    ap.add_argument("--record-run", action="store_true")
    args = ap.parse_args()
    cfg = load_config(args.config)
    if args.record_run:
        record_run(cfg, args.output)

    run, out, kb = Path(args.run), Path(args.output), Path(cfg["kb_dir"])
    golds = read_jsonl(args.gold)
    answers = {a["question_id"]: a for a in read_jsonl(run / "answers.jsonl")}
    pages = {c["chunk_id"]: c["pages"] for c in read_jsonl(kb / "chunks.jsonl")}
    rows = {r["row_id"]: r for r in read_csv(kb / "policy_table.csv")[1]}

    results, failures, trace_files = [], [], []
    for gold in golds:
        qid = gold["question_id"]
        path = run / "traces" / f"{qid}.jsonl"
        try:
            spans = read_jsonl(path)
            trace_files.append(path.as_posix())
        except (FileNotFoundError, json.JSONDecodeError):
            spans = []
        answer = answers.get(qid)
        r = score(gold, answer, spans, pages, rows)
        r["qtype"] = gold["qtype"]
        results.append(r)
        flags = []
        if not r["correct"]:
            flags.append("wrong_answer")
        if answer is not None and not r["grounded"]:
            flags.append("not_grounded")
        if not r["trace_ok"]:
            flags.append("trace_incomplete")
        if r["invalid"]:
            flags.append("citation_invalid")
        if r["calc_ok"] is False:
            flags.append("calc_mismatch")
        if flags:
            failures.append([qid, gold["qtype"], ";".join(flags),
                             (answer or {}).get("answer_text", "")])

    gates = [
        gate("trace_complete", sum(not r["trace_ok"] for r in results), len(results)),
        gate("citation_valid", sum(len(r["invalid"]) for r in results),
             sum(r["citations"] for r in results)),
        gate("calc_tool_match", sum(r["calc_ok"] is False for r in results),
             sum(r["calc_ok"] is not None for r in results)),
    ]
    metrics = {
        "by_qtype": {q: summarize([r for r in results if r["qtype"] == q], q)
                     for q in QTYPES if any(r["qtype"] == q for r in results)},
        "overall": summarize(results),
        "gates": gates,
        "gold_sha256": sha256(args.gold),
        "passed": all(g["passed"] for g in gates),
        "computed_at": now_utc(),
    }
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "eval_metrics.json", metrics)
    write_csv(out / "failures.csv", ["question_id", "qtype", "flags", "answer_text"], failures)
    write_json(out / "run_args_eval.json", {
        "command": "python -m agent_eval " + " ".join(sys.argv[1:]),
        "config": args.config,
        "inputs": [args.config, args.gold, (run / "answers.jsonl").as_posix(),
                   (kb / "chunks.jsonl").as_posix(), (kb / "policy_table.csv").as_posix()]
        + trace_files,
        "outputs": [(out / n).as_posix() for n in
                    ("eval_metrics.json", "failures.csv", "run_args_eval.json")],
    })

    print(f"{'유형':<16}{'n':>4}{'정답률':>8}{'근거':>8}{'계산':>8}")
    for name, m in list(metrics["by_qtype"].items()) + [("overall", metrics["overall"])]:
        calc = m.get("calc_accuracy")
        print(f"{name:<16}{m['n']:>4}{m['answer_accuracy']:>10.3f}{m['groundedness']:>10.3f}"
              f"{'-' if calc is None else format(calc, '.3f'):>10}")
    for g in gates:
        print(f"gate {g['name']}: count={g['count']} passed={g['passed']}")
    print(f"틀린 질문 {len(failures)}개 → {(out / 'failures.csv').as_posix()}")


if __name__ == "__main__":
    main()
