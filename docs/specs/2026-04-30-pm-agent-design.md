# PM Daily Report Agent — Design Document

- 날짜: 2026-04-30
- 상태: Draft (사용자 review 대기)
- 작성: brainstorming 세션 결과

---

## 1. 배경 / 문제

- 4명이 같은 프로젝트를 진행 중이지만 미팅 빈도가 낮아 서로의 진행 상황이 불투명하다.
- 각자 하루 동안 터미널에서 한 작업, AI 도구 사용 내역, Jira/Confluence 활동, 메일·미팅 등을 종합적으로 공유할 채널이 없다.
- 비공식적인 잡담(메신저)으로는 정보가 휘발되고 검색 불가.

## 2. 목표 / 비목표

### 목표 (Phase 1)

- 각자 PC에서 명령어 한 줄(`daily-report`)로 오늘 한 일을 자동 수집·요약.
- AI가 만든 draft를 **사용자가 검토·수정한 후** 사내 Confluence에 게시.
- 4명이 Confluence에서 서로의 일일 보고서를 읽을 수 있고, 검색 가능한 history로 누적된다.
- 셋업이 단순해 IT 협조 없이 4명이 각자 30분 안에 깔 수 있다.

### 목표 (Phase 2, 추후)

- 4명의 데이터를 모아 **팀 종합 보고서** 생성: 진행률, 미팅 제안, 우선순위.
- Microsoft 365 데이터(메일, 캘린더, Teams 메시지)를 데이터 소스에 추가.

### 비목표

- 자체 서버 / 클라우드 호스팅 (사용자 요구).
- Teams 봇으로 호출하기 (회사 IT가 Webhook/Azure AD 막음).
- 별도 LLM API 키 / 비용 발생 (기존 AI CLI 재활용으로 회피).
- 실시간 협업 / 동기화 — 일일 단위 비동기 보고서.
- 코드 자동 생성·수정 — PM agent는 *보고서 작성자*이지 *개발자*가 아님.

## 3. 사용자 시나리오

### 시나리오 A: 평범한 하루 (Phase 1)

1. 김씨가 18시쯤 일을 정리하면서 터미널에서 `daily-report` 입력.
2. CLI가 5초 동안 데이터 수집:
   - 오늘 입력한 셸 명령어
   - 오늘 사용한 Cursor/Claude Code/Codex 세션 내용
   - 본인이 오늘 업데이트한 Jira 이슈, 작성한 코멘트, worklog
   - 본인이 오늘 만들거나 편집한 Confluence 페이지
3. AI CLI(Claude Code 등)가 raw 데이터를 받아 **markdown 보고서** 생성 (~30초).
4. CLI가 markdown을 콘솔에 출력 + 프롬프트:
   ```
   [y] 이대로 게시   [e] 에디터로 수정   [n] 취소
   ```
5. 김씨가 `e`를 눌러 vim에서 한 줄 수정 후 저장 → 다시 보여주고 `y` → 게시.
6. Confluence "Daily Reports" 공간에 `2026-04-30 / Kim` 같은 페이지가 생성됨.
7. 4명이 부모 페이지를 watch하고 있어서 알림을 받음.

### 시나리오 B: 보고서가 비어 있는 날

- AI session도 없고, Jira 활동도 없고, Confluence 편집도 없는 날.
- CLI가 "오늘 수집된 활동이 거의 없습니다. 그래도 보고서 작성하시겠습니까? (y/n)" 확인 후 진행.
- 사용자가 `y`를 누르면 "오늘은 회의·기획 위주의 하루였습니다" 같은 minimal 보고서 작성하도록 안내.

### 시나리오 C: 데이터 소스 일부 실패

- 예: Jira API token이 만료됐고 본인이 모름.
- collector가 실패한 소스만 skip + 경고 출력.
- 보고서 끝부분에 `> [!warning] Jira 데이터 수집 실패: 401 Unauthorized. .env의 토큰 갱신 필요` 자동 포함.

### 시나리오 D: 안 한 날

- 사용자가 명령을 안 실행하면 그날은 보고서 없음 (수동 트리거 정책).
- 잊어버림 방지는 Phase 2에서 cron + 데스크톱 알림으로 보강.

## 4. 핵심 디자인 결정

| 항목 | 결정 | 근거 |
|---|---|---|
| 운영 방식 | 각자 PC, **수동 트리거** | 서버·webhook·봇 셋업 0. 사용자 의도가 명확한 시점에 실행. |
| 출력처 | **Confluence Space** | Teams Webhook이 IT 정책으로 막힘. Confluence는 검색·history·watch가 가능해 오히려 적합. |
| 인증 | Atlassian Cloud API token 1개 | Jira + Confluence 둘 다 같은 token. Microsoft Graph / Azure AD 회피. |
| AI | 기존 AI CLI(Claude Code / Cursor / Codex) | 회사가 이미 허용한 도구. 별도 LLM 키, privacy 검토 불필요. |
| 승인 단계 | **CLI 인터랙티브** (y/e/n) | AI 환각·민감 정보·표현 검증. trust 확보. 구현도 단순. |
| 언어 | Python 3.11+ | 크로스 플랫폼(Mac/Windows/Linux 혼합), Atlassian/HTTP/jsonl 라이브러리 풍부. |
| MVP 데이터 소스 | Jira, Confluence, 터미널, AI session | 모두 회사 IT 협조 불필요. 빠르게 시작 가능. |
| Microsoft 365 데이터 | Phase 2 미루기 | 일관 자동화 어려움(데스크톱 일부만). MVP 검증 후 추가. |
| 점진성 | Phase 1(개인) → Phase 2(팀 종합) | YAGNI. 실제로 써보고 요구가 굳어진 뒤 확장. |

## 5. Architecture

### Phase 1 (MVP) 흐름

```
사용자: $ daily-report
         |
         v
+--------------------------+
| 1) data_collector        |
|   - terminal             |  --> ~/.zsh_history, ~/.bash_history, fish
|   - ai_sessions          |  --> ~/.cursor/, ~/.claude/, ~/.codex/
|   - jira                 |  --> Atlassian REST API
|   - confluence           |  --> Atlassian REST API
+--------------------------+
         |
         v
   ./data/raw/2026-04-30.json
         |
         v
+--------------------------+
| 2) report_generator      |
|   - prompt builder       |
|   - subprocess: AI CLI   |  --> claude / cursor-agent / codex
+--------------------------+
         |
         v
   ./data/drafts/2026-04-30.md
         |
         v
+--------------------------+
| 3) review_step           |
|   - 콘솔에 markdown 출력 |
|   - y/e/n 프롬프트       |
|   - e: $EDITOR 호출       |
+--------------------------+
         |
         v
   ./data/approved/2026-04-30.md
         |
         v
+--------------------------+
| 4) confluence_publisher  |
|   - REST API: page 생성  |
|   - parent page 아래에   |
+--------------------------+
         |
         v
   사내 Confluence
```

### Phase 2 (팀 종합) 흐름

```
[A의 PC]   [B의 PC]   [C의 PC]   [D의 PC]
   |          |          |          |
   |  각자 자기 raw data를 공유 저장소에 push
   |  (private GitHub repo or OneDrive sync 폴더)
   v          v          v          v
+--------------------------------------------------+
|  공유 저장소: team-data/{user}/{date}.json       |
+--------------------------------------------------+
                       |
                       v
            +-------------------------+
            | team_aggregator.py      |
            | - 4명 데이터 모음       |
            | - 진행률 (Jira sprint)  |
            | - 미팅 제안 (캘린더)    |
            | - 팀 우선순위 분석      |
            +-------------------------+
                       |
                       v
            팀 종합 보고서 → Confluence
            (또는 한 명이 review 후 게시)
```

## 6. 컴포넌트 상세

### 6.1 collectors/

각 collector는 **공통 인터페이스**를 따른다:

```python
class Collector(Protocol):
    name: str
    def collect(self, date: date, config: Config) -> CollectorResult: ...

@dataclass
class CollectorResult:
    items: list[dict]      # 정규화된 활동 항목들
    errors: list[str]      # 비치명적 실패 메시지
    duration_ms: int
```

| 모듈 | 핵심 동작 | 의존성 |
|---|---|---|
| `terminal_collector.py` | shell history 파싱. **target_date == today**면 incremental cursor + day filter. **target_date != today**면 cursor 무시, timestamp 있는 entry만 day-window. timestamp 없는 entry(= bash without HISTTIMEFORMAT)는 과거 모드에서 제외. | 표준 라이브러리만 |
| `ai_session_collector.py` | `~/.claude/projects/*/` (`*.jsonl`), `~/.cursor/projects/*/agent-transcripts/` (`*.txt` plain-text), `~/.codex/sessions/**/` (`*.jsonl`, response_item 신 포맷 + 옛 message 포맷) 스캔 → `target_date` 메시지의 user prompt + assistant summary 추출. Cursor txt는 메시지별 timestamp가 없어 file mtime을 day-window 기준으로 사용. | 표준 라이브러리만 |
| `jira_collector.py` | JQL: `assignee = currentUser() AND updated >= "{target} 00:00" AND updated < "{target+1d} 00:00"` (보고 대상일 day-window) | `atlassian-python-api` |
| `confluence_collector.py` | CQL: `contributor = currentUser() AND lastModified >= "{target} 00:00" AND lastModified < "{target+1d} 00:00"` | 같음 |

day-window는 모두 `REPORT_TZ`(default `Asia/Seoul`) 기준 자정~다음 자정. JQL/CQL의 datetime 문자열은 사용자 Atlassian profile timezone에서 해석되며, 보통 OS와 동일하게 KST로 설정돼 있다고 가정한다.

각 collector는 **실패해도 예외를 위로 던지지 않는다**. `errors` 리스트에만 담는다.

### 6.2 report_generator/

- `prompt_builder.py`: raw data를 markdown 섹션으로 정리한 prompt 작성. 보고서 템플릿(아래 11절) 포함.
- `ai_runner.py`: `subprocess.run`으로 AI CLI 호출. config에서 명령 + 인자 패턴 읽음.
  - 예: `claude -p "$PROMPT" --output-format text`
  - 또는: `cursor-agent --prompt-file prompt.md`
  - timeout 60초.
- 출력: markdown 문자열.

### 6.3 review/

- `cli_review.py`:
  1. `rich` 또는 단순 ANSI로 markdown을 콘솔에 렌더.
  2. `[y] 게시  [e] 에디터로 수정  [n] 취소  [r] 재생성` 프롬프트.
  3. `e` → `$EDITOR` 환경변수로 임시 파일 열기. 저장 후 다시 1번부터.
  4. `r` → AI 재호출 (예: 더 짧게, 다른 톤 등을 추가 prompt로).
  5. `n` → draft만 로컬에 저장하고 종료.
  6. `y` → publisher로 넘김.

### 6.4 publisher/

- `confluence_client.py`:
  - parent page id 아래에 새 page 생성.
  - **page 트리 구조**: `Daily Reports`(parent) → `{user_display_name}`(사용자별 polder page) → `YYYY-MM-DD`(일자별 child page).
  - 사용자별 폴더가 없으면 자동 생성. 같은 날짜 page가 이미 있으면 update(version 올림) + comment에 "재게시" 표시.
  - title: `YYYY-MM-DD` (사용자 폴더 안에 있어 사용자 이름 중복 X).
  - body: markdown → Confluence storage format 변환 (`atlassian-python-api`가 지원).
  - 실패 시 로컬 `./data/failed/` 폴더에 저장하고 다음 실행 때 retry.

### 6.5 cli.py

진입점. argparse로 옵션:

- `daily-report` — 오늘 보고서 작성·게시
- `daily-report --date 2026-04-29` — 과거 날짜 보고서. 단축 플래그(`--yesterday` 등)는 의도적으로 추가하지 않음(명시적 날짜가 헷갈림 적음).
- `daily-report --dry-run` — Confluence 게시는 skip, 콘솔 출력까지만
- `daily-report --regenerate` — 이미 있는 draft를 무시하고 다시 생성
- `daily-report --collect-only` — raw 데이터만 모으고 종료(디버깅용)
- `daily-report --check` — 환경 변수 + bash `HISTTIMEFORMAT` + (TODO) API 접근 검증

## 7. 데이터 흐름

```
오늘 18:00 사용자 명령
   |
   |--- config 로드 (.env)
   |--- collectors 4개 (병렬 실행, 각각 독립 try-catch)
   |       --> ./data/raw/2026-04-30.json
   |--- prompt builder
   |       --> ./data/prompts/2026-04-30.md (디버깅용 보존)
   |--- AI CLI subprocess
   |       --> ./data/drafts/2026-04-30.md
   |--- review loop (y/e/n/r)
   |       --> ./data/approved/2026-04-30.md
   |--- Confluence API call
   |       --> 게시된 page URL 기록
   v
완료 (총 ~1분)
```

## 8. 환경 변수 / 설정

`.env` 파일(개인별, gitignored):

```
# Atlassian Cloud (필수)
ATLASSIAN_BASE_URL=https://your-company.atlassian.net
[email protected]
ATLASSIAN_API_TOKEN=ATATT...

# Confluence (필수)
CONFLUENCE_SPACE_KEY=DAILY
CONFLUENCE_PARENT_PAGE_ID=12345678

# Jira (선택)
JIRA_PROJECT_KEYS=PROJ,INFRA  # 빈 값이면 모든 프로젝트

# AI CLI (필수)
AI_CLI=claude                  # claude | cursor-agent | codex
AI_CLI_PROMPT_FLAG=-p          # CLI마다 다름

# 사용자 표시
USER_DISPLAY_NAME=김철수
REPORT_LANGUAGE=ko             # ko | en, default ko

# 보고서 시간대 (선택, default Asia/Seoul)
REPORT_TZ=Asia/Seoul           # 하루 경계 / today 판정에 사용

# 데이터 보존 (선택)
DATA_DIR=./data
LOG_LEVEL=INFO
```

### 8.1 데이터 수집 범위 (day-window)

모든 collector는 `target_date` 기준 timezone-aware day-window `[target 00:00 KST, target+1d 00:00 KST)`로 데이터를 가져온다. 이 범위가 **보고서가 다루는 하루**의 정의다.

| 시나리오 | 동작 |
|---|---|
| `daily-report` (인자 없음) | `target_date = REPORT_TZ 기준 today`. 모든 collector는 today day-window. |
| `daily-report --date 2026-04-29` (어제 분 정정) | `target_date = 2026-04-29`. Jira/Confluence는 그 날짜 day-window. terminal/ai_session은 cursor 무시하고 timestamp filter only. |
| 작성일 ≠ 보고 대상일 | AI prompt에 두 날짜 모두 명시 + Confluence 페이지 본문 맨 위에 banner ("> **보고 대상**: 2026-04-29 (수) · **작성**: 2026-04-30 (목) · **작성자**: 홍길동"). 페이지 제목은 `target_date.isoformat()`로 일정. |

bash without `HISTTIMEFORMAT` 환경에서는 timestamp가 없어 과거 분 보고서에서 bash 명령이 모두 빠진다. 이걸 막기 위해 `daily-report --check`이 bash 환경에선 `HISTTIMEFORMAT` 설정 여부를 강제 검증한다(zsh/fish는 default로 timestamp가 붙어 통과).

검증: 첫 실행 시 `daily-report --check`로 환경 변수, API 접근, AI CLI 동작 확인.

## 9. 에러 처리

| 실패 지점 | 처리 |
|---|---|
| 개별 collector 실패 | 로깅 + `errors`에 추가. 보고서에 warning footer로 노출. |
| 모든 collector 실패 | 사용자에게 알림 + 진행 여부 묻기 (수동으로라도 보고서 작성 가능). |
| AI CLI timeout | 60초 후 raw 데이터를 그대로 markdown으로 정리(fallback) + 사용자에게 알림. |
| AI CLI 종료 코드 ≠ 0 | stderr 출력 후 raw fallback 모드로. |
| Confluence 게시 실패 | 로컬 `./data/failed/` 보존 + 다음 실행 시 retry queue. |
| 401 Unauthorized | "토큰이 만료됐습니다. .env 갱신 후 다시 실행" 명확한 에러 메시지. |
| 사용자가 `n` 취소 | draft만 로컬에 보존. 다음 실행에 영향 없음. |

## 10. 테스트 전략

- **단위 테스트**: 각 collector를 fixture(샘플 jsonl/JSON 응답)로 검증.
- **AI runner mock**: `subprocess`를 mock해서 다양한 출력·실패 케이스 테스트.
- **Confluence mock**: `requests-mock` 또는 `responses`로 API 응답 mock.
- **통합 테스트**: `--dry-run` 모드로 실제 Atlassian/AI CLI 호출까지 했다가 게시만 skip.
- **수동 시나리오**: 위 시나리오 A/B/C/D를 첫 릴리스 전에 직접 검증.
- **Lint/format**: `ruff`, `mypy --strict`.

## 11. 보고서 템플릿 (AI에 주는 prompt 안에 포함)

언어는 `.env`의 `REPORT_LANGUAGE`(default `ko`)에 따름. AI prompt에 명시: "한국어로 작성. 기술 용어는 영어 그대로 둬도 됨."

```markdown
# {date} / {user_display_name}

## 한 줄 요약
오늘 한 일을 1-2문장으로.

## 주요 작업
- 카테고리별로 정리. 예:
  - **Jira**: PROJ-123 "API 인증 리팩토링" 완료(상태 In Progress → Done), PROJ-150 코멘트 추가
  - **코드 작업**: 인증 미들웨어 5개 파일 수정, 통합 테스트 추가
  - **문서**: Confluence "API 인증 가이드" 페이지 신규 작성

## 사용한 AI 도구 / 학습
- Claude Code 세션: JWT 갱신 패턴, Refresh Token 보안 토론
- 학습 포인트: ...

## 블로커 / 도움 요청
- 없으면 생략

## 내일 우선순위 (스스로 제안)
1. ...
2. ...
3. ...

## 참고 데이터 (자동 첨부)
<details>
<summary>raw activity</summary>
- Jira: 3 issues, 5 comments
- Confluence: 1 page created
- AI sessions: 2 (Claude Code 1.5h, Cursor 30min)
- 셸 명령: 142
</details>
```

이 템플릿을 prompt에 포함시키면 보고서 형식이 일관되고, 사용자가 CLI에서 검토하기도 쉬움.

## 12. Phase 2 확장 계획

### 12.1 데이터 공유 메커니즘

- 옵션 A: **Private GitHub repo** — 4명이 자기 raw data를 commit & push. CI 권한 활용 가능.
- 옵션 B: **OneDrive 공유 폴더** — 회사가 이미 사용 중. sync 폴더에 자동 저장.
- 옵션 C: **Confluence attach** — Phase 1 보고서 페이지에 raw json 첨부. 검색은 안 됨.

→ Phase 2 시작 시 다시 brainstorming.

### 12.2 팀 종합 보고서

- `team_aggregator.py`: 4명 raw data를 모아 AI에게 종합 분석 요청.
- 분석 항목:
  - **진행률**: Jira sprint burndown, completed vs total points.
  - **미팅 제안**: 4명 캘린더에서 공통 빈 시간 + 주제 매칭(예: A와 B가 같은 이슈 작업 중 → 동기화 미팅 추천).
  - **팀 우선순위**: blocker가 걸린 이슈, 의존성이 길어지고 있는 이슈, deadline 가까운 항목.
- 한 명의 PC(혹은 누구든)가 `daily-report --team` 실행 → 같은 review 단계 → 종합 페이지 게시.

### 12.3 Microsoft 365 데이터 추가

- Power Automate flow 시도 (Outlook 메일/캘린더 → 로컬 파일/repo)
- 또는 Outlook 데스크톱 자동화 (윈도우는 win32com, 맥은 AppleScript)
- 또는 사용자 수동 입력 (review 단계 전에 묻기)

## 13. 위험 / 미해결 이슈

- **Atlassian API rate limit**: Jira/Confluence는 저빈도라 문제 없을 가능성. 4명 × 1회/일은 무시 수준.
- **AI CLI 결과 품질**: raw 데이터가 풍부하지 않은 날 보고서가 빈약할 수 있음. 템플릿 강화 + fallback 멘트로 완화.
- **셋업 가이드**: 4명이 각자 깔아야 하므로 OS별 가이드 필요. Mac launchd, Windows Task Scheduler, Linux cron — 그러나 수동 트리거이므로 cron 필수는 아님.
- **민감 정보 누출**: 셸 history와 AI session에 토큰·비밀번호가 들어갈 수 있음. collector 단계에서 정규식 기반 redaction 적용 (`AKIA[0-9A-Z]{16}`, `ATATT[A-Za-z0-9...]+`, `Bearer [A-Za-z0-9-_.]+`, `password=`, `api_key=` 등). 정규식 목록은 `src/daily_report/redact.py`로 분리해서 테스트.
- **AI session 위치**: Cursor/Claude/Codex는 버전마다 jsonl 위치가 바뀔 수 있음. Phase 1에서는 현재 위치 hard-code, 변경 감지 시 안내.
- **Phase 1 → Phase 2 전환 비용**: 데이터 공유 메커니즘이 새로 들어가면 schema 호환성을 유지해야 함. raw_data JSON schema를 처음부터 명시(다음 plan에서).

## 14. 성공 기준 (Phase 1 done_when)

- [ ] 4명 모두 자기 PC에서 `daily-report` 명령 한 줄로 보고서 작성 → 게시까지 완료된다.
- [ ] 5분 이내에 셋업 완료 (`pip install`, `.env` 작성, `--check` 통과).
- [ ] Jira / Confluence / 터미널 / AI session 4개 소스 모두 데이터가 보고서에 반영된다.
- [ ] 일부 소스가 실패해도 나머지 소스로 보고서가 작성된다.
- [ ] CLI 승인 단계에서 y/e/n/r이 모두 의도대로 동작한다.
- [ ] 7일 연속 4명 모두 게시해도 안정적이다 (drift, 토큰 만료, schema 깨짐 등 없이).
- [ ] 단위 테스트 커버리지 핵심 모듈 80% 이상.

## 15. Mission Spec 통합

이 워크스페이스에 mission-spec 도구가 있으므로, **Phase 1 시작 시 `mission.yaml`을 함께 작성**한다. 14절의 done_when 항목을 그대로 옮기고, 구현 진행 중 `/ms:eval`로 자동 평가. 이는 dogfooding 효과도 있음(mission-spec 자체 프로젝트가 옆에 있으므로).

## 부록: 디렉토리 구조 (제안)

```
daily-report/
├── docs/
│   └── specs/
│       └── 2026-04-30-pm-agent-design.md   (이 문서)
├── src/
│   └── daily_report/
│       ├── __init__.py
│       ├── cli.py
│       ├── config.py
│       ├── collectors/
│       │   ├── __init__.py
│       │   ├── base.py
│       │   ├── terminal.py
│       │   ├── ai_sessions.py
│       │   ├── jira.py
│       │   └── confluence.py
│       ├── generator/
│       │   ├── prompt.py
│       │   └── ai_runner.py
│       ├── review/
│       │   └── cli_review.py
│       └── publisher/
│           └── confluence.py
├── tests/
│   ├── collectors/
│   ├── generator/
│   ├── review/
│   ├── publisher/
│   └── fixtures/
├── data/                  # gitignored
│   ├── raw/
│   ├── prompts/
│   ├── drafts/
│   ├── approved/
│   └── failed/
├── .env.example
├── .gitignore
├── pyproject.toml
├── README.md
└── SETUP.md               # OS별 셋업 가이드
```

