# PM Daily Report Agent

4명 팀의 일일 활동(Jira, Confluence, 터미널, AI session)을 자동 수집·요약해서, **사용자 승인 후** 사내 Confluence에 게시하는 CLI 도구.

## 빠른 시작

```bash
git clone <repo-url> daily-report
cd daily-report
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
# .env 편집 (Atlassian token, Confluence space 등)
daily-report --check               # 환경 검증
daily-report                       # 오늘 보고서 작성·게시
```

## 명령어

| 명령 | 설명 |
|---|---|
| `daily-report` | 오늘 데이터 수집 → AI 보고서 → 승인 → Confluence 게시 |
| `daily-report --date 2026-04-29` | 과거 날짜 보고서 |
| `daily-report --dry-run` | 게시는 skip, 콘솔까지 |
| `daily-report --collect-only` | raw 데이터만 모으고 종료(디버깅) |
| `daily-report --regenerate` | 기존 draft 무시하고 재생성 |
| `daily-report --check` | 환경 변수 검증 |

## 승인 단계

AI 보고서가 생성되면 콘솔에 markdown이 렌더되고 다음 프롬프트가 뜬다:

```
[y] 게시  [e] 수정  [r] 재생성  [n] 취소 >
```

- `y`: 그대로 Confluence 게시
- `e`: `$EDITOR`로 markdown 열기, 수정 후 저장 → 다시 미리보기
- `r`: AI를 다시 호출
- `n`: 게시 취소 (draft만 로컬에 남음)

## 데이터 소스 (Phase 1)

- **Jira**: 본인이 보고 대상일 [00:00, +1일) 안에 업데이트한 issue (assignee=currentUser)
- **Confluence**: 본인이 보고 대상일 [00:00, +1일) 안에 편집한 page
- **터미널**: bash/zsh/fish history. 오늘 분은 incremental cursor, 과거 분은 timestamp 기반 day-window
- **AI session**: Claude Code(`*.jsonl`) / Cursor(`agent-transcripts/*.txt`) / Codex(`*.jsonl`) (보고 대상일 메시지)

모든 boundary는 `REPORT_TZ` (default `Asia/Seoul`) 기준. 따라서 화요일 아침에 `daily-report --date 2026-04-29`로 돌리면 **월요일 KST 자정~화요일 KST 자정** 데이터가 잡히고, 페이지 제목/본문 모두 "월요일(2026-04-29) 분"으로 표시된다.

> bash 사용자는 `HISTTIMEFORMAT` 활성화가 필수다. `daily-report --check`이 검증한다. `SETUP.md` 1.1 참고.

> **각 소스에서 어떤 raw 데이터가 어디까지 보고서로 가는지(=무엇이 외부로 나가지 않는지)는 [`docs/data-collection.md`](docs/data-collection.md) 참고.**

Microsoft 365 (메일/캘린더/Teams)는 Phase 2에서 추가 예정.

## 자세한 셋업

`SETUP.md` 참고. OS별(Mac/Windows/Linux) 가이드 포함.

## 디자인 / 의사결정

`docs/specs/2026-04-30-pm-agent-design.md` 참고.

## 개발

```bash
pytest -v                    # 전체 테스트
pytest tests/collectors -v   # 특정 디렉토리만
ruff check src tests         # 린트
ruff format src tests        # 포맷
mypy src tests               # 타입 체크
```
