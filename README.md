# 학자금대출 정책 질의응답 에이전트

## 환경 설정 (Windows PowerShell, Python 3.11 이상)
```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 원본 파일 (data/raw/, 저장소 제외)
| 파일명 | 원본 |
| --- | --- |
| D01.hwpx | 2022.12 취업 후 상환 대상 대학원생 확대 |
| D02.hwpx | 2024학년도 2학기 신청 안내 |
| D03.hwpx | 2025학년도 1학기 신청 안내 |
| D04.hwpx | 2025학년도 2학기 신청 안내 |
| D05.hwpx | 2026학년도 1학기 신청 안내 |
| D06.hwpx | 2026학년도 2학기 신청 안내 |
| D07.hwpx | 2026-2학기 자격요건 고시 (제2026-12호) |
| D08.hwpx | 채무 면제기준 고시 (제2024-11호) |
| T01.csv | 한국장학재단 시도별 대출잔액 및 연체잔액 현황 |

## 지식 베이스
```
python -m kb_build.fetch --config configs/kb.yaml
python -m kb_build.build --config configs/kb.yaml --output data/kb
python -m kb_build.validate --config configs/kb.yaml
python -m kb_build.build --config configs/kb.yaml --invalid --output data/kb/invalid_cases
python -m kb_build.validate --config configs/kb.yaml --input data/kb/invalid_cases
```
- HWPX에는 고정된 쪽 번호가 없어 문서 하나를 한 쪽(`Dxx#p001`)으로 본다.
- 오류 데이터 검증 결과는 `outputs/kb_validate_invalid.log`에 저장한다 (종료 코드 1이 정상).
- 검색 방법: 글자 n-gram TF-IDF
