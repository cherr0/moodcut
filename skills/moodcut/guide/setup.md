# 설정 (character.json)

`setup`이 작업 폴더에 빈 `character.json`을 만든다. `--sample`이면 테스트 캐릭터 Pip으로 채운다. 칸은 `set <작업 폴더> <칸> <JSON 값>`으로 바꾼다. 문자열은 따옴표째 넘긴다(`'"Pip"'`). 점으로 안쪽 칸을 고른다(`credit.gemini_model`).

| 칸 | 내용 | 기본값 |
|---|---|---|
| `name` | 캐릭터 이름 | 없음, 묻는다 |
| `reference` | 원본 그림 경로(작업 폴더 기준 또는 절대 경로) | 없음, 묻는다 |
| `features` | 지킬 특징 목록 | 없음, 묻는다 |
| `never` | 넣지 않을 것 목록 | `[]` |
| `style` | 화풍 한 줄 | 참조 그림 화풍 유지 |
| `emotions` | 프리셋 이름 또는 직접 목록 | `"basic-9"` |
| `grid` | `"2x2"`, `"3x3"`, `"4x3"` | `"3x3"` |
| `framing` | `"varied"`면 칸마다 카메라 각도 · 거리 · 크롭을 다르게, `"uniform"`이면 전부 같은 정면 전신 | `"varied"` |
| `connection` | `subscription`, `openai`, `gemini`, `mock` | 없음, 묻는다 |
| `outline` | 흰 외곽선판을 `outlined/`에 따로 저장 | `false` |
| `fill_enclosed` | 선으로 닫힌 반투명 안쪽(유리, 헬멧 등)을 흰색으로 메우기 | `false` |
| `credit.openai_model` | OpenAI 모델 | `"gpt-image-1"` |
| `credit.gemini_model` | Gemini 모델 | 없음 |
| `timeout` | 요청 한 건을 기다리는 초. 큰 격자가 자주 시간 초과로 끝나면 올린다 | 구독 600, 크레딧 300 |

## 참조 그림

- 캐릭터 하나만 있는 그림이 좋다. 배경이 있으면 moodcut이 경고하고 캐릭터만 그리라는 줄을 프롬프트에 넣는다.
- 투명 배경 PNG가 가장 좋다.

## features 쓰는 법

알아볼 특징을 3~6개, 짧은 영어 문장으로 쓴다. 모양, 색, 얼굴, 몸 비율, 선처럼 그림마다 지켜야 하는 것만 적는다. 표정과 포즈는 감정마다 바뀌므로 넣지 않는다.

```json
["round white body, slightly wider than tall",
 "two short pointed ears with pink insides",
 "small black oval eyes, no eyebrows",
 "thin dark grey outline"]
```

## 감정 목록

프리셋은 `basic-9`(평온, 기쁨, 슬픔, 화남, 놀람, 당황, 생각 중, 지침, 뿌듯)와 `basic-12`(여기에 고마움, 미안함, 졸림)가 있다.

직접 적을 때는 항목마다 `id`(영문 소문자, 숫자, 하이픈), `name`(아무 언어), `face`, `pose`를 둔다. `face`와 `pose`는 영어 구절이다. 비워 두면 `plan`이 `needs_cues`로 알려 주고, 에이전트가 단서를 써서 채운 뒤 사용자에게 보여 준다.

`framing`은 선택이다. 적으면 그 감정의 카메라 각도 · 거리 · 크롭이 되고, 비우면 모델이 알아서 정한다.

```json
[{"id": "envy", "name": "부러움", "face": "eyes glancing sideways, pouting mouth",
  "pose": "arms crossed, leaning away", "framing": "full body in a side view"}]
```

## 구도를 다르게 (framing)

표정과 자세만 다르게 시키면 아홉 장이 모두 정면 전신으로 나온다. 세트로 모아 두면 단조롭다. 그래서 기본값은 `varied`다. 프리셋은 감정마다 다른 구도를 갖는다. 정면 · 로우앵글 · 하이앵글 · 측면 · 3/4 · 뒷모습, 그리고 상반신만 잘라 낸 컷이 섞인다.

잘라 낸 컷은 칸 경계가 아니라 그림 안에 그은 직선으로 자르게 시킨다. 칸 경계에 닿으면 검수에서 `TOUCHES_CUT`으로 떨어진다.

`features`를 쓸 때 주의할 점이 하나 있다. 특징을 "모든 그림에서 똑같이"라고 못 박으면 측면이나 3/4를 그릴 수 없다. 얼굴 특징을 적었는데 결과가 전부 정면으로 나오면 이것이 원인이다. moodcut은 프롬프트에서 "각도에 따라 가려지거나 짧아져 보여도 된다"고 풀어 주고, 측면에서는 눈 하나와 입이 얼굴 가장자리에 오도록 따로 시킨다. 뒷모습은 얼굴이 사라져 감정이 읽히지 않으므로 프리셋에 넣지 않았다.

메신저 스티커처럼 전부 같은 크기 · 같은 각도여야 하면 `uniform`으로 바꾼다.

## 격자 고르기

| 격자 | 시트 하나에 | 칸 크기 | 맞는 경우 |
|---|---|---|---|
| `2x2` | 4개 | 가장 큼 | 크게 쓸 감정이 많을 때 |
| `3x3` | 9개 | 중간 | 기본 |
| `4x3` | 12개 | 작음 | 작은 반응 컷을 많이 뽑을 때 |

감정 수가 칸 수로 나누어떨어지지 않으면 마지막 시트만 줄 수를 줄인다. 빈 칸은 두지 않는다. 예를 들어 3×3에서 감정 11개면 시트 2장(9개, 2개)이다.
