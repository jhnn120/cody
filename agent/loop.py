"""질문 하나를 실행하고 (답, 실행 기록 스팬 목록)을 만든다."""
import json
import re
import time
import uuid
from datetime import datetime, timezone

from . import tool_contracts as tc


class Trace:
    def __init__(self, question_id):
        self.question_id, self.trace_id = question_id, uuid.uuid4().hex
        self.spans = []

    def add(self, kind, started, **fields):
        self.spans.append({
            "trace_id": self.trace_id, "question_id": self.question_id,
            "step": len(self.spans) + 1, "kind": kind,
            "started_at": started[0].isoformat(),
            "duration_ms": int((time.perf_counter() - started[1]) * 1000), **fields})


def now():
    return datetime.now(timezone.utc), time.perf_counter()


def to_value(raw):
    """숫자 모양의 문자열은 숫자로 바꾼다."""
    if isinstance(raw, str):
        text = raw.strip()
        if re.fullmatch(r"-?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?", text):
            text = text.replace(",", "")
            return float(text) if "." in text else int(text)
        return text or None
    return raw


def build_answer(args):
    abstained = str(args.get("abstained")).lower() == "true"
    citations = args.get("citations")
    if isinstance(citations, str):
        citations = re.findall(r"D\d{2}#c\d{3}|R\d{4}", citations)
    citations = [str(c).strip() for c in citations] if isinstance(citations, list) else []
    return {"final_value": None if abstained else to_value(args.get("final_value")),
            "answer_text": str(args.get("answer_text") or ""),
            "citations": [] if abstained else citations,
            "abstained": abstained}


def gave_up(reason):
    return {"final_value": None, "answer_text": reason, "citations": [], "abstained": True}


def run_tool(tools, name, args):
    """(모델에게 돌려줄 내용, 실행 기록의 result, error)"""
    if name == "search_docs":
        out = tools.search_docs(args.get("query"))
        if "hits" in out:
            return out, [h["chunk_id"] for h in out["hits"]], None
    elif name == "query_table":
        out = tools.query_table(args.get("filters"), args.get("columns"))
        if "rows" in out:
            return out, [r["row_id"] for r in out["rows"]], None
    elif name == "calculate":
        out = tools.calculate(args.get("op"), args.get("values"))
        if "value" in out:
            return out, out, None
    else:
        out = {"error": tc.UNKNOWN_TOOL}
    return out, None, out["error"]


def run_question(question, llm, tools, system_prompt, tool_specs, prompt_version, max_steps):
    trace = Trace(question["question_id"])
    trace.add("question", now(), text=question["question"])
    messages = [{"role": "system", "content": system_prompt},
                {"role": "user", "content": question["question"]}]
    allowed = {s["function"]["name"] for s in tool_specs}
    answer = None
    for _ in range(max_steps):
        started = now()
        body = llm.body(list(messages), tool_specs)
        key, message, model, hit = llm.chat(body)
        calls = message.get("tool_calls") or []
        # 한 번에 여러 도구를 요청하면 첫 번째만 실행한다
        call = calls[0]["function"] if calls else None
        trace.add("model_call", started, prompt_version=prompt_version, prompt_sha256=key,
                  model=model, params={"think": body["think"], **body["options"]},
                  cache_hit=hit,
                  response_text=json.dumps(message, ensure_ascii=False),
                  requested=call["name"] if call else None)
        if call is None:
            messages.append({"role": "assistant", "content": message.get("content", "")})
            messages.append({"role": "user", "content": "도구를 호출하세요. 답을 정했으면 answer를 호출하세요."})
            continue
        name, args = call["name"], call.get("arguments") or {}
        if not isinstance(args, dict):
            args = {}
        if name == "answer" and "answer" in allowed:
            answer = build_answer(args)
            break
        started = now()
        if name in allowed:
            out, result, error = run_tool(tools, name, args)
        else:
            out, result, error = {"error": tc.UNKNOWN_TOOL}, None, tc.UNKNOWN_TOOL
        trace.add("tool_call", started, tool=name, args=args, result=result, error=error)
        messages.append({"role": "assistant", "content": message.get("content", ""),
                         "tool_calls": calls[:1]})
        messages.append({"role": "tool", "tool_name": name,
                         "content": json.dumps(out, ensure_ascii=False)})
    if answer is None:
        answer = gave_up("최대 호출 횟수 안에 답을 만들지 못함")
    trace.add("answer", now(), **answer)
    return {"question_id": question["question_id"], **answer}, trace.spans
