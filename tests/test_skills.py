import json
import re

from conftest import MAKE_PARTS, PLUGIN, REPO, make_skill_text
from lv import narrate, render, sfx
from lv.cli import build_parser

SKILLS = ["setup", "make", "serve", "elevenlabs-get-api-key", "google-get-api-key"]


def site_row(site, kind):
    """The site-mode table row that says what a `kind` turn does (the last one: SKILL.md's own row may only point to it)."""
    return [l for l in site.splitlines() if l.startswith(f"| `{kind}`")][-1]


def frontmatter(name):
    text = make_skill_text() if name == "make" else (PLUGIN / f"skills/{name}/SKILL.md").read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    return dict(l.split(": ", 1) for l in m.group(1).splitlines()), text


def test_skill_frontmatter():
    for s in SKILLS:
        fm, _ = frontmatter(s)
        assert fm["name"] == s and len(fm["description"]) > 40


def test_skills_use_only_real_commands():
    choices = set(build_parser()._subparsers._group_actions[0].choices)
    for s in SKILLS:
        _, text = frontmatter(s)
        used = set(re.findall(r"\bLV ([a-z_][\w-]*)", text))
        assert used and used <= choices, used - choices
        assert "${CLAUDE_SKILL_DIR}/../../scripts/slide2video.py" in text


def test_guide_sfx_names_exist():
    guide = (PLUGIN / "skills/make/references/guide.md").read_text(encoding="utf-8")
    listed = set(re.findall(r"`((?:pop|sparkle|whoosh|thump|zip|pluck|tape|pencil|crayon|waves|shutter)\d)`", guide))
    assert listed and listed <= set(sfx.NAMES)
    assert "k_question" not in guide


def test_sample_chapter_renders(tmp_path, fake_speak, browser_ok, capsys):
    import shutil
    ch = tmp_path / "_work" / "ch1"
    shutil.copytree(PLUGIN / "skills/make/references/sample", ch)
    sfx.build()
    T = narrate.narrate(ch, speak_fn=fake_speak)
    times = [s["start"] + s["dur"] * 0.8 for s in T["scenes"]]
    sheet = render.stills(ch, times)
    assert sheet.exists()
    assert "cue miss" not in capsys.readouterr().out


def test_sample_deck_exists():
    assert (REPO / "examples/water-cycle.pptx").exists()


def test_skills_avoid_shell_specific_syntax():
    for s in SKILLS:
        _, text = frontmatter(s)
        assert 'start ""' not in text and "`open URL`" not in text
        assert "$HOME\\.local\\bin\\uv.exe --version" not in text
        assert "uv run --with pillow" not in text and "python -c" not in text
    _, setup = frontmatter("setup")
    assert "LV open" in setup


def test_references_need_no_substitution():
    for f in (PLUGIN / "skills/make/references").rglob("*.md"):
        assert "${CLAUDE_PLUGIN_ROOT}" not in f.read_text(encoding="utf-8"), f
    _, make = frontmatter("make")
    assert "exact **LV** command" in make and "LV asset" in make


def test_skills_mention_bash_timeout():
    for s in ("setup", "make"):  # the skills that run long downloads and renders
        _, text = frontmatter(s)
        assert "timeout" in text


def test_docs_say_videos_work_without_any_keys():
    _, setup = frontmatter("setup")
    _, make = frontmatter("make")
    guide = (PLUGIN / "skills/make/references/guide.md").read_text(encoding="utf-8")
    readme = (PLUGIN / "README.md").read_text(encoding="utf-8")
    assert "required" not in setup.split("## 3.")[1].split("\n")[0]  # the voice step is a choice, not a requirement
    assert "free Microsoft voice" in setup and "free Microsoft voice" in make and "free Microsoft voice" in readme
    assert '"narrator"' in guide and '"narrator"' in make
    assert "unofficial" in setup and "unofficial" in readme


def test_make_skill_explains_both_layouts():
    _, text = frontmatter("make")
    assert "LV where" in text and "next to the deck" in text and "_source" not in text


def test_make_skill_has_a_site_mode():
    _, text = frontmatter("make")
    site = text.split("## Site mode", 1)[1]
    for needed in ("site/turn.json", "site/card.json", "site/progress.txt", "site/lv.txt", "LV card",
                   '"questions"', '"plan"', '"review"', '"done"', "Never ask", "stop",
                   "`answer`", "`approve`", "`change`", "`continue`", "`feedback`",
                   "LV style", "`check.id`", "`check.remove`", "`check.keep`", "`check.file`", "`check.keep_decision`",
                   "interview.md", "review.md", "Decision: remove", '"problem"', "school"):
        assert needed in site, needed


def test_school_lives_only_in_its_style():
    """The make skill takes every School-specific word from `LV style`, so it can't drift from styles/school."""
    _, text = frontmatter("make")
    for school_only in ("What grade are the students?", "They're not students", "not students", "student-info.md",
                        "calm, light instrumental study music", "3-question quiz"):
        assert school_only not in text, school_only
    guide = (PLUGIN / "skills/make/references/guide.md").read_text(encoding="utf-8")
    assert "a student at the grade level" not in guide and "Never use images of students" not in guide


def test_make_skill_picks_and_remembers_the_style():
    _, text = frontmatter("make")
    assert "LV styles" in text and 'LV style' in text and "WORK/style.txt" in text
    assert "is `school`" in text            # a WORK from before styles, and every site-mode lesson
    guide = (PLUGIN / "skills/make/references/guide.md").read_text(encoding="utf-8")
    assert "style's guide" in guide


def test_helpers_get_both_guides():
    _, text = frontmatter("make")
    section = text.split("## 7. Remaining chapters", 1)[1].split("## 8.", 1)[0]
    assert "guide.md" in section and "style's guide" in section


def test_setup_offers_to_connect_this_mac():
    _, text = frontmatter("setup")
    assert "LV pair" in text and "slide2video.com" in text


def _setup_section(title):
    _, text = frontmatter("setup")
    m = re.search(rf"^## \d+\. {re.escape(title)}.*?$(.*?)(?=^## |\Z)", text, re.M | re.S)
    assert m, f"setup has no numbered step '{title}'"
    return m.group(1)


def test_setup_points_to_serve_after_pairing():
    connect = _setup_section("Connect this computer to slide2video.com")
    assert "/slide2video:serve" in connect
    assert "worker --once" not in connect and "Terminal" not in connect


def test_serve_runs_the_watching_worker_in_the_background():
    fm, text = frontmatter("serve")
    assert "LV worker --watch" in text and "run_in_background" in text
    assert "LV worker --status" in text.split("LV worker --watch", 1)[0]  # checks the connection first
    low = text.lower()
    assert "keep this claude code window open" in low
    assert "disconnect" in low and "stop" in low
    assert "/root/.claude/plugins/synced/" in text


def test_serve_quotes_the_workers_own_words():
    _, text = frontmatter("serve")
    worker_src = (PLUGIN / "scripts/lv/worker.py").read_text(encoding="utf-8")
    for line in ("Making videos for", "already making videos", "Disconnected from the website", "Working on"):
        assert f'"{line}' in text, line          # the skill quotes it…
        assert line in worker_src, line          # …and the worker prints it


def test_serve_stop_explains_a_step_in_progress_starts_over():
    _, text = frontmatter("serve")
    stop = text.split("**\"Stop\"**", 1)[1].split("\n- ", 1)[0]
    low = stop.lower()
    assert "stop the background bash task" in low
    assert "working on" in low and "starts over" in low and "disconnect" in low


def test_serve_explains_autostart_is_intentionally_not_built():
    _, text = frontmatter("serve")
    section = text.split("## Start automatically", 1)[1]
    low = section.lower()
    assert "on purpose" in low or "intentionally" in low
    assert "launchagent" in low and "task scheduler" in low
    assert "never set it up unasked" in low or "only if the teacher asks" in low


def test_setup_asks_about_slide2video_and_pairs_in_the_background():
    connect = _setup_section("Connect this computer to slide2video.com")
    assert "ask the teacher" in connect and "invited" in connect and "?" in connect  # not "only if they bring it up"
    assert "LV worker --status" in connect.split("ask the teacher", 1)[0]  # skip the question when already connected
    assert "LV pair" in connect and "run_in_background" in connect     # pair waits for the code to be typed
    done = _setup_section("Done")
    assert "slide2video.com" in done


def test_site_mode_plans_only_after_the_interview():
    _, text = frontmatter("make")
    site = text.split("## Site mode", 1)[1]
    row = site_row(site, "answer")
    assert "for every case" not in row
    assert "Otherwise (`interview.md` exists or was just written in this turn), step 4" in row
    assert "then leave the flagged slides out everywhere" not in row
    assert "if the decision is `remove`, leave the flagged slides out everywhere" in row
    start = site_row(site, "start")
    assert "don't write `brief.md` yet" in start


def test_site_mode_sends_the_new_card_details():
    text = make_skill_text()
    site = text.split("## Site mode (slide2video.com)", 1)[1]
    assert '--json' in site and '"items"' in site          # cost items from estimate --json
    assert '"recommended": true' in site                   # Claude's suggested option
    assert "issue-1" in site                               # possible-issue question ids
    assert "[3/12]" in site                                # counted progress lines


def test_impossible_instructions_are_asked_about_first():
    _, text = frontmatter("make")
    read = text.split("## 1. Read the deck", 1)[1].split("## 2.", 1)[0]
    assert "before anything else" in read and "recommend none" in read
    site = text.split("## Site mode", 1)[1]
    start = site_row(site, "start")
    assert start.index("instructions.md") < start.index("the style's check")   # notes first, students second
    assert "instructions-1" in start and "no option is `recommended`" in start
    answer = site_row(site, "answer")
    assert answer.index("instructions-") < answer.index("check.id")
    assert "the rest of the `start` row" in answer
    assert "`instructions.md`" in site.split("**Files between turns**", 1)[1]


def test_site_mode_writes_plain_notes_for_the_website():
    _, text = frontmatter("make")
    site = text.split("## Site mode", 1)[1]
    notes = next(l for l in site.splitlines() if l.startswith("- **Notes:**"))
    assert "site/notes.txt" in notes and "never a name of a person" in notes.lower()


STEPS = "/plugin update slide2video`, then close and reopen Claude Code"


def test_serve_update_says_to_reopen_claude_code():
    _, text = frontmatter("serve")
    assert STEPS in text
    assert "hasn't caught up" in text and "nothing to do on this computer" in text.lower()
    assert "A newer slide2video" in text


def test_install_guide_update_row_says_to_reopen_claude_code():
    guide = (PLUGIN / "docs/install/slide2video.md").read_text(encoding="utf-8")
    assert STEPS in guide and "hasn't caught up" in guide


def test_setup_and_serve_know_only_slide2video_com():
    for name in ("setup", "serve"):
        _, text = frontmatter(name)
        assert "pro.slide2video.com" not in text and "--site" not in text


def test_make_skill_card_examples_match_the_schema():
    import json
    from lv import contract
    _, text = frontmatter("make")
    cards = [json.loads(b) for b in re.findall(r"```json\n(.*?)\n```", text, re.S)]
    cards = [c for c in cards if isinstance(c, dict) and "kind" in c]
    assert cards
    for card in cards:
        assert contract.problems("card", card) == [], card
    assert '"contract": 1' not in text


def test_quiz_question_badge_is_configurable():
    engine = (PLUGIN / "engine/engine.js").read_text(encoding="utf-8")
    assert "o.badge || `QUIZ · QUESTION ${o.n}`" in engine
    guide = (PLUGIN / "skills/make/references/guide.md").read_text(encoding="utf-8")
    assert "quizQ(g, t, s, {n, q, choices, emoji, badge})" in guide


def test_deck_questions_stay_open():
    _, text = frontmatter("make")
    for needed in ("The teacher's questions stay the teacher's.", "never answered, hinted at, pointed to",
                   "Speaker notes don't count", "If the slides themselves answer a question, that's content",
                   "are not put in the video unless the teacher asks",
                   '**"The teacher\'s questions (left open)"**', "None found.",
                   "which deck questions it shows open", "notes the style's guide lists for the wrap-up"):
        assert needed in text, needed
    site = text.split("## Site mode", 1)[1]
    assert "deck questions left open" in site


def test_reference_chapter_shows_a_deck_question_open():
    sample = PLUGIN / "skills/make/references/sample"
    ids = [s["id"] for s in json.loads((sample / "script.json").read_text(encoding="utf-8"))["scenes"]]
    assert ids.index("tq") < ids.index("q1") and "ta" not in ids
    scenes = (sample / "scenes.js").read_text(encoding="utf-8")
    assert "badge: \"YOUR TEACHER'S QUESTION\"" in scenes and 'badge: "EXTRA QUESTION"' in scenes


def _quiz_choice_draws(choices, **opts):
    """Draw one quizQ frame in Chromium and return each choice's (label, font, right edge) as fillText drew it."""
    from playwright.sync_api import sync_playwright
    engine = (PLUGIN / "engine/engine.js").read_text(encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.set_content('<canvas id="c" width="1920" height="1080"></canvas>')
        pg.add_script_tag(content=engine)
        draws = pg.evaluate("""([choices, opts]) => {
            const cv = document.createElement('canvas'); cv.width = 1920; cv.height = 1080;
            const g = cv.getContext('2d'), out = [], fill = g.fillText.bind(g);
            g.fillText = (s, x, y) => { out.push({ s, font: g.font, y, right: x + g.measureText(s).width }); fill(s, x, y); };
            Engine.quizQ(g, 5, { end: 1, dur: 6 }, { q: 'Review', choices, ...opts });
            // the engine draws word by word: one row per baseline, labelled by its first word ("A." or "1.")
            const rows = new Map();
            for (const d of out) { const r = rows.get(d.y) || { words: [], font: d.font, right: 0 }; r.words.push(d.s); r.right = Math.max(r.right, d.right); rows.set(d.y, r); }
            return [...rows.values()].filter(r => /^([A-Z]|\\d+)\\.$/.test(r.words[0]))
                .map(r => ({ s: r.words.join(' '), font: r.font, right: r.right }));
        }""", [choices, opts])
        b.close()
    return draws


CARD_RIGHT = 120 + 1000   # quizQ's choice cards span x 120..1120


def test_quiz_choices_fit_their_cards(browser_ok):
    long = ["Name the three main steps of the water cycle.", "Which step turns liquid into gas?",
            "Are clouds made of gas or liquid?"]
    draws = _quiz_choice_draws(long)
    assert len(draws) == 3
    assert all(d["right"] <= CARD_RIGHT - 20 for d in draws), draws


def test_short_quiz_choices_keep_their_size(browser_ok):
    draws = _quiz_choice_draws(["Evaporation", "Condensation", "Precipitation"])
    assert len(draws) == 3
    assert all("44px" in d["font"] for d in draws), draws


def test_teacher_questions_are_numbered_not_lettered(browser_ok):
    qs = ["Name the three main steps.", "Which step turns liquid into gas?", "Are clouds gas or liquid?"]
    assert [d["s"][:3] for d in _quiz_choice_draws(qs, numbered=True)] == ["1. ", "2. ", "3. "]
    assert [d["s"][:3] for d in _quiz_choice_draws(qs)] == ["A. ", "B. ", "C. "]


def test_reference_and_guide_number_the_teachers_questions():
    scenes = (PLUGIN / "skills/make/references/sample/scenes.js").read_text(encoding="utf-8")
    tq = next(line for line in scenes.splitlines() if line.startswith("scene('tq'"))
    assert "numbered: true" in tq
    school = (PLUGIN / "styles/school/guide.md").read_text(encoding="utf-8")
    assert "`numbered: true`" in school
    guide = (PLUGIN / "skills/make/references/guide.md").read_text(encoding="utf-8")
    assert "`numbered: true` numbers the lines 1., 2., 3." in guide


def test_make_skill_offers_only_allowed_voices():
    _, text = frontmatter("make")
    assert "Allowed voices" in text


def test_site_mode_plan_card_copies_quantities():
    _, text = frontmatter("make")
    assert '"quantities"' in text.split("## Site mode", 1)[1]


def test_the_deck_numbers_are_never_changed():
    guide = (PLUGIN / "skills/make/references/guide.md").read_text(encoding="utf-8")
    rules = guide.split("## Numbers from the deck", 1)[1].split("\n## ", 1)[0]
    for phrase in ("exactly as in the deck's text", "the chapter file `LV chapter` wrote", "word for word",
                   "`WORK/deck/slides.md`", "same kind of chart", "every category and every series",
                   "never leave a deck chart out", "never shown or said", "0.58 → 58%", "Before `stills`"):
        assert phrase in rules, phrase
    _, text = frontmatter("make")
    step6 = text.split("## 6. Reference chapter", 1)[1].split("## 7.", 1)[0]
    assert "Numbers from the deck" in step6
    assert step6.index('LV chapter "WORK" 1') < step6.index("1. Write `script.json`")    # the chapter file comes first
    plan = text.split("## 4. Plan and approval gate", 1)[1].split("## 5.", 1)[0]
    assert "`Slides: 4-14`" in plan and "`estimate` refuses" in plan
    brief = text.split("## 3. Content brief", 1)[1].split("## 4.", 1)[0]
    assert "chart" in brief and "values" in brief


def test_scenes_name_the_deck_slide_they_show():
    guide = (PLUGIN / "skills/make/references/guide.md").read_text(encoding="utf-8")
    assert '`slide` (the number of the deck slide' in guide
    sample = json.loads((PLUGIN / "skills/make/references/sample/script.json").read_text(encoding="utf-8"))
    slides = {s["id"]: s.get("slide") for s in sample["scenes"]}
    assert slides == {"hook": 1, "evaporation": 2, "condensation": 3, "precipitation": 4, "tq": 6,
                      "q1": None, "a1": None, "outro": None}


def test_make_skill_loads_only_what_a_turn_needs():
    """SKILL.md holds what every turn needs; the steps are in two files, each read only by the turns that use them."""
    make = PLUGIN / "skills/make"
    skill = (make / "SKILL.md").read_text(encoding="utf-8")
    plan = (make / "references/plan-steps.md").read_text(encoding="utf-8")
    build = (make / "references/build-steps.md").read_text(encoding="utf-8")
    assert len(skill.encode()) < 16_000          # what every turn loads; it was 27 KB with every step in it
    whole = make_skill_text()
    for n, part in ((0, plan), (1, plan), (2, plan), (3, plan), (4, plan), (5, build), (6, build), (7, build), (8, build)):
        assert f"\n## {n}. " in part and whole.count(f"\n## {n}. ") == 1, n
    assert not re.search(r"^## \d\. ", skill, re.M)
    for name in ("references/plan-steps.md", "references/build-steps.md", "references/cowork.md"):
        assert f"${{CLAUDE_SKILL_DIR}}/{name}" in skill, name
    site = skill.split("## Site mode", 1)[1]
    rule = " ".join(site.split("**Steps for this turn:**", 1)[1].split("\n\n", 1)[0].split())
    assert "`start`, `answer` and `change` turns read `references/plan-steps.md`" in rule
    assert "`approve`, `feedback` and `continue` turns read `references/build-steps.md`" in rule
    assert "Site mode: the `start` and `answer` turns" in plan and "Cowork" not in plan + build
    assert "In a Cowork cloud session" in skill and "LV keys load" not in skill


def _draws(scene_js):
    """Draw one frame with `scene_js` (a function of the context g) in Chromium; return every fillText and strokeText
    call (its text, kind, font, fill colour, x, baseline and measured width) and what `scene_js` returned."""
    from playwright.sync_api import sync_playwright
    engine = (PLUGIN / "engine/engine.js").read_text(encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.set_content('<canvas id="c" width="1920" height="1080"></canvas>')
        pg.add_script_tag(content=engine)
        got = pg.evaluate("""(js) => {
            const cv = document.createElement('canvas'); cv.width = 1920; cv.height = 1080;
            const g = cv.getContext('2d'), out = [];
            for (const kind of ['fillText', 'strokeText']) {
                const draw = g[kind].bind(g);
                g[kind] = (s, x, y) => { out.push({ s, kind, font: g.font, x, y, w: g.measureText(s).width,
                    fill: typeof g.fillStyle === 'string' ? g.fillStyle : null }); draw(s, x, y); };
            }
            const value = (new Function('g', 'Engine', js))(g, Engine);
            return { out, value: value === undefined ? null : value };
        }""", scene_js)
        b.close()
    return got["out"], got["value"]


def _text_rows(scene_js):
    """Draw one frame with `scene_js` (a function of the context g) in Chromium; return each row of text as fillText
    drew it: its words, font, baseline and size in px."""
    rows = {}
    for d in _draws(scene_js)[0]:
        if d["kind"] == "fillText":
            rows.setdefault(d["y"], {"words": [], "font": d["font"], "y": d["y"]})["words"].append(d["s"])
    return [{"s": "".join(r["words"]), "font": r["font"], "y": r["y"],
             "size": float(re.search(r"(\d+(?:\.\d+)?)px", r["font"]).group(1))} for r in rows.values()]


RECAP_TOP, RECAP_GAP = 250, 130   # recap's first card and the default step between cards (cards are gap - 24 tall)


def _recap_rows(items):
    js = f"Engine.recap(g, 9, {{ end: 9, dur: 10 }}, {json.dumps(items)}, {json.dumps([0] * len(items))}, {{ title: 'Recap' }});"
    return [r for r in _text_rows(js) if r["y"] > RECAP_TOP]


def _card_of(row):
    return (row["y"] - RECAP_TOP) // RECAP_GAP


def test_a_long_recap_line_stays_inside_its_card(browser_ok):
    long = "Bankruptcy itself just shifts ownership; in reality it has *direct and indirect costs* for every firm"
    rows = _recap_rows([long, "Financial distress costs reduce firm value", "D* maximizes VL"])
    for r in rows:
        top = RECAP_TOP + _card_of(r) * RECAP_GAP
        assert r["y"] - 0.82 * r["size"] >= top + 8, r                    # the glyphs' top clears the card's top
        assert r["y"] + 0.22 * r["size"] <= top + RECAP_GAP - 24 - 8, r   # and their descenders its bottom


def test_recap_lines_shrink_together_to_stay_on_one_line(browser_ok):
    # one line at 40 px or so, two at 44: every item gets the same smaller size and one row each
    almost = "Trade-off theory: VL = VU + PV(tax shield) - PV(distress costs), and D∗ maximizes VL"
    rows = _recap_rows([almost, "Financial distress costs reduce firm value"])
    assert len(rows) == 2, rows
    assert rows[0]["size"] == rows[1]["size"] < 44, rows


def test_short_recap_lines_keep_their_size(browser_ok):
    rows = _recap_rows(["Evaporation: liquid to gas", "Condensation: gas to droplets"])
    assert [r["size"] for r in rows] == [44, 44], rows


def test_a_quiz_answer_names_its_choice(browser_ok):
    js = "Engine.quizA(g, 5, { end: 1, dur: 6 }, { choice: 'B', answer: 'Condensation', why: 'Cold air.' });"
    assert any(r["s"].startswith("B.") and "Condensation" in r["s"] for r in _text_rows(js))


def test_a_quiz_answer_without_a_choice_shows_only_the_answer(browser_ok):
    js = "Engine.quizA(g, 5, { end: 1, dur: 6 }, { answer: 'Condensation', why: 'Cold air.' });"
    assert any(r["s"] == "Condensation" for r in _text_rows(js))


def test_guides_and_reference_pass_the_answers_choice():
    guide = (PLUGIN / "skills/make/references/guide.md").read_text(encoding="utf-8")
    assert "quizA(g, t, s, {answer, why, choice})" in guide
    school = (PLUGIN / "styles/school/guide.md").read_text(encoding="utf-8")
    assert "`choice`" in school
    scenes = (PLUGIN / "skills/make/references/sample/scenes.js").read_text(encoding="utf-8")
    a1 = next(line for line in scenes.splitlines() if line.startswith("scene('a1'"))
    assert "choice: 'A'" in a1


def test_a_long_quiz_answer_never_runs_into_its_explanation(browser_ok):
    js = ("Engine.quizA(g, 5, { end: 1, dur: 6 }, { choice: 'B', answer: 'The value of the levered firm rises at first, "
          "then falls', why: 'The *tax shield* adds value until distress costs bite.' });")
    rows = _text_rows(js)
    answer = [r for r in rows if r["font"].startswith("800")]
    why = [r for r in rows if r["font"].startswith("500")]
    assert answer and why
    assert max(r["y"] + 0.22 * r["size"] for r in answer) <= min(r["y"] - 0.82 * r["size"] for r in why), rows


def test_short_recap_lines_keep_their_size_with_a_tight_gap(browser_ok):
    js = "Engine.recap(g, 9, { end: 9, dur: 10 }, ['Evaporation', 'Condensation'], [0, 0], { title: 'Recap', gap: 80 });"
    assert [r["size"] for r in _text_rows(js) if r["y"] > RECAP_TOP] == [44, 44]


# ---------- \* in slide text: a literal asterisk ----------
# The JS below is a raw Python string, so 'D\\*' is what an author types in scenes.js: the JS string D\*.

def _fills(js):
    return [(d["s"], d["fill"]) for d in _draws(js)[0] if d["kind"] == "fillText"]


def test_an_escaped_asterisk_draws_a_literal_one(browser_ok):
    js = r"Engine.text(g, 'D\\* maximizes *value*', 100, 100, { color: '#000000', accent: '#ff0000' });"
    assert _fills(js) == [("D*", "#000000"), (" ", "#000000"), ("maximizes", "#000000"), (" ", "#000000"),
                          ("value", "#ff0000")]


def test_an_escaped_asterisk_inside_an_accent_run_keeps_the_accent(browser_ok):
    js = r"Engine.text(g, '*D\\* rises* here', 100, 100, { color: '#000000', accent: '#ff0000' });"
    assert _fills(js) == [("D*", "#ff0000"), (" ", "#ff0000"), ("rises", "#ff0000"), (" ", "#000000"),
                          ("here", "#000000")]


def test_measure_counts_an_escaped_asterisk_as_one_character(browser_ok):
    draws, m = _draws(r"Engine.text(g, 'x\\*y', 0, 0, { size: 48 }); return Engine.measure(g, 'x\\*y', { size: 48 });")
    assert [d["s"] for d in draws] == ["x*y"]
    assert m["w"] == draws[0]["w"] and m["lines"] == 1


def test_wrapping_keeps_an_escaped_asterisk_with_its_word(browser_ok):
    js = r"""const s = 'aaaa \\*bbbb', o = { size: 48 }, w = Engine.measure(g, s, o).w;
        Engine.text(g, s, 0, 0, { ...o, maxW: w - 1 });
        return { w, fits: Engine.measure(g, s, { ...o, maxW: w }).lines, tight: Engine.measure(g, s, { ...o, maxW: w - 1 }).lines };"""
    draws, m = _draws(js)
    assert [r["s"] for r in _text_rows(js)] == ["aaaa", "*bbbb"]
    assert m["fits"] == 1 and m["tight"] == 2
    one_line = _draws(r"Engine.text(g, 'aaaa \\*bbbb', 0, 0, { size: 48 });")[0]
    assert m["w"] == sum(d["w"] for d in one_line)   # "aaaa", " ", "*bbbb": the backslash takes no room


def test_a_backslash_before_anything_else_is_drawn_as_before(browser_ok):
    js = r"Engine.text(g, 'C:\\temp a\\-b end\\', 100, 100, { color: '#000000' });"
    assert [s for s, _ in _fills(js)] == ["C:\\temp", " ", "a\\-b", " ", "end\\"]


def test_an_escaped_underscore_draws_a_literal_one_and_bold_still_works(browser_ok):
    draws = _draws(r"Engine.text(g, 'r\\_D and _bold_ x', 100, 100, { color: '#000000' });")[0]
    texts = [(d["s"], d["font"].startswith(("bold", "700"))) for d in draws if d["kind"] == "fillText"]
    assert texts == [("r_D", False), (" ", False), ("and", False), (" ", False), ("bold", True), (" ", False),
                     ("x", False)]


def test_an_intro_title_marquee_shows_an_escaped_asterisk(browser_ok):
    js = r"""window.TIMING = { duration: 30, chapter: '', scenes: [{ id: 'x', start: 0, dur: 30, lead: 0, words: [] }] };
        Engine.intro(g, 1.5, { dur: 12, end: 10, start: 0 }, { mood: 'kinetic', title: 'Why D\\* matters', name: 'Acme' });"""
    marquee = {d["s"] for d in _draws(js)[0] if d["kind"] == "strokeText"}
    assert any(s.startswith("WHY D* MATTERS") for s in marquee), marquee


def test_guide_documents_the_escaped_asterisk():
    guide = (PLUGIN / "skills/make/references/guide.md").read_text(encoding="utf-8")
    line = next(l for l in guide.splitlines() if l.startswith("- `text(g, str"))
    assert r"`\*`" in line and r"`'D\\*'`" in line and r"`\_`" in line
    assert "look-alike" in guide and "U+2217" in guide
