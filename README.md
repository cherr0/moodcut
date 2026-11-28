<h1 align="center">moodcut</h1>

<p align="center">
  <strong>English</strong> &middot; <a href="README.ko.md">한국어</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-black?style=flat" alt="MIT license">
  <img src="https://img.shields.io/badge/python-3.9%2B-black?style=flat" alt="Python 3.9 or newer">
  <img src="https://img.shields.io/badge/Claude%20Code%20%C2%B7%20Codex-agent%20skill-black?style=flat" alt="Agent skill for Claude Code and Codex">
  <a href="https://github.com/cherr0/moodcut/actions/workflows/test.yml"><img src="https://github.com/cherr0/moodcut/actions/workflows/test.yml/badge.svg" alt="tests"></a>
</p>

<p align="center">
  <strong>moodcut</strong> turns one drawing of your character into a set of emotion expressions,
  saved as transparent PNGs. It asks the image model for <em>one sheet</em> with every expression on it,
  then cuts the sheet apart. Nine emotions cost one image request.
</p>

<img src="docs/assets/demo.gif" width="100%" alt="One reference drawing goes through a single image request, comes back as one sheet of nine drawings, and is cut into nine transparent PNGs">

<p align="center">
  <sub>The character and all nine expressions above were made by moodcut: one image request, 68 seconds.</sub>
</p>

## Why one request

Asking for nine emotions one at a time costs nine image requests. moodcut asks for a grid instead and does the cutting itself.

<img src="docs/assets/sheet.jpg" width="420" alt="One sheet with nine drawings of the same character in a three by three grid">

| Emotions | Grid | Image requests |
|---|---|---|
| 9 | 3×3 | 1 |
| 12 | 3×3 | 2 (9 + 3) |
| 12 | 4×3 | 1 |

Retries work the same way: only the rejected emotions go onto one small sheet. And when the cutting itself went wrong, `split` re-cuts a sheet you already paid for, with no new request at all.

Before anything is sent, moodcut shows you the request count and where the cost lands, and waits for your approval. Change a setting after approving and it refuses to send, so a run you approved as free never goes out as paid.

## Install

```bash
git clone https://github.com/cherr0/moodcut && cd moodcut
./install.sh
```

This copies the skill to both Claude Code (`~/.claude/skills/moodcut`) and Codex (`~/.agents/skills/moodcut`).

<details>
<summary>One agent only, or a symlink instead of a copy</summary>

```bash
./install.sh --claude          # Claude Code only
./install.sh --codex           # Codex only
./install.sh --link            # symlink to this clone, so git pull updates the skill
./install.sh --yes             # overwrite without asking
```

</details>

Requirements: Python 3.9 or newer, Pillow, numpy.

```bash
python3 -m pip install pillow numpy
```

## Connections

Nothing is generated without a connection. If none is set up, moodcut stops and tells you how to connect rather than failing halfway.

| Connection | Setup | Where the cost lands | Status |
|---|---|---|---|
| **ChatGPT subscription** | Install the Codex CLI, then `codex login` with your ChatGPT account | Your account's image generation limit | Measured 2026-11-28: nine emotions, 1199×1312 transparent PNG, one request, 68 s, 9/9 passed |
| **OpenAI credit** | `OPENAI_API_KEY` | Billed per request | Implemented, never called for real |
| **Gemini credit** | `GEMINI_API_KEY` and a model name | Billed per request | Implemented, never called for real |
| **mock** | none | nothing | A fake sheet, for walking through the flow for free |

moodcut never falls back from one connection to another. If the subscription path is blocked, switching to credit would spend your money, so it stops instead. Image generation is not available on the free ChatGPT plan. Details in [`skills/moodcut/guide/connect.md`](skills/moodcut/guide/connect.md).

## How it works

1. **Set up a work folder.** `setup` writes a `character.json` with blank fields. The agent asks you for the name, the features worth keeping, and the connection, all in one go.
2. **Plan.** `plan` divides your emotions into sheets and reports the request count and the billing. Nothing is sent yet.
3. **Approve and generate.** `make --approve N` sends exactly the sheets you approved, one at a time, cutting and checking each as it arrives.
4. **Check.** Automatic checks catch transparency, grid and crop problems. Whether the character still looks like itself, and whether the emotion reads, is judged by the agent looking at the contact sheet.
5. **Recover.** `split` re-cuts a sheet you already have, for free. `retry` collects only the rejected emotions onto one small sheet and asks for approval again.

## The commands

Every command takes the work folder as its first argument and prints one JSON object.

```bash
M=~/.claude/skills/moodcut/scripts/moodcut.py
python3 $M setup ./work --sample
python3 $M set ./work connection '"mock"'
python3 $M plan ./work               # request count and billing
python3 $M make ./work --approve 1   # sends exactly what you approved
python3 $M preview ./work
```

| Command | What it does |
|---|---|
| `connect` | Reports which connections are usable, and how to fix the one you chose |
| `setup` | Creates the work folder and lists the blank fields |
| `set` | Changes one setting; the value is JSON |
| `plan` | Divides emotions into sheets, reports requests and billing |
| `make` | Sends the approved sheets, then cuts and checks them |
| `split` | Re-cuts sheets you already have. No image request |
| `fail` | Records your own verdict on an emotion |
| `retry` | Plans one small sheet from the rejected emotions |
| `single` | One emotion on its own, at full canvas size |
| `preview` | Builds a contact sheet of everything that passed |
| `status` | Per-emotion state and the requests used so far |
| `cleanup` | Finds the Codex session logs this folder created; deletes them only with `--yes` |

In an agent, you don't type any of this. You say *"use moodcut to make an emotion set for this character"* and answer the questions.

## Framing

Describe only the face and the pose and every drawing comes back as the same front-facing full body. That is what happened the first time this was measured.

![Five cuts of the same character: side view, three-quarter turned away, bust crop, from above, from below](docs/assets/framing.jpg)

So each emotion carries a camera as well: the angle, the distance and the crop. A set mixes front, low angle, high angle, profile, three-quarter and cropped busts. Set `framing` to `uniform` for the opposite: every drawing at the same size and angle, the way a messenger sticker pack needs.

One trap is worth knowing about. If your `features` say the character must look *exactly the same in every drawing*, the model cannot draw a profile, because a profile shows one eye instead of two. moodcut loosens that line and tells the model what a face does off-axis.

## What you get

```
work/
  character.json   settings
  sheets/          the sheets as received, and the prompts that produced them
  out/             one transparent PNG per emotion
  outlined/        white-outlined copies, when `outline` is on
  review/          contact sheet, and anything that was rejected
  log.jsonl        every request and result; a stopped run resumes from here
```

## Checks

Each sheet is checked for a real alpha channel, for a checkerboard painted in as fake transparency, and for the number of drawings. Each cell is checked for being empty, holding more than one drawing, being cut off, being too small, and being near-identical to another cell.

A sheet whose drawing count is wrong fails as a whole, never cell by cell. One missing drawing shifts every emotion name by one cell, and a set labeled with the wrong emotions is worse than no set.

What the checks deliberately do not judge is whether the character survived and whether the emotion reads. The agent looks at the contact sheet for that, against [`skills/moodcut/guide/review.md`](skills/moodcut/guide/review.md). A verdict you give with `fail` is respected: re-cutting will not quietly bring that drawing back.

## Examples

The nine expressions of the preset `basic-9`, drawn from the test character that ships with this repo.

![Calm, joy, sadness, anger, surprise, fluster, thinking, tiredness and pride](docs/assets/hero.jpg)

<img src="skills/moodcut/sample/test-character.png" width="120" align="right" alt="Pip, the test character">

The test character, Pip, is drawn by a script in this repo, so you can try the whole flow without worrying about anyone's rights. `setup --sample` sets it up for you.

## FAQ

**How big is each drawing?** As big as the sheet divided by the grid. On the measured run that was roughly 200 to 340 px of content per cell, which is made for screens rather than print. When you need one emotion large, `single` gives it the whole canvas.

**What if the model draws a wrong number of drawings?** The sheet fails as a whole and nothing reaches `out/`. `retry` puts those emotions on a new sheet, up to twice per emotion.

**Can I change the checks after the fact?** Yes, and it costs nothing. `split --min-px <n>` re-cuts the sheets you already have against a different threshold.

**Does it keep my character consistent?** That depends on the image model. The more concrete your `features`, the better it holds. Never pass a generated image back as the reference; moodcut always sends the original.

**Do the credit connections work?** They are implemented against the published request and response shapes, but no real call has been made through either one. The subscription path is the one with measurements behind it.

## Rights

- Use characters you own or have permission to use.
- A real person's likeness only with that person's consent.
- No imitating an existing work's character or drawing style.
- Whether you can sell what comes out is governed by the terms of the image service you connect, not by this repo.

## License

MIT. See [LICENSE](LICENSE).
