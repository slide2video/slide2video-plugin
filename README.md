# slide2video

**Turn your slide deck into short narrated study videos, in your own words.**

<p align="center">
  <img src="docs/images/hero-water-cycle.gif" width="800" alt="A few seconds of a sample video about evaporation: the sun heats the sea, dots of water vapor rise, a 'Test tip: Evaporation = liquid to gas' card slides in, and a caption reads 'So remember: evaporation means liquid to gas.'">
</p>

<p align="center">
  <b><a href="https://github.com/slide2video/slide2video-plugin/releases/download/slide2video-sample-v2/water-cycle-sample.mp4">▶ Watch the full sample video</a></b> (2 min 18 s, with sound)<br>
  Made from the six-slide <a href="examples/water-cycle.pptx">examples/water-cycle.pptx</a> with an ElevenLabs voice, no edits.
</p>

slide2video is an open-source plugin for Claude Code. Give it your slides and it makes one short video per chapter.
Students can rewatch the lesson in your wording: every definition, example and fact comes from your slides, never
from the internet.

## What you get

- **One video per chapter.** About 4–6 minutes each by default; you choose the length.
- **A friendly narrator** who explains each idea the way your slides do. A free voice works with no account at all.
- **Animated diagrams and your own slide pictures**, revealed in step with the narration.
- **Captions**, burned into the video and also saved as a separate `.vtt` file.
- **"Test tip" and "trap" callouts** for the things students tend to get wrong.
- **A short pause-and-answer quiz and a recap** at the end.
- **Your questions stay yours.** Questions already in your deck (review, homework, exit tickets) are shown with a
  pause, but never answered.
- **A check of your slides first.** Before anything is built, Claude lists places where your slides contradict each
  other or have typos, so you can fix them.
- **Optional extras:** background music and a few AI-animated clips made from your photos.

This is the **School** style, the one this repo ships: study videos for students, with a hook, the key ideas, a
short quiz and a recap.

| | |
|---|---|
| ![Title scene: "The Water Cycle, how water moves between ocean, air and land", with the caption "Here's today's big question: how does water move between the ocean, the air and the land?"](docs/images/frame-title.webp) | ![Condensation scene: dots of vapor cool into droplets beside a cloud drawing, with a "Trap!" card saying "Clouds are liquid droplets, not water vapor!"](docs/images/frame-condensation-trap.webp) |
| **The hook** opens with the lesson's big question. | **Animated diagrams**, here with a "trap" warning. |
| ![Quiz question 1, "What are the three main steps of the water cycle?", with three answer choices and a countdown timer showing 3](docs/images/frame-quiz.webp) | ![Recap titled "The water cycle in four words": evaporation, condensation, precipitation and collection, each ticked off](docs/images/frame-recap.webp) |
| **A pause-and-answer quiz** with a countdown. | **A recap** to finish. |

## From slide to video

The same idea, before and after. On the left is slide 3 of the sample deck: its text, its picture and its speaker
notes. On the right is the matching moment in the video.

| Slide 3 of the deck | The video |
|---|---|
| <img src="docs/images/deck-slide3-picture.webp" width="320" alt="The picture on slide 3 of the sample deck: a plain drawing of a white cloud over blue water."><br><br>**Condensation**<br>Water vapor cools high in the atmosphere.<br>It turns back into tiny liquid droplets.<br>Many droplets together form clouds.<br><br>*Speaker notes:* Common mistake: clouds are liquid droplets, not water vapor. | <img src="docs/images/frame-condensation-trap.webp" width="480" alt="The matching video frame: 'Step 2: Condensation', a 'vapor cools high up' card, animated droplets and the same cloud drawing, with a 'Trap!' card saying 'Clouds are liquid droplets, not water vapor!'"> |

The slide's picture became an animated scene, and the common mistake in the speaker notes became a "trap" card.

## How it works

1. **Bring your deck.** A PowerPoint (`.pptx`) or a PDF. Claude reads every slide, its pictures and your speaker
   notes. (Keynote and Google Slides decks are exported to `.pptx` first.)
2. **Check the content brief.** Claude writes down the key ideas, terms and examples in your own wording, plus
   anything in the slides that looks wrong. You decide how to handle each one.
3. **Approve the plan.** You see the chapters, what each one covers, and what it will cost. Nothing that costs money
   happens before you say yes.
4. **Watch one chapter first.** Claude builds a single reference chapter and asks for your feedback, so the rest
   come out the way you like.
5. **Get the rest.** The remaining chapters are built, and the MP4 videos and their captions are saved in a
   `slide2video` folder next to your deck. Nothing is uploaded or published.

## Two ways to use it

**On your own computer, in Claude Code** (recommended). Open your deck's folder in Claude Code and type
`/slide2video:make`. It works on a Mac or a Windows PC with a Claude plan.
[Install with Claude Code](slide2video/docs/install/claude-code.md).

Can't install apps on a school laptop? Attach your deck in a claude.ai chat with Cowork instead (needs a Claude Pro
or Max plan): [Use it in Cowork](slide2video/docs/install/cowork.md).

**With slide2video.com, your computer doing the work.** Upload a deck from any browser, then answer Claude's
questions, approve the plan and watch each chapter on the website. The videos are made on your own computer, by
Claude Code signed in to your own Claude account: type `/slide2video:serve` there and leave the window open. It keeps
the computer awake while it works, and you can stop it any time with **Disconnect** on the website's Devices page.
slide2video.com is invite-only. [Connect a computer to slide2video.com](slide2video/docs/install/slide2video.md).

## Voices, music and clips

- **Free voice, no account.** With no accounts at all, videos use a free Microsoft voice and cost nothing beyond
  your Claude plan. If it ever stops working, your computer's own voice is used, and if that fails too you still
  get a video, with captions.
- **ElevenLabs (optional)** for the most natural voice.
- **Google Gemini (optional)** for background music and AI clips made from your photos.
- **Words said your way.** The plan lists words a voice may get wrong and how to say them (`levered → LEV-erd`).
  Edit that list in `plan.md` and every voice follows it; the captions keep each word as written.

`/slide2video:setup` helps you choose a voice and, if you want them, create the keys. Keys are never shown in the
chat. Costs, privacy and licence notes are in the [plugin README](slide2video/README.md).

## Install

In Claude Code, type:

```
/plugin marketplace add slide2video/slide2video-plugin
/plugin install slide2video@slide2video
```

Then type `/slide2video:setup` once, and `/slide2video:make` in your deck's folder.

## For developers

This repo is the public Claude Code marketplace `slide2video`. It holds one plugin, [`slide2video`](./slide2video):
skills (`make`, `serve`, `setup`, and two that help get API keys), a Python command line (`slide2video/scripts/`)
that reads decks, narrates, renders and mixes, an animation engine that a headless Chrome draws frame by frame
(`slide2video/engine/`), and the public School style (`slide2video/styles/school/`). It runs on macOS and Windows.

```bash
uv run slide2video/scripts/slide2video.py doctor --no-keys   # installs and checks the tools
uv run slide2video/scripts/slide2video.py --help             # the commands the skills use
uv run pytest -q                                             # the test suite
```

The sample deck is generated: `uv run examples/make_sample_deck.py`. Contributor rules (public repo, Windows and
macOS, the frozen engine API, versioning) are in [AGENTS.md](AGENTS.md); external services are in
[SERVICES.md](SERVICES.md).

## Used lesson-videos before?

The `lesson-videos` plugin no longer connects to slide2video.com. Type the two install lines above, then
`/plugin uninstall lesson-videos`, and close and reopen Claude Code. Your keys and settings come along; connect this
computer again from **Devices** on slide2video.com.

## More

- [Plugin README](slide2video/README.md): the full details, costs and privacy notes.
- Where we stand on AI in education: https://slide2video.com/ai

Made by slide2video. [MIT licence](LICENSE).
