# moodcut

캐릭터 그림 한 장을 넣으면 그 캐릭터의 감정 표현 여러 장이 투명 PNG로 나옵니다. Claude Code와 Codex에서 말로 시켜 씁니다.

![참조 한 장이 이미지 요청 한 번을 거쳐 투명 PNG 아홉 장이 되는 흐름](docs/assets/demo.gif)

위 GIF에 나오는 캐릭터와 감정 아홉 장은 moodcut이 실제로 만든 것입니다. 이미지 요청 1번, 68초가 걸렸습니다.

## 왜 요청이 적게 드나

감정마다 이미지를 한 번씩 요청하지 않습니다. 감정 여러 개를 한 장의 시트에 격자로 그리게 하고, 받은 시트를 칸별로 잘라 냅니다.

<img src="docs/assets/sheet.jpg" width="420" alt="3×3 격자에 감정 아홉 개가 그려진 시트 한 장">

이 시트 한 장이 요청 한 번입니다.

| 감정 수 | 격자 | 요청 수 |
|---|---|---|
| 9 | 3×3 | 1 |
| 12 | 3×3 | 2 (9개 + 3개) |
| 12 | 4×3 | 1 |

다시 뽑을 때도 떨어진 감정만 모아 작은 시트 한 장으로 요청합니다. 생성 전에는 요청 수와 비용이 나가는 곳을 보여 주고 승인을 받습니다. 승인한 뒤 설정을 바꾸면 요청을 보내지 않고 멈춥니다. 무료로 승인한 요청이 유료로 나가지 않게 하려는 것입니다.

## 설치

```
git clone https://github.com/cherr0/moodcut && cd moodcut
./install.sh
```

Claude Code(`~/.claude/skills/moodcut`)와 Codex(`~/.agents/skills/moodcut`)에 함께 복사합니다. 한쪽만 하려면 `--claude` 또는 `--codex`, 복사 대신 링크를 걸려면 `--link`를 붙입니다. 이미 있으면 덮어쓰기 전에 묻고, `--yes`면 묻지 않습니다.

필요한 것은 Python 3.9 이상, Pillow, numpy입니다.

```
python3 -m pip install pillow numpy
```

## 30초 사용법

<img src="skills/moodcut/sample/test-character.png" width="150" align="right" alt="테스트 캐릭터 Pip">

1. Claude Code나 Codex에서 말합니다: `moodcut으로 테스트 캐릭터 감정 시트 뽑아줘`
2. 에이전트가 연결을 묻습니다. 처음이면 비용 없는 시험(mock)으로 흐름을 먼저 봐도 됩니다.
3. 요청 수를 확인하고 승인합니다.
4. `out/` 폴더의 투명 PNG와 `review/preview.png` 모음을 받습니다.

내 캐릭터로 할 때는 그림 파일을 주고 "이 캐릭터로 감정 9개 뽑아줘"라고 하면, 에이전트가 빈 설정(이름, 지킬 특징, 연결)을 한 번에 묻습니다. 오른쪽 테스트 캐릭터 Pip은 코드로 그린 시험용이라 권리 걱정 없이 써 볼 수 있습니다.

명령으로 직접 돌릴 수도 있습니다.

```
M=~/.claude/skills/moodcut/scripts/moodcut.py
python3 $M setup ./work --sample
python3 $M set ./work connection '"mock"'
python3 $M plan ./work              # 요청 수 확인
python3 $M make ./work --approve 1  # 승인한 수만큼 생성
python3 $M preview ./work
```

이렇게 나옵니다. 기본 프리셋 `basic-9`의 결과입니다.

![평온, 기쁨, 슬픔, 화남, 놀람, 당황, 생각 중, 지침, 뿌듯 아홉 장](docs/assets/hero.jpg)

## 구도

표정과 자세만 시키면 결과가 모두 정면 전신으로 나옵니다. 실제로 그랬습니다. 그래서 감정마다 카메라 각도와 거리, 크롭을 함께 지시합니다.

![측면, 3/4 돌아선, 상반신 컷, 위에서, 아래에서 본 다섯 컷](docs/assets/framing.jpg)

전부 같은 크기와 각도로 맞추고 싶으면 `framing`을 `uniform`으로 바꿉니다. 메신저 스티커처럼 통일감이 필요할 때 씁니다.

구도를 시킬 때 `features`가 발목을 잡습니다. 특징을 "모든 그림에서 똑같이"라고 못 박으면 눈이 하나만 보이는 측면을 그릴 수 없습니다. moodcut은 "각도에 따라 짧아 보이거나 가려져도 된다"고 풀어 주고, 측면에서는 눈 하나와 입이 얼굴 가장자리에 오도록 따로 시킵니다.

## 연결

이미지는 연결이 있어야 만들어집니다. 연결이 없으면 moodcut이 생성하지 않고 연결 방법을 안내합니다.

| 연결 | 준비 | 비용이 나가는 곳 | 상태 |
|---|---|---|---|
| GPT 구독 | Codex CLI 설치 후 ChatGPT 계정으로 `codex login` | ChatGPT 계정의 이미지 생성 한도 | 실측(2026-11-28): 감정 9개, 1199×1312 투명 PNG, 요청 1번 68초, 9칸 모두 통과 |
| OpenAI 크레딧 | `OPENAI_API_KEY` | OpenAI 요금(요청마다) | 코드만 있음, 실제 호출 시험 안 함 |
| Gemini 크레딧 | `GEMINI_API_KEY`와 모델 이름 | Google 요금(요청마다) | 코드만 있음, 실제 호출 시험 안 함 |
| 시험(mock) | 없음 | 없음 | 흐름 확인용 가짜 시트 |

고른 연결이 실패해도 다른 연결로 넘어가지 않습니다. 구독이 막혔다고 크레딧으로 넘어가면 돈이 나가기 때문입니다. ChatGPT 무료 플랜은 이미지 생성을 쓸 수 없습니다. 자세한 설정은 [`skills/moodcut/guide/connect.md`](skills/moodcut/guide/connect.md)에 있습니다.

## 결과 폴더

```
work/
  character.json   설정
  sheets/          받은 시트 원본과 보낸 프롬프트
  out/             감정별 투명 PNG (<감정 id>.png)
  outlined/        흰 외곽선판 (outline을 켰을 때)
  review/          모음 미리보기, 떨어뜨린 그림
  log.jsonl        요청과 결과 기록. 중간에 멈춰도 여기서 이어 갑니다
```

## 자동 검수

시트마다 투명 배경인지, 투명 대신 체크무늬를 그려 넣지 않았는지, 그림 수가 맞는지 봅니다. 칸마다 비었는지, 그림이 둘 이상인지, 잘렸는지, 너무 작은지, 다른 칸과 거의 같은지 봅니다. 그림 수가 어긋난 시트는 감정 이름이 한 칸씩 밀렸을 수 있어 통째로 다시 뽑습니다.

캐릭터 특징이 유지됐는지, 감정이 읽히는지는 에이전트가 미리보기를 보고 판정합니다. 기준은 [`skills/moodcut/guide/review.md`](skills/moodcut/guide/review.md)에 있습니다.

## 한계

- 칸 크기는 시트 크기를 칸 수로 나눈 만큼입니다. 크게 쓸 감정 하나는 단독 요청(`single`)으로 뽑습니다.
- 캐릭터가 얼마나 원본과 같게 나오는지는 이미지 모델에 달려 있습니다. 지킬 특징을 구체적으로 적을수록 잘 지켜집니다.
- 크레딧 연결 두 가지는 실제 호출로 시험하지 않았습니다.

## 권리 안내

- 본인에게 권리가 있거나 허락받은 캐릭터만 넣어 주세요.
- 실존 인물은 본인 동의가 있을 때만 다룹니다.
- 기존 작품의 캐릭터나 화풍을 흉내 내지 않습니다.
- 생성물의 권리와 상업 이용 가능 여부는 쓰는 이미지 서비스의 약관을 따릅니다.

## 라이선스

MIT. [LICENSE](LICENSE)를 보세요.
