<h1 align="center">moodcut</h1>

<p align="center">
  <a href="README.md">English</a> &middot; <strong>한국어</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-black?style=flat" alt="MIT 라이선스">
  <img src="https://img.shields.io/badge/python-3.9%2B-black?style=flat" alt="Python 3.9 이상">
  <img src="https://img.shields.io/badge/Claude%20Code%20%C2%B7%20Codex-agent%20skill-black?style=flat" alt="Claude Code와 Codex용 에이전트 스킬">
  <a href="https://github.com/cherr0/moodcut/actions/workflows/test.yml"><img src="https://github.com/cherr0/moodcut/actions/workflows/test.yml/badge.svg" alt="시험"></a>
</p>

<p align="center">
  <strong>moodcut</strong>은 캐릭터 그림 한 장으로 그 캐릭터의 감정 표현을 모아 투명 PNG로 뽑습니다.
  감정마다 따로 요청하지 않고 <em>시트 한 장</em>에 전부 그리게 한 뒤 칸을 잘라 냅니다.
  감정 아홉 장이 이미지 요청 한 번입니다.
</p>

<img src="docs/assets/demo.gif" width="100%" alt="참조 그림 한 장이 이미지 요청 한 번을 거쳐 아홉 컷이 그려진 시트가 되고, 투명 PNG 아홉 장으로 잘리는 흐름">

<p align="center">
  <sub>위 캐릭터와 감정 아홉 장은 moodcut이 실제로 만든 것입니다. 이미지 요청 1번, 68초.</sub>
</p>

## 요청이 한 번인 이유

감정 아홉 개를 하나씩 시키면 요청도 아홉 번입니다. moodcut은 격자로 한 번 시키고 자르는 일을 직접 합니다.

<img src="docs/assets/sheet.jpg" width="420" alt="같은 캐릭터 아홉 컷이 3×3 격자로 그려진 시트 한 장">

| 감정 수 | 격자 | 이미지 요청 |
|---|---|---|
| 9 | 3×3 | 1 |
| 12 | 3×3 | 2 (9 + 3) |
| 12 | 4×3 | 1 |

다시 뽑을 때도 같습니다. 떨어진 감정만 작은 시트 한 장에 모읍니다. 자르기가 잘못된 경우라면 `split`이 이미 받아 둔 시트를 다시 자르므로 요청이 아예 나가지 않습니다.

보내기 전에 요청 수와 비용이 나가는 곳을 보여 주고 승인을 기다립니다. 승인한 뒤 설정을 바꾸면 보내지 않고 멈춥니다. 무료로 승인한 요청이 유료로 나가는 일을 막기 위해서입니다.

## 설치

```bash
git clone https://github.com/cherr0/moodcut && cd moodcut
./install.sh
```

Claude Code(`~/.claude/skills/moodcut`)와 Codex(`~/.agents/skills/moodcut`) 양쪽에 복사합니다.

<details>
<summary>한쪽만 설치하거나, 복사 대신 링크 걸기</summary>

```bash
./install.sh --claude          # Claude Code만
./install.sh --codex           # Codex만
./install.sh --link            # 이 클론으로 심볼릭 링크. git pull이 곧 갱신이 된다
./install.sh --yes             # 묻지 않고 덮어쓰기
```

</details>

필요한 것은 Python 3.9 이상, Pillow, numpy입니다.

```bash
python3 -m pip install pillow numpy
```

## 연결

연결이 없으면 아무것도 생성하지 않습니다. 중간에 실패하는 대신 멈추고 연결 방법을 알려 줍니다.

| 연결 | 준비 | 비용이 나가는 곳 | 상태 |
|---|---|---|---|
| **ChatGPT 구독** | Codex CLI 설치 후 ChatGPT 계정으로 `codex login` | 계정의 이미지 생성 한도 | 실측 2026-11-28: 감정 9개, 1199×1312 투명 PNG, 요청 1번 68초, 9칸 전부 통과 |
| **OpenAI 크레딧** | `OPENAI_API_KEY` | 요청마다 요금 | 구현했으나 실제 호출은 한 적 없음 |
| **Gemini 크레딧** | `GEMINI_API_KEY`와 모델 이름 | 요청마다 요금 | 구현했으나 실제 호출은 한 적 없음 |
| **mock** | 없음 | 없음 | 가짜 시트. 흐름을 비용 없이 따라가 볼 때 |

고른 연결이 막혀도 다른 연결로 넘어가지 않습니다. 구독이 막혔다고 크레딧으로 넘어가면 돈이 나가기 때문에 그냥 멈춥니다. ChatGPT 무료 플랜은 이미지 생성을 쓸 수 없습니다. 자세한 설정은 [`skills/moodcut/guide/connect.md`](skills/moodcut/guide/connect.md)에 있습니다.

## 동작 방식

1. **작업 폴더를 만듭니다.** `setup`이 빈 칸만 있는 `character.json`을 씁니다. 에이전트가 이름, 지킬 특징, 연결을 한 번에 묻습니다.
2. **계획을 세웁니다.** `plan`이 감정을 시트로 나누고 요청 수와 비용을 알려 줍니다. 아직 아무것도 보내지 않습니다.
3. **승인하고 생성합니다.** `make --approve N`이 승인한 시트만 하나씩 보내고, 받는 대로 자르고 검수합니다.
4. **검수합니다.** 자동 검수가 투명도, 격자, 잘림 문제를 잡습니다. 캐릭터가 그대로인지, 감정이 읽히는지는 에이전트가 모음 그림을 보고 판정합니다.
5. **되살립니다.** `split`은 이미 받은 시트를 공짜로 다시 자릅니다. `retry`는 떨어진 감정만 작은 시트에 모아 다시 승인을 받습니다.

## 명령

모든 명령은 작업 폴더를 첫 인자로 받고 JSON 하나를 출력합니다.

```bash
M=~/.claude/skills/moodcut/scripts/moodcut.py
python3 $M setup ./work --sample
python3 $M set ./work connection '"mock"'
python3 $M plan ./work               # 요청 수와 비용
python3 $M make ./work --approve 1   # 승인한 수만큼만 보낸다
python3 $M preview ./work
```

| 명령 | 하는 일 |
|---|---|
| `connect` | 쓸 수 있는 연결과, 고른 연결을 고치는 방법 |
| `setup` | 작업 폴더를 만들고 빈 칸을 알려 준다 |
| `set` | 설정 한 칸을 바꾼다. 값은 JSON |
| `plan` | 감정을 시트로 나누고 요청 수와 비용을 낸다 |
| `make` | 승인한 시트를 보내고 자르고 검수한다 |
| `split` | 이미 받은 시트를 다시 자른다. 이미지 요청 없음 |
| `fail` | 사람의 판정을 기록한다 |
| `retry` | 떨어진 감정으로 작은 시트 하나를 계획한다 |
| `single` | 감정 하나를 캔버스 전체에 크게 |
| `preview` | 통과한 것을 한 장에 모은다 |
| `status` | 감정별 상태와 지금까지 쓴 요청 수 |
| `cleanup` | 이 폴더가 만든 Codex 세션 기록을 찾는다. `--yes`라야 지운다 |

에이전트에서는 이걸 직접 치지 않습니다. *"moodcut으로 이 캐릭터 감정 세트 만들어 줘"*라고 말하고 질문에 답하면 됩니다.

## 구도

표정과 자세만 적으면 아홉 장이 전부 같은 정면 전신으로 돌아옵니다. 처음 실측했을 때 실제로 그랬습니다.

![같은 캐릭터의 다섯 컷: 측면, 3/4 돌아선, 상반신 컷, 위에서, 아래에서](docs/assets/framing.jpg)

그래서 감정마다 카메라도 함께 적습니다. 각도, 거리, 크롭입니다. 한 세트에 정면, 로우앵글, 하이앵글, 측면, 3/4, 상반신 컷이 섞입니다. 반대로 메신저 스티커처럼 전부 같은 크기와 각도가 필요하면 `framing`을 `uniform`으로 둡니다.

함정이 하나 있습니다. `features`에 "모든 그림에서 똑같이"라고 못 박으면 모델이 측면을 그릴 수 없습니다. 측면에서는 눈이 둘이 아니라 하나만 보이기 때문입니다. moodcut은 그 문장을 풀어 주고, 각도가 바뀌면 얼굴이 어떻게 되는지를 따로 알려 줍니다.

## 결과 폴더

```
work/
  character.json   설정
  sheets/          받은 시트 원본과 보낸 프롬프트
  out/             감정별 투명 PNG
  outlined/        흰 외곽선판. `outline`을 켰을 때
  review/          모음 그림과 떨어뜨린 것
  log.jsonl        요청과 결과 기록. 중간에 멈춰도 여기서 이어 간다
```

## 검수

시트마다 진짜 알파 채널인지, 투명 대신 체크무늬를 그려 넣지 않았는지, 그림 수가 맞는지 봅니다. 칸마다 비었는지, 그림이 둘 이상인지, 잘렸는지, 너무 작은지, 다른 칸과 거의 같은지 봅니다.

그림 수가 어긋난 시트는 칸별이 아니라 통째로 떨어집니다. 그림이 하나 빠지면 감정 이름이 한 칸씩 밀리고, 이름이 틀린 세트는 없느니만 못하기 때문입니다.

검수가 일부러 판정하지 않는 것은 캐릭터가 살아남았는지와 감정이 읽히는지입니다. 그건 에이전트가 모음 그림을 보고 [`skills/moodcut/guide/review.md`](skills/moodcut/guide/review.md) 기준으로 봅니다. `fail`로 내린 판정은 존중합니다. 다시 잘라도 그 그림이 조용히 되살아나지 않습니다.

## 예시

이 레포에 들어 있는 테스트 캐릭터로 뽑은 기본 프리셋 `basic-9`의 아홉 장입니다.

![평온, 기쁨, 슬픔, 화남, 놀람, 당황, 생각 중, 지침, 뿌듯](docs/assets/hero.jpg)

<img src="skills/moodcut/sample/test-character.png" width="120" align="right" alt="테스트 캐릭터 Pip">

테스트 캐릭터 Pip은 이 레포의 스크립트가 그립니다. 권리 걱정 없이 전체 흐름을 돌려 볼 수 있습니다. `setup --sample`이 알아서 준비해 줍니다.

## 자주 묻는 것

**한 장이 얼마나 큰가요?** 시트를 칸 수로 나눈 만큼입니다. 실측한 판에서는 칸마다 그림이 200~340px였습니다. 인쇄가 아니라 화면에 쓰는 크기입니다. 하나를 크게 써야 하면 `single`이 캔버스 전체를 줍니다.

**모델이 그림 수를 틀리면요?** 그 시트는 통째로 떨어지고 `out/`에는 아무것도 들어가지 않습니다. `retry`가 그 감정들을 새 시트에 올립니다. 감정당 두 번까지입니다.

**검수 기준을 나중에 바꿀 수 있나요?** 됩니다. 비용도 들지 않습니다. `split --min-px <수>`가 이미 받아 둔 시트를 다른 기준으로 다시 자릅니다.

**캐릭터가 일관되게 나오나요?** 이미지 모델에 달렸습니다. `features`가 구체적일수록 잘 지켜집니다. 생성된 그림을 다음 참조로 넘기지 마세요. moodcut은 늘 원본을 보냅니다.

**크레딧 연결은 되나요?** 공개된 요청과 응답 형식에 맞춰 구현했지만, 둘 다 실제로 호출해 본 적은 없습니다. 실측이 있는 것은 구독 경로입니다.

## 권리

- 본인에게 권리가 있거나 허락받은 캐릭터만 쓰세요.
- 실존 인물은 본인 동의가 있을 때만 다룹니다.
- 기존 작품의 캐릭터나 화풍을 흉내 내지 않습니다.
- 결과물을 팔 수 있는지는 이 레포가 아니라 연결한 이미지 서비스의 약관이 정합니다.

## 라이선스

MIT. [LICENSE](LICENSE)를 보세요.
