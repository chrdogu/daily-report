# 셋업 가이드

각자 자기 PC에서 한 번 셋업한다. 1회 30분 정도.

## 1. 사전 준비

- Python 3.11+ 설치
  - **Mac**: `brew install [email protected]`
  - **Linux**: `sudo apt install python3.11 python3.11-venv` (Ubuntu/Debian) 등
  - **Windows**: [python.org](https://www.python.org/downloads/) 또는 `winget install Python.Python.3.11`
- AI CLI 중 하나가 PATH에 있어야 함:
  - `claude` (Claude Code) — `which claude` 로 확인
  - `cursor-agent` (Cursor) — `which cursor-agent`
  - `codex` (OpenAI Codex CLI)
- **bash 사용자**: `HISTTIMEFORMAT`을 활성화 (아래 1.1 참고). `daily-report --check`이 이 항목을 강제 검증한다.

### 1.1 bash 사용자: `HISTTIMEFORMAT` 활성화

bash history는 default로 timestamp가 안 붙는다. 그러면 어제 분 보고서(`daily-report --date YYYY-MM-DD`)에서 그날 친 명령을 분리할 수 없어 daily-report가 통째로 누락한다. `~/.bashrc`(또는 `~/.bash_profile`)에 추가:

```bash
export HISTTIMEFORMAT="%Y-%m-%d %H:%M:%S "
```

저장 후 새 터미널을 연다. **이미 누적된 history에는 timestamp가 안 붙는다** — 활성화 후 새로 친 명령부터 day-window가 정확히 적용된다. 며칠은 지나야 과거 분 보고서가 비어 보이지 않는다.

zsh, fish 사용자는 default로 timestamp가 붙어 추가 셋업 불필요.

## 2. Atlassian API token 발급

1. https://id.atlassian.com/manage-profile/security/api-tokens 접속
2. "Create API token" 클릭
3. 라벨 입력 (예: `daily-report`)
4. 생성된 토큰 복사 — **다시 볼 수 없으니 즉시 .env에 저장**

## 3. Confluence Space 준비 (한 번만, 한 명이 대표로)

1. 사내 Confluence에서 새 Space 생성. 예: `Daily Reports` (key: `DAILY`).
2. Space 안에 부모 페이지 생성. 예: 제목 `Reports`.
3. 부모 페이지 URL에서 `pageId=...` 부분 복사.
   - 예: `.../wiki/spaces/DAILY/pages/12345678/Reports` → `12345678`
4. 4명을 Space에 invite, 부모 페이지를 watch 등록.

## 4. 저장소 clone & 설치

```bash
git clone <repo-url> daily-report
cd daily-report
python -m venv .venv
```

OS별 venv 활성화:

| OS | 명령 |
|---|---|
| Mac/Linux | `source .venv/bin/activate` |
| Windows (PowerShell) | `.venv\Scripts\Activate.ps1` |
| Windows (cmd) | `.venv\Scripts\activate.bat` |

설치:

```bash
pip install -e ".[dev]"
```

## 5. .env 작성

```bash
cp .env.example .env
```

다음 값을 본인 환경에 맞게 채운다:

```
ATLASSIAN_BASE_URL=https://your-company.atlassian.net
[email protected]
ATLASSIAN_API_TOKEN=ATATT_위에서_복사한_토큰
CONFLUENCE_SPACE_KEY=DAILY
CONFLUENCE_PARENT_PAGE_ID=12345678
JIRA_PROJECT_KEYS=PROJ,INFRA          # 비우면 모든 프로젝트
AI_CLI=claude                         # 본인이 쓰는 CLI
AI_CLI_PROMPT_FLAG=-p                 # CLI마다 다름. 아래 표 참고
USER_DISPLAY_NAME=홍길동
REPORT_LANGUAGE=ko
REPORT_TZ=Asia/Seoul                  # default. 하루 경계 / today 판정에 사용
```

### AI CLI flag 참고표

| CLI | 명령 | flag |
|---|---|---|
| Claude Code | `claude` | `-p` |
| Cursor Agent | `cursor-agent` | `--prompt` |
| Codex | `codex` | `exec` (호출 방식 다름, 추후 별도) |

## 6. 동작 확인

```bash
daily-report --check
```

다음과 비슷한 출력이 나오면 OK:

```
config OK
  base_url: https://your-company.atlassian.net
  ai_cli  : claude
  tz      : Asia/Seoul
```

bash + `HISTTIMEFORMAT` 미설정인 경우 다음과 같이 fail한다 (위 1.1 참고하여 `~/.bashrc`에 export 후 새 터미널을 연다):

```
환경 점검 실패:
bash 환경에서 HISTTIMEFORMAT이 설정되어 있지 않습니다.
...
```

## 7. 첫 보고서 작성

```bash
daily-report
```

흐름:

1. 5초 정도 데이터 수집 (콘솔에 진행 표시)
2. AI 호출 (~30초)
3. markdown 미리보기 출력
4. `y/e/r/n` 프롬프트
5. 승인하면 Confluence에 게시 + URL 출력

## 8. 매일 사용

매일 일 마칠 때 터미널에서 `daily-report` 입력. 끝.

### (선택) 매일 알림 자동화

수동 트리거가 default지만, 잊지 않도록 알림은 자동화할 수 있다:

#### Mac (launchd)

`~/Library/LaunchAgents/com.user.dailyreport-reminder.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
  <dict>
    <key>Label</key><string>com.user.dailyreport-reminder</string>
    <key>ProgramArguments</key>
    <array>
      <string>/usr/bin/osascript</string>
      <string>-e</string>
      <string>display notification "daily-report 잊지 마세요" with title "Daily Report"</string>
    </array>
    <key>StartCalendarInterval</key>
    <dict>
      <key>Hour</key><integer>18</integer>
      <key>Minute</key><integer>0</integer>
    </dict>
  </dict>
</plist>
```

`launchctl load ~/Library/LaunchAgents/com.user.dailyreport-reminder.plist`

#### Linux (cron + notify-send)

```
0 18 * * * DISPLAY=:0 notify-send "Daily Report" "daily-report 잊지 마세요"
```

#### Windows (Task Scheduler)

작업 스케줄러 → 작업 만들기 → 트리거: 매일 18:00 → 동작: `msg %username% daily-report 잊지 마세요`

## 9. 문제 해결

| 증상 | 원인 / 해결 |
|---|---|
| `daily-report: command not found` | venv 활성화 안 됨. `source .venv/bin/activate` |
| `ConfigError: 필수 환경 변수 누락` | `.env` 파일 누락 또는 위치가 다름. 현재 디렉토리에 `.env` 있어야 함 |
| `환경 점검 실패: HISTTIMEFORMAT...` | bash인데 timestamp 미설정. 위 1.1 참고. zsh/fish는 자동 통과. |
| `jira: 401 Unauthorized` | API token 만료. 새로 발급 후 `.env` 갱신 |
| `AI CLI not found: claude` | AI CLI가 PATH에 없음. `which claude` 확인 |
| `confluence: 403 Forbidden` | Space 권한 없음. 관리자가 invite 필요 |
| `confluence_publisher: 502 Bad Gateway` | 일시적. `data/failed/`에 저장됨. 나중에 retry |
| 어제 분 보고서가 비어 있다 | bash without HISTTIMEFORMAT은 과거 entry를 분리 못함. 1.1 활성화 후 며칠 지난 시점부터 정상 동작 |
