# 연결

생성은 연결이 있어야 돌아간다. 설정의 `connection`에 하나를 적는다. 실패해도 다른 연결로 넘어가지 않는다.

| 연결 | 준비 | 비용 | 투명 배경 | 시험 상태 |
|---|---|---|---|---|
| `subscription` | Codex CLI 설치, `codex login`으로 ChatGPT 로그인 | ChatGPT 계정 이미지 생성 한도에서 차감 | 지원 | README의 연결 표 참고 |
| `openai` | `OPENAI_API_KEY` | 요청마다 요금 | `gpt-image-1` 계열 모델이면 지원, 아니면 단색 배경 후 빼기 | 실제 호출 시험 안 함 |
| `gemini` | `GEMINI_API_KEY`, `credit.gemini_model` | 요청마다 요금 | 미지원, 단색 배경 후 빼기 | 실제 호출 시험 안 함 |
| `mock` | 없음 | 없음 | 지원 | 시험용 |

## GPT 구독

1. Codex CLI를 설치한다: https://developers.openai.com/codex/cli
2. 터미널에서 `codex login`을 실행하고 ChatGPT 계정으로 로그인한다.
3. `codex login status`에 ChatGPT가 보이면 준비가 끝난다.

ChatGPT 무료 플랜은 이미지 생성을 쓸 수 없다. 한도는 계정 단위라 요청을 동시에 여러 개 보내도 빨라지지 않는다. moodcut은 시트를 하나씩 순서대로 보낸다.

moodcut은 이 연결로 생성할 때 `OPENAI_API_KEY` 같은 키 변수를 하위 프로세스에서 지운다. 구독으로 고른 생성이 크레딧 과금으로 새지 않게 하려는 것이다.

결과 크기는 Codex 내장 이미지 도구가 정하고, 대략 1024~1536px다. 실측(2026-11-13)에서는 3×3 시트가 1286×1223px로 나왔고 칸 하나의 그림이 210~340px였다. 감정 9개가 요청 1번, 63초였다.

생성한 세션 기록이 `~/.codex/sessions`에 시트 한 장당 2MB 안팎 쌓인다. `cleanup <작업 폴더>`가 이 작업 폴더에서 만든 스레드의 기록만 찾아 목록으로 보여 주고, `--yes`를 붙여야 지운다. 성공한 요청뿐 아니라 실패한 요청의 기록도 찾는다. 스레드 id 모양이 이상하면 지우지 않고 `skipped_threads`로 보고한다. 다른 작업의 기록은 건드리지 않는다.

## 크레딧 (OpenAI, Gemini)

키는 환경변수 또는 작업 폴더의 `.env` 파일에 둔다.

```
OPENAI_API_KEY=...
GEMINI_API_KEY=...
```

`.env`는 공개 저장소에 올리지 않는다. moodcut은 키 값을 출력하거나 기록하지 않는다.

- OpenAI 모델은 `credit.openai_model`(기본 `gpt-image-1`)로 바꾼다.
- Gemini는 이미지 생성을 지원하는 모델 이름을 `credit.gemini_model`에 적어야 한다.
- 요금은 각 서비스의 요금표를 따른다. moodcut은 요청 횟수만 보여 준다.

## mock

비용 없이 자르기와 검수까지 흐름을 돌려 보는 시험 연결이다. 참조 그림을 뒤집고 기울여 격자에 배치한 가짜 시트를 만든다. 감정 표현은 바뀌지 않는다.

mock으로 돌려 본 뒤 실제 연결로 바꾸면, `plan`이 mock 결과를 세지 않고 감정을 전부 다시 계획한다. `out/`의 mock PNG도 새 결과로 덮인다. 둘을 섞고 싶지 않으면 새 작업 폴더에서 시작한다.
