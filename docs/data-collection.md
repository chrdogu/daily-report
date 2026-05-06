# Data Collection Reference

daily-report가 **어디서·무엇을·얼마나** 수집하고, 그중 **무엇이 보고서/Confluence/AI 호출에 들어가는지** 정리한 reference 문서. 새 데이터 소스를 추가하거나 privacy 검토할 때 여기부터 본다.

> 이 문서는 코드의 동작을 그대로 묘사한다. 코드가 바뀌면 같이 갱신할 것.

---

## 0. 빠른 요약

| Source | 위치 | 어떻게 자르나 | 보고서에 들어가는 것 | 안 들어가는 것 |
|---|---|---|---|---|
| **terminal** | `~/.zsh_history`, `~/.bash_history`, `~/.local/share/fish/fish_history` | today=incremental cursor + day filter / past=timestamp 있는 entry만 | redact() 거친 명령어 라인 | 명령어 출력, 환경변수 |
| **ai_sessions / claude** | `~/.claude/projects/**/*.jsonl` | 메시지별 timestamp가 target day인 것만 | summary + user prompt 첫 5개 (redact) | assistant 답변, tool call/result |
| **ai_sessions / cursor** | `~/.cursor/projects/<id>/agent-transcripts/<uuid>.txt` | 파일 mtime이 target day인 파일만 | user prompt 첫 5개 (redact) | assistant 답변, Thinking, tool call/result, 첨부 파일 |
| **ai_sessions / codex** | `~/.codex/sessions/<YYYY/MM/DD>/rollout-*.jsonl` | 메시지별 timestamp가 target day인 것만 | user prompt 첫 5개 (redact) | assistant 답변, reasoning(encrypted), token usage, event_msg |
| **jira** | Atlassian Cloud REST | JQL `assignee = currentUser() AND updated >= [target 00:00] AND updated < [+1d 00:00]` | issue key + summary + status + URL | 코멘트 본문, 첨부, worklog detail |
| **confluence** | Atlassian Cloud REST | CQL `contributor = currentUser() AND lastModified >= [target 00:00] AND lastModified < [+1d 00:00]` | page title + id + lastModified + URL | 페이지 본문, 코멘트 |

---

## 1. 공통 정책

### 1.1 Day-window

모든 collector는 `--date YYYY-MM-DD`로 들어온 `target_date`에 대해 `[target_date 00:00, target_date+1d 00:00)` 구간만 본다. 자정 경계 timezone은 환경 변수 **`REPORT_TZ`** (default `Asia/Seoul`).

- "오늘 작성"이면 (`target_date == today`) terminal collector만 incremental cursor를 함께 사용 (timestamp 없는 bash entry까지 잡기 위해).
- "정정 작성"이면 (`target_date != today`) terminal은 cursor 무시, **timestamp 있는 entry만** 잡는다. AI prompt에는 자동으로 "보고 대상일 ≠ 작성일" meta block이 들어가고, Confluence 페이지 본문 맨 위에는 banner가 prepend된다.

자세한 설계 근거는 `docs/specs/2026-04-30-pm-agent-design.md` §8.1.

### 1.2 Redact (시크릿 마스킹)

`src/daily_report/redact.py`가 메시지 본문(터미널 명령, AI prompt 본문)에 다음 패턴을 매칭하면 `[REDACTED:<type>]`로 치환:

| Type | 패턴 |
|---|---|
| `aws_access_key` | `AKIA[A-Z0-9]{16}` |
| `aws_secret_key` | 40자 base64 토큰 |
| `atlassian_token` | `ATATT…` |
| `github_token` | `gh[pousr]_…` |
| `openai_key` | `sk-…` |
| `bearer` | `Bearer <token>` |
| `kv_password` | `--password=…`, `passwd …` 등 |
| `kv_api_key` | `--api-key=…`, `secret=…` 등 |

> redact는 known pattern만 처리. 사내 secret 형식(예: 회사 jenkins token)이 다르면 못 잡으므로, **사용자 책임으로 review 단계에서 한번 더 본다**(접근 흐름 §3.1).

### 1.3 1차 데이터 보존 위치

```
data/
├── raw/<date>.json       # collector 결과 그대로 (디버깅용, 외부 전송 안 됨)
├── prompts/<date>.md     # AI 호출에 쓴 prompt 전문
├── drafts/<date>.md      # AI가 만든 초안
├── approved/<date>.md    # 사용자 승인 후 (banner prepended) — 이게 Confluence로 감
├── failed/<date>.md      # 게시 실패 시 보존
└── state/terminal.json   # incremental cursor (terminal collector)
```

**모두 로컬 파일.** Confluence 외에는 외부로 나가는 경로 없음.

---

## 2. Collector 상세

### 2.1 terminal — `src/daily_report/collectors/terminal.py`

#### 위치

| Shell | 기본 경로 | override |
|---|---|---|
| zsh | `~/.zsh_history` | `$HISTFILE` |
| bash | `~/.bash_history` | `$HISTFILE` |
| fish | `~/.local/share/fish/fish_history` | – |

`$SHELL` 환경 변수로 자동 감지. WSL/SSH 같은 특수 환경에서 다른 셸을 쓰면 `--shell` 같은 인자는 없으니 직접 `HISTFILE`로 지정.

#### 수집 가능한 raw 데이터

- 명령어 라인 (전체)
- timestamp (zsh `: <unix> :…;`, fish `when:`, bash는 **`HISTTIMEFORMAT`이 설정되어 있을 때만**)
- 명령어 결과/출력은 셸 history에 안 남으므로 **수집 자체 불가**

#### 조회 범위

- **today 모드** (`target_date == today`): `data/state/terminal.json`이 기록한 cursor 이후 entry만 본 뒤 그날 timestamp만 통과. cursor가 없거나 corrupt면 첫 실행으로 간주, 최근 `TERMINAL_FIRST_RUN_LIMIT`(default 100)개만.
- **past 모드** (`target_date != today`): cursor를 read도 update도 하지 않는다. timestamp 있는 entry 중 그날에 들어가는 것만. **timestamp 없는 entry는 통째로 버림** — bash without `HISTTIMEFORMAT`은 정확한 정정 보고서 불가, 그래서 `daily-report --check`이 실행 시점에 실패시킨다.

#### 보고서 본문에 들어가는 것

```
- terminal commands (N)
  $ git status
  $ pytest tests/
  $ codex --prompt-file prompts/...
```

`redact()`로 시크릿 패턴 마스킹 후 라인 join. 명령어 출력은 없음.

---

### 2.2 ai_sessions — `src/daily_report/collectors/ai_sessions.py`

세 도구를 한 collector가 함께 처리. 각 도구의 transcript 포맷이 다르므로 별도 정리.

#### Claude (Claude Code CLI)

- **위치**: `~/.claude/projects/<encoded-cwd>/<session-uuid>.jsonl`
- **파일에 들어있는 raw 데이터**: 메시지별 jsonl record
  ```json
  {"type":"summary","summary":"…","timestamp":"…"}
  {"type":"user","message":{"content":"…"},"timestamp":"…"}
  {"type":"assistant","message":{"content":"…"},"timestamp":"…"}
  ```
- **수집 정책**: 메시지별 `timestamp`가 day-window 안에 있는 것만.
- **추출**: `_extract_message`가 `summary` / `user` / `assistant`만 인식. tool call / system / 그 외 type은 무시.
- **보고서에 들어가는 것**: `summary`(있으면) + `user` 메시지 첫 5개. assistant 답변은 통째로 버림.

#### Cursor (Cursor Desktop)

- **위치**: `~/.cursor/projects/<workspace-id>/agent-transcripts/<uuid>.txt`
- **파일에 들어있는 raw 데이터** (plain text, JSON 아님):
  - 사용자 prompt 원문 (`<user_query>…</user_query>` wrap)
  - AI Thinking 블록 (`[Thinking] …`)
  - assistant 답변 본문
  - tool call (`[Tool call] Shell`, `[Tool call] Read` 등) 인자까지
  - tool result (Shell 출력, 파일 내용, 첨부 등)
  - IDE가 자동 첨부한 컨텍스트 (open files, system reminder)
- **수집 정책**: 메시지별 timestamp가 없으므로 **파일 mtime을 day-window 기준으로 사용**. 한 chat을 며칠에 걸쳐 쓰면 mtime이 마지막 수정일로만 남는다는 한계 있음(자세한 건 §4 약점).
- **추출**: `^user:$` / `^assistant:$` 토큰으로 turn 분리.
- **보고서에 들어가는 것**: `user` turn 첫 5개. assistant turn은 전부 버림 → **Thinking, 코드 dump, tool 결과는 절대 외부로 안 감**.

#### Codex (OpenAI Codex CLI)

- **위치**: `~/.codex/sessions/<YYYY>/<MM>/<DD>/rollout-<ts>-<uuid>.jsonl`
- **파일에 들어있는 raw 데이터**: jsonl. 한 메시지가 여러 record로 쪼개짐
  ```json
  {"type":"session_meta", …}
  {"type":"event_msg", "payload":{"type":"task_started", …}}
  {"type":"response_item",
    "payload":{"type":"message","role":"user",
      "content":[{"type":"input_text","text":"…"}]}}
  {"type":"response_item",
    "payload":{"type":"reasoning","encrypted_content":"…"}}
  {"type":"response_item",
    "payload":{"type":"message","role":"assistant",
      "content":[{"type":"output_text","text":"…"}]}}
  {"type":"event_msg","payload":{"type":"token_count", …}}
  ```
- **수집 정책**: top-level `timestamp`가 day-window 안에 있는 record만.
- **추출**: `response_item.payload.type == "message"` 인 것 중 `role in {user, assistant}`만 (developer/system은 instruction이라 제외). 옛 포맷(`type: "message"` 단일 record)도 backward-compat.
- **보고서에 들어가는 것**: user turn 첫 5개. assistant 답변, reasoning, encrypted content, token usage, rate limit 정보는 모두 버림.

#### 도구 공통: `_to_item` 변환 (보고서로 가는 단계)

`src/daily_report/collectors/ai_sessions.py`의 `_to_item`이 한 transcript당 다음 형태로 줄임:

```
title: <tool>: <session_uuid>
body : summary: <claude summary가 있으면>
       user prompts:
       - <첫 prompt redact>
       - <두번째>
       … (최대 5개)
extra: { tool, message_count, path }
```

> 즉 한 chat이 309 메시지여도 보고서엔 user 첫 5개 prompt + 카운트만.

---

### 2.3 jira — `src/daily_report/collectors/jira.py`

#### 위치
- API: `ATLASSIAN_BASE_URL` (예: `https://your-org.atlassian.net`)
- 인증: `ATLASSIAN_USER_EMAIL` + `ATLASSIAN_API_TOKEN` (Basic auth)
- 호출: `atlassian-python-api`의 `Jira.jql()`

#### 조회 범위 (JQL)

```sql
assignee = currentUser()
  AND updated >= "{target_date} 00:00"
  AND updated <  "{target_date+1} 00:00"
  [AND project in ({JIRA_PROJECT_KEYS})]   -- env로 지정 시
ORDER BY updated DESC
```

- `currentUser()` = `ATLASSIAN_USER_EMAIL`로 인증한 본인.
- `JIRA_PROJECT_KEYS=ABC,DEF`로 프로젝트 좁힐 수 있음(없으면 모든 프로젝트).
- limit 50.

#### 가져오는 필드

`fields="summary,status,updated"`만 요청. 즉 백엔드에서 다음만 받음:
- `key` (예: `ABC-123`)
- `fields.summary`
- `fields.status.name`
- `fields.updated`

코멘트 본문, attachment, worklog detail, description은 **요청 자체를 안 함** → 네트워크에도 안 흐름.

#### 보고서 본문

```
- ABC-123: 로그인 버그 수정
  status: In Progress
  (https://your-org.atlassian.net/browse/ABC-123)
```

---

### 2.4 confluence — `src/daily_report/collectors/confluence.py`

#### 위치
- 같은 Atlassian Cloud, 같은 인증 토큰.
- 호출: `atlassian-python-api`의 `Confluence.cql()`

#### 조회 범위 (CQL)

```sql
type = page
  AND contributor = currentUser()
  AND lastModified >= "{target_date} 00:00"
  AND lastModified <  "{target_date+1} 00:00"
ORDER BY lastModified DESC
```

- limit 50.

#### 가져오는 필드

CQL 결과의 `content.id`, `content.title`, `content._links.webui`, `lastModified`. **페이지 본문은 fetch 안 함**.

#### 보고서 본문

```
- 프로젝트 X 설계 문서
  page id: 3083370559, lastModified: 2026-05-06T00:32:23.000Z
  (https://your-org.atlassian.net/wiki/spaces/.../pages/3083370559)
```

---

## 3. AI prompt 구성

### 3.1 전체 흐름

```
collectors/*.collect()  → CollectorResult{items, errors}
                            ↓
generator/prompt.py: build_prompt(...)
                            ↓ data/prompts/<date>.md (저장)
generator/ai_runner.py: run_ai(cli=$AI_CLI, prompt_flag=$AI_CLI_PROMPT_FLAG)
                            ↓ data/drafts/<date>.md (저장)
review/cli_review.py: 사용자 review (y/e/r/n)
                            ↓ data/approved/<date>.md (banner prepended)
publisher/confluence.py: ConfluencePublisher.publish()
                            ↓ Atlassian Cloud (HTTPS)
```

### 3.2 prompt 구조 (`build_prompt`)

```
다음은 한 개발자의 하루 활동 raw data입니다. 이를 바탕으로 아래 템플릿 형식의 markdown 보고서를 작성해주세요.
한국어로 작성해주세요. 기술 용어는 영어 그대로 둬도 됩니다.
사실에 없는 내용을 만들어내지 말 것. 데이터가 부족하면 그렇게 명시.

[=== 보고 대상 ===                      ← target_date != today일 때만 포함
보고 대상일: 2026-05-05 (화)
작성일    : 2026-05-06 (수)
…]

=== 템플릿 ===
# {date} / {user}
## 한 줄 요약
…
## 주요 작업
…
## 사용한 AI 도구 / 학습
…
## 블로커 / 도움 요청
…
## 내일 우선순위 (스스로 제안)
1. ...

=== Raw Data ===
## terminal
- terminal commands (N)
  $ …

## ai_sessions
- cursor: <uuid>
  user prompts:
  - …
- codex: <session>
  user prompts:
  - …

## jira
- ABC-123: …
  status: …

## confluence
- …

[## 수집 오류 (참고)                    ← 에러 있을 때만
- jira: 401 Unauthorized
- …]
```

언어는 `REPORT_LANGUAGE=en`으로 영어 prompt/템플릿 사용 가능.

### 3.3 AI 호출

`AI_CLI`가 default `claude` (없으면 fallback). 환경 예:
```env
AI_CLI=codex
AI_CLI_PROMPT_FLAG=exec   # 또는 --prompt-file 등 도구별
AI_CLI_TIMEOUT_S=180
```

호출 방식: stdin에 prompt를 넣거나 `--prompt-file`로 임시 파일 경로를 넘긴다. AI 표준출력의 markdown을 그대로 draft로 받음.

호출 실패/타임아웃 시 `fallback_markdown(prompt, error)`로 raw data 그대로 markdown 변환 → 사용자가 직접 다듬도록 review로 넘김.

### 3.4 Banner (게시 직전)

`target_date != today`이면 markdown 맨 위에 한 줄 prepend:

```
> **보고 대상**: 2026-05-05 (화) · **작성**: 2026-05-06 (수) · **작성자**: 조수림
```

같은 날이면 `> 작성: 2026-05-06 (수) · 작성자: 조수림`만 들어간다.

---

## 4. 외부로 나가는 것 / 안 나가는 것

| 데이터 | 어디로 가나 |
|---|---|
| terminal 명령어 (redact 후) | AI CLI(local) → Confluence |
| AI session user prompt 첫 5개 (redact 후) | AI CLI(local) → Confluence |
| jira issue key/summary/status | AI CLI(local) → Confluence |
| confluence page title/id/url | AI CLI(local) → Confluence |
| **AI session assistant 답변** | ❌ 어디에도 안 감 |
| **cursor Thinking / tool call / 코드 dump** | ❌ 어디에도 안 감 |
| **codex reasoning(encrypted)** | ❌ 어디에도 안 감 |
| **jira 코멘트/첨부/worklog** | ❌ 요청 자체를 안 함 |
| **confluence 페이지 본문/코멘트** | ❌ 요청 자체를 안 함 |
| **메일/Teams 일정/메시지** | ❌ Phase 1에는 collector 없음 |

> "AI CLI(local)" = 로컬에서 호출하는 codex/claude/cursor-agent. 이 도구는 자체적으로 OpenAI/Anthropic API를 호출하므로, 그쪽으로 prompt가 흐르는 건 **각 도구의 정책에 따른다** (해당 도구가 회사에서 이미 승인된 도구라는 전제).

---

## 5. 알려진 약점

- **cursor mtime 기반 day filter**: 같은 chat을 여러 날 사용하면 mtime은 마지막 수정일로 통일됨. 정정 보고서에서 cursor 활동 일부 누락 가능. 회피책: 매일 새 chat을 시작.
- **bash without HISTTIMEFORMAT**: 과거 보고서에서 그날의 셸 명령이 통째로 누락. `daily-report --check`이 실행 시점에 차단함.
- **redact는 known pattern**: 사내 고유 토큰 형식은 못 잡을 수 있음. 사용자가 review 단계(`y/e/r/n`)에서 한 번 보는 게 마지막 안전망.
- **JQL/CQL의 datetime은 사용자 profile timezone**: Atlassian 사용자 profile tz와 OS tz가 같다고 가정. 다르면 day-window가 1시간/하루 단위로 어긋날 수 있음.

---

## 6. 조정 포인트 (자주 바꾸는 곳)

| 바꾸고 싶은 것 | 코드 위치 |
|---|---|
| AI session에서 user prompt N개로 늘리기 | `_to_item` 안의 `user_msgs[:5]` |
| AI session에 assistant 답변 첫 줄 포함 | `_to_item`에 `assistant_msgs` 추가 |
| 특정 AI 도구 끄기 (예: cursor) | `AiSessionCollector` 생성자의 `roots`에서 제거, 또는 `_default_roots` 수정 |
| Jira 필드 더/덜 가져오기 | `JiraCollector.collect`의 `fields="..."` |
| Confluence 페이지 본문도 가져오기 | `ConfluenceCollector` 에 `client.get_page_by_id` 추가 (privacy 영향 큼) |
| redact 패턴 추가 | `src/daily_report/redact.py`의 `_PATTERNS` |
| prompt 템플릿 / 섹션 추가 | `src/daily_report/generator/prompt.py` |
| terminal first-run limit | env `TERMINAL_FIRST_RUN_LIMIT` |
| AI 호출 timeout | env `AI_CLI_TIMEOUT_S` |
| 자정 경계 timezone | env `REPORT_TZ` |

---

## 7. Phase 2에서 추가될 소스 (참고)

- 메일 / Teams 일정·채팅 (Microsoft Graph API, 별도 OAuth 필요)
- Git commit log / PR (단, Jira-linked는 이미 Jira로 잡힘)
- 팀 단위 통합 보고서 (개인 보고서를 Confluence에서 다시 모아 PM 1편 생성)

이들은 본 문서가 아닌 별도 phase 2 plan에서 다룬다.
