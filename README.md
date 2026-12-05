# 학자금대출 정책 질의응답 에이전트

교육부 학자금대출 문서와 한국장학재단 통계 표를 바탕으로 질문에 답하는 에이전트를 만들고, 실행 기록(트레이스)으로 실패 원인을 분류해 고친 뒤 개선 전후를 비교한 개인 과제이다.

> 에이전트의 답은 과제용 실험 결과이며 실제 정책 안내가 아니다. 대출 조건은 한국장학재단에서 확인한다.

## 결과 요약
| 정확도 | 기준선 | 개선 전 | 개선 후 |
| --- | --- | --- | --- |
| dev (40문항) | 0.150 | 0.525 | 0.875 |
| eval (20문항) | 0.150 | 0.700 | 0.800 |

개선 후 eval에서 새로 틀린 문항(`eval_q014`)이 있다. 분석은 [docs/REPORT.md](docs/REPORT.md)에 있다.

## 폴더 구성
| 경로 | 내용 |
| --- | --- |
| `configs/`, `prompts/` | 설정 파일, 프롬프트 |
| `kb_build/` | 지식 베이스 생성·검증 |
| `agent/` | 에이전트와 도구(`search_docs`, `query_table`, `calculate`) |
| `agent_eval/` | 평가셋 검증·동결, 규칙 기반 평가 |
| `rca/` | 원인 분류 검사, 전후 비교 |
| `data/` | 지식 베이스, 평가셋, [데이터 카드](data/DATA_CARD.md) |
| `outputs/` | 실행 결과, 트레이스, 응답 캐시, 원인 분석 |
| `docs/REPORT.md` | 보고서 |

## 환경 설정 (Windows PowerShell, Python 3.12)
```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
실행한 PC: i5-1340P, RAM 16GB, 내장 그래픽(CPU 추론, 질문당 약 1~2분).

## 모델과 설정
| 항목 | 값 |
| --- | --- |
| 모델 | Ollama `qwen3.5:4b` (ID `d8b0f5e9760c`, Apache 2.0), 로컬 실행, API 키 없음 |
| 생성 설정 | think=false, temperature=0, seed=42, top_k=1, num_ctx=8192, num_predict=700 |
| 검색 | 글자 n-gram(2~4) TF-IDF, k=4 |
| 표 조회 | 최대 30행 |
| 모델 호출 상한 | 에이전트 6회, 기준선 2회 |
| 프롬프트 | 개선 전 `agent_v1`, 개선 후 `agent_v2`, 기준선 `baseline_v1` |

Ollama(https://ollama.com/download)를 설치하고 `ollama pull qwen3.5:4b`로 모델을 받는다.

## 데이터
원본 파일은 저장소에 넣지 않는다. `data/raw/`에 아래 이름으로 저장한다. 출처 URL, 이용 조건, 확인일, 원본 대비 변경은 [데이터 카드](data/DATA_CARD.md)에 있다.

| 파일명 | 원본 | 발행기관 | 이용 조건 |
| --- | --- | --- | --- |
| D01.hwpx | 취업 후 상환 대상 대학원생 확대 | 교육부 | 공공누리 출처표시 |
| D02.hwpx | 2024학년도 2학기 신청 안내 | 교육부 | 공공누리 출처표시 |
| D03.hwpx | 2025학년도 1학기 신청 안내 | 교육부 | 공공누리 출처표시 |
| D04.hwpx | 2025학년도 2학기 신청 안내 | 교육부 | 공공누리 출처표시 |
| D05.hwpx | 2026학년도 1학기 신청 안내 | 교육부 | 공공누리 출처표시 |
| D06.hwpx | 2026학년도 2학기 신청 안내 | 교육부 | 공공누리 출처표시 |
| D07.hwpx | 2026-2학기 자격요건 고시 (제2026-12호) | 교육부 | 공공누리 출처표시 |
| D08.hwpx | 채무 면제기준 고시 (제2024-11호) | 교육부 | 공공누리 출처표시 |
| T01.csv | 시도별 대출잔액 및 연체잔액 현황 (2025-12-31) | 한국장학재단 | 이용허락범위 제한 없음 |

`file_url`이 비어 있는 파일은 데이터 카드의 출처 페이지에서 직접 내려받는다.

## 실행 순서
저장소에는 만들어진 지식 베이스와 실행 결과가 들어 있다. 모델 없이 확인하려면 4번과 5번만 실행한다.

### 1. 지식 베이스 (원본 파일 필요)
```
python -m kb_build.fetch --config configs/kb.yaml
python -m kb_build.build --config configs/kb.yaml --output data/kb
python -m kb_build.validate --config configs/kb.yaml
python -m kb_build.build --config configs/kb.yaml --invalid --output data/kb/invalid_cases
python -m kb_build.validate --config configs/kb.yaml --input data/kb/invalid_cases
```
- 마지막 명령은 오류 데이터를 검사하므로 종료 코드 1이 정상이다.
- HWPX에는 고정된 쪽 번호가 없어 문서 하나를 한 쪽(`Dxx#p001`)으로 본다.

### 2. 평가셋 검증
```
python -m agent_eval.check_gold --config configs/eval.yaml
```
eval 정답은 SHA-256을 `data/eval/manifest.json`에 기록한 뒤 수정하지 않았다.

### 3. 에이전트 실행
```
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_dry_run.jsonl --output outputs/dry_run
python -m agent.trace_view --trace outputs/dry_run/traces/dry_run_q001.jsonl
```
- `--mode baseline`: 검색·도구 없이 실행
- `--cache-dir`: 응답 캐시 폴더 (기본 `outputs/llm_cache`)
- 에이전트는 정답 파일을 읽지 않는다.

### 4. 저장된 응답으로 재현 (모델 불필요)
```
python -m agent.run --config configs/agent.yaml --questions data/eval/questions_dry_run.jsonl --output outputs/replay_check --replay
```

### 5. 평가와 원인 분석 (모델·네트워크 불필요)
```
python -m agent_eval --config configs/eval.yaml --run outputs/eval_after --gold data/eval/gold_eval.jsonl --output outputs/recheck
python -m rca.check --config configs/rca.yaml
python -m rca.compare --before outputs/eval_before --after outputs/eval_after --fixlog outputs/rca/fix_log.csv --output outputs/rca
```
- 개선 전 eval을 처음 평가할 때만 `--record-run`을 붙였다.
- 저장된 결과 폴더: `dev_before`, `dev_baseline`, `dev_after`, `eval_before`, `eval_baseline`, `eval_after`

## 한계와 AI 사용
- 코드, 설정, 문서 초안 작성에 AI(Claude)를 사용했고, 명령은 직접 실행해 결과를 확인했다.
- dev 정답은 AI가 만든 초안을 문항별로 검토하지 않고 사용했다.
- 그 밖의 한계와 AI 제안을 거절·수정한 사례는 [보고서](docs/REPORT.md)에 있다.
