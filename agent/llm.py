"""Ollama 호출과 응답 캐시. 같은 요청은 prompt_sha256으로 다시 읽는다."""
import hashlib
import json
from pathlib import Path

import requests


class CacheMiss(Exception):
    def __init__(self, key):
        super().__init__(key)
        self.key = key


def request_hash(body):
    text = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class LLM:
    def __init__(self, cfg, cache_dir, replay):
        self.cfg, self.replay = cfg, replay
        self.cache_dir = Path(cache_dir)
        self._version = None

    def body(self, messages, tools):
        m = self.cfg
        return {"model": m["name"], "messages": messages, "tools": tools,
                "stream": False, "think": m["think"], "options": m["options"]}

    def _model_version(self):
        if self._version is None:
            r = requests.get(self.cfg["base_url"] + "/api/tags", timeout=30)
            r.raise_for_status()
            digests = {x["name"]: x.get("digest", "") for x in r.json()["models"]}
            self._version = f"{self.cfg['name']}@{digests.get(self.cfg['name'], '')[:12]}"
        return self._version

    def chat(self, body):
        """(prompt_sha256, 응답 message, 모델 이름@버전, cache_hit)"""
        key = request_hash(body)
        path = self.cache_dir / f"{key}.json"
        if path.exists():
            saved = json.loads(path.read_text(encoding="utf-8"))
            return key, saved["message"], saved["model"], True
        if self.replay:
            raise CacheMiss(key)
        r = requests.post(self.cfg["base_url"] + "/api/chat", json=body,
                          timeout=self.cfg["timeout_sec"])
        if not r.ok:
            raise requests.RequestException(f"{r.status_code} {r.text[:300]}")
        message, version = r.json()["message"], self._model_version()
        message.pop("thinking", None)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path.write_bytes((json.dumps({"model": version, "request": body, "message": message},
                                     ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        return key, message, version, False
