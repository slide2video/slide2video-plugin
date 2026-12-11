# slide2video-plugin

Public Claude Code marketplace `slide2video`. It holds `slide2video` (narrated videos from slide decks). Users install with
`/plugin marketplace add slide2video/slide2video-plugin` then
`/plugin install slide2video@slide2video`.

## Contribution flow

This is a **Tier B repo** (solo dev tool): work on a short-lived branch off
`main`, run `uv run pytest -q` (the gate), merge to `main` with `--no-ff`, and
push. PRs are optional and only opened when asked. Each release merge gets a tag
`v<version>`, pushed with it.

**CI** (`.github/workflows/ci.yml`) runs on GitHub's macOS and Windows runners
with a 25-minute job limit and a 5-minute per-test limit. The local gate is the
real gate.

Teachers only receive a change when `slide2video/.claude-plugin/plugin.json`
`version` (and the matching entry in `.claude-plugin/marketplace.json` and
`slide2video/scripts/lv/__init__.py`) is bumped. Bump it for every
teacher-visible change; `tests/test_packaging.py` checks the three agree.

`slide2video/site-contract/contract.json` `plugin` is the plugin version slide2video.com is built for. When a
release changes anything the website or the worker relies on (the job contract, device calls, card or turn fields,
what the website shows about computers), set `plugin` to the new version, copy `site-contract/` to the website repo's
(`slide2video/slide2video-site`) `contract/`, and deploy the website. A breaking change to the contract is a **major** bump (and bumps the schemas'
`const`). Releases that change none of these need no website deploy: a computer newer than the website, within its major,
is fine. When the website takes such a release into its hosted image anyway (its deploy wants the image's plugin
to be `<contract plugin>-pro.<n>`), set `plugin` here first all the same, with the value `tests/test_contract.py` pins,
then copy: this file and the website's copy never differ. `tests/test_packaging.py` checks only that `plugin` has the
plugin's major and is not newer than it, so it can't see a website copy that moved on without this one (2.9.1 and
2.10.0 did). Publish the plugin release first (merge and push this repo), then deploy the website; never the reverse: a
website deployed first with a new major refuses every computer until the plugin ships.

The plugin talks to slide2video.com only (contract 2; there is no `--site` option). A change slide2video.com must understand
ships in a plugin release, published before the website deploy.

## Rules

- **Public repo.** Never commit class material (slides, worksheets, student
  work, teacher photos), student data, or API keys. Examples are generated
  (`examples/make_sample_deck.py`).
- **Windows and macOS.** Skills call only
  `uv run "${CLAUDE_PLUGIN_ROOT}/scripts/slide2video.py" <command>`; no
  bash-only syntax in skills. Python passes `encoding="utf-8"` on every file
  read/write and uses argument lists for subprocesses.
- **Engine API is frozen** (`slide2video/engine/engine.js`): skills,
  `guide.md` and existing chapters depend on it. Add helpers, never rename.
- **Model IDs and prices** live only in `slide2video/scripts/lv/config.py`.

## Run settings

Each is optional; with none set, behaviour is unchanged.

- `LV_ELEVEN_ROOT`, `LV_GEMINI_ROOT`: the address used for ElevenLabs / Gemini calls instead of the vendor's.
- `LV_SITE_TOKEN`: the website token, taken from the environment instead of the Keychain or file store.
- `LV_CLAUDE_MODEL`, `LV_CLAUDE_EFFORT`: the model and effort website jobs run Claude Code with, instead of
  `config.CLAUDE_MODEL` (`opus`) and `config.CLAUDE_EFFORT` (`low`); `LV_CLAUDE_EFFORT=default` passes no `--effort`.
- `worker --api-key`: run Claude Code with the key in `ANTHROPIC_API_KEY` instead of the computer's sign-in.
- `worker --turn TURN.json --card-out CARD.json`: run the turn in that file and write the resulting card to the
  second file, without taking a job from the website or finishing one.
- `LV_PROJECT_DIR`: use this folder for the project instead of one found under the lessons folder.
- `LV_NARRATORS`: a comma-separated list of the narrator voices that may be used, from `elevenlabs`, `edge`,
  `system` and `none`.
- Plan cards may carry `estimate.quantities`; error cards may carry a short `reason`.
- A turn may carry `mode` (`basic`, `normal`, `premium`): the model and effort it runs with (`config.RENDER_MODES`;
  basic plans with Sonnet). With no mode, `normal`. `LV_CLAUDE_MODEL` / `LV_CLAUDE_EFFORT` still override it.
- A turn may carry `clips` (since 2.8.0): the most AI clips the project may have (`site-contract/README.md`). The
  worker hands it to Claude's commands as `LV_SITE_CLIPS` (`worker.clips_allowed`: a turn with `mode` but no `clips`
  gets 0), and in site mode `estimate --clips` and `clip` refuse more than that. `clip` takes a place before it asks
  for a clip (`clips.reserve_place`: an exclusively created file in `LV_SITE_CLIP_LEDGER`, inside the worker's private
  folder, outside the lesson Claude can write to), so the count holds against clips deleted, renamed or made in
  another folder; a place comes back only when the clip can't have been billed (a 4xx refusal, a bad photo, no key).
  The count is per step by design (the website's processing starts every step in a new container): the website sends
  the clips still allowed and enforces the project's total. A turn with neither keeps the plugin's own clip planning.

A publish runs `S2V_PUBLISH=1 uv run pytest -q`, which needs the maintainer's local `.private-terms.txt`
(git-ignored; one term per line). `tests/test_public_repo.py` scans every tracked text file for those terms.

## What the plugin opens from a deck

`ingest` takes a deck's text and its pictures (an embedded video's poster frame included). It never takes a deck's
embedded video or sound, or anything inside them, and `frames` (24 fps) runs only on the AI clips in `clips/`.
slide2video.com relies on this list: before the plugin opens, shows or turns into frames any other kind of input,
open an issue on `slide2video/slide2video-site` and change the website's side first.

## Styles

A public style lives only in `slide2video/styles/` (today: `school`, the public
style). A private style is never committed here. Styles change what is asked and
written, never the engine API or the job contract. `tests/test_styles.py`
validates every style.

A site turn reads only what it needs: Claude Code may read the lesson folder, the make skill's `references/` and the
lesson's own style guide, nothing else in the plugin folder (`worker.plugin_reads`), and `style` / `styles` show
only the lesson's style (`LV_SITE_STYLE`, set by the worker). Anything new a turn must read goes in `references/` or
the style's `guide.md`, or `plugin_reads` must allow it.

## Kept names

The rename to slide2video left these unchanged on purpose, because the website,
the worker, saved projects and existing video projects depend on them: the Python
package `lv`; env vars `LV_*` and `LESSON_VIDEOS_*`; headers `X-LV-Plugin` and
`X-LV-Contract`; the contents and schemas of `slide2video/site-contract/`
(`{"plugin": "<version>"}`, the version the website is built for); the Keychain entry; and
the `lesson-videos/` folder inside a website video project folder (worker `_inside`,
`_publish`, `timing_for`, `deck.json` paths). Do not rename them.

## Work tracking

GitHub Issues is the single source of truth for pending work. Capture
follow-ups with the `inbox` skill. For sandboxed sessions pass
`-R slide2video/slide2video-plugin` to `gh`.

## Build & test

```bash
# setup (once): uv installs Python and deps on first run
uv run slide2video/scripts/slide2video.py doctor --no-keys
uv run python -m playwright install chromium   # same browser for the test env
# test (THE gate before merging):
uv run pytest -q
# run a command the way the skills do:
uv run slide2video/scripts/slide2video.py --help
```

## External services

See [`SERVICES.md`](./SERVICES.md) — update it in the same commit whenever a
service dependency is added, removed, or re-keyed.

## Frozen directories

Anything under `docs/archive/` or any file with an `⚠️ ARCHIVED` banner is
historical reference only — never a source of truth for current behavior.
