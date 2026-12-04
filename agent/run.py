"""python -m agent.run --config configs/agent.yaml --questions ... --output ...
정답 파일은 읽지 않는다."""
import argparse
import sys
from pathlib import Path

import requests

from kb_build.common import load_config, read_jsonl, write_json, write_jsonl

from . import tool_contracts as tc
from .llm import LLM, CacheMiss
from .loop import run_question
from .tools import Tools


def system_prompt(path, tools):
    """프롬프트 파일에 표의 열 설명과 값 목록을 채운다."""
    text = Path(path).read_text(encoding="utf-8")
    columns = "\n".join(
        f"- {c['name']}: {c['description']}" + (f" (단위 {c['unit']})" if c["unit"] else "")
        for c in tools.schema)
    for key, value in (("{columns}", columns),
                       ("{products}", ", ".join(sorted({r["product"] for r in tools.rows}))),
                       ("{regions}", ", ".join(sorted({r["region"] for r in tools.rows})))):
        text = text.replace(key, value)
    return text


def main():
    ap = argparse.ArgumentParser(prog="python -m agent.run")
    ap.add_argument("--config", required=True)
    ap.add_argument("--questions", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--replay", action="store_true")
    ap.add_argument("--mode", choices=["agent", "baseline"], default="agent")
    ap.add_argument("--cache-dir", default="outputs/llm_cache")
    args = ap.parse_args()

    cfg = load_config(args.config)
    tools = Tools(cfg["kb_dir"], cfg["search"]["k"], cfg["table"]["max_rows"])
    prompt = cfg["prompts"][args.mode]
    system = system_prompt(prompt["file"], tools)
    if args.mode == "baseline":
        specs, max_steps = [tc.ANSWER_SPEC], cfg["baseline_max_steps"]
    else:
        specs = [tc.SEARCH_DOCS_SPEC, tc.QUERY_TABLE_SPEC, tc.CALCULATE_SPEC, tc.ANSWER_SPEC]
        max_steps = cfg["max_steps"]
    llm = LLM(cfg["model"], args.cache_dir, args.replay)

    questions = read_jsonl(args.questions)
    out = Path(args.output)
    (out / "traces").mkdir(parents=True, exist_ok=True)
    answers = []
    for n, q in enumerate(questions, 1):
        qid = q["question_id"]
        print(f"[{n}/{len(questions)}] {qid} ...", flush=True)
        try:
            answer, spans = run_question(q, llm, tools, system, specs,
                                         prompt["version"], max_steps)
        except CacheMiss as e:
            print(f"[CacheMiss] {qid} {e.key}")
            sys.exit(1)
        except requests.RequestException as e:
            print(f"[Error] 모델 호출 실패: {e}\nOllama가 실행 중인지 확인하세요.")
            sys.exit(1)
        write_jsonl(out / "traces" / f"{qid}.jsonl", spans)
        answers.append(answer)
        write_jsonl(out / "answers.jsonl", answers)  # 중간에 멈춰도 남도록 매번 저장
        seconds = sum(s["duration_ms"] for s in spans) / 1000
        shown = "(답하지 않음)" if answer["abstained"] else answer["final_value"]
        print(f"    답: {shown}  ({seconds:.0f}초)", flush=True)

    kb = Path(cfg["kb_dir"])
    write_json(out / "run_args_agent.json", {
        "command": "python -m agent.run " + " ".join(sys.argv[1:]),
        "config": args.config,
        "inputs": [args.config, args.questions, prompt["file"]]
        + [(kb / p).as_posix() for p in ("chunks.jsonl", "policy_table.csv",
                                         "table_schema.json", "index/tfidf.joblib")],
        "outputs": [(out / "answers.jsonl").as_posix(), (out / "run_args_agent.json").as_posix()]
        + [(out / "traces" / f"{q['question_id']}.jsonl").as_posix() for q in questions],
    })
    print(f"완료: {out}")


if __name__ == "__main__":
    main()
