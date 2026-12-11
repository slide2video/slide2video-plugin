"""The lesson's pronunciation list (plan.md's Pronunciation section): what the voice is sent, and captions and cues
that still show and match the words as written."""
import base64
import json
import subprocess

import pytest

from lv import captions, config, narrate, pronounce, tools, voices
from lv.util import UserError, write_text

PLAN = """# Plan

Approved 2026-12-10.

## Chapter 1 — Leverage

Slides: 1-3

## Pronunciation

Words the voice may get wrong, and how to say them:

- levered → LEV-erd
- `Modigliani` -> mo-dee-LYAH-nee
* **WACC** → wack (rhymes with track)
"""


# ---- the list in plan.md -------------------------------------------------------------------------------------------

def test_entries_read_the_pronunciation_section():
    assert pronounce.entries(PLAN) == [("levered", "LEV-erd"), ("Modigliani", "mo-dee-LYAH-nee"), ("WACC", "wack")]


def test_no_section_or_no_plan_means_no_entries():
    assert pronounce.entries("") == []
    assert pronounce.entries("# Plan\n\n## Chapter 1 — X\n\nSlides: 1\n- levered → LEV-erd\n") == []


def test_the_section_ends_at_the_next_heading_and_any_level_counts():
    plan = "### Pronunciations\nlevered -> LEV-erd\n\n## Chapter 2 — Y\n- beta → BAY-tuh\n"
    assert pronounce.entries(plan) == [("levered", "LEV-erd")]


def test_an_entry_with_an_empty_side_is_skipped_with_a_note():
    notes = []
    assert pronounce.entries("## Pronunciation\n- levered →\n- beta → BAY-tuh\n", notes.append) == [("beta", "BAY-tuh")]
    assert pronounce.entries("## Pronunciation\n-  -> LEV-erd\n", notes.append) == []
    assert len(notes) == 2 and all("Pronunciation" in n and "skipped" in n for n in notes)


def test_a_second_respelling_of_one_word_is_skipped_with_a_note():
    notes = []
    assert pronounce.entries("## Pronunciation\n- levered → LEV-erd\n- Levered → leverd\n", notes.append) == \
        [("levered", "LEV-erd")]
    assert len(notes) == 1 and "levered" in notes[0].lower() and "leverd" in notes[0]
    notes.clear()
    assert pronounce.entries("## Pronunciation\n- levered → LEV-erd\n- levered → LEV-erd\n", notes.append) == \
        [("levered", "LEV-erd")]
    assert notes == []


def test_entries_without_a_listener_still_skip_quietly():
    assert pronounce.entries("## Pronunciation\n- levered →\n- beta → BAY-tuh\n") == [("beta", "BAY-tuh")]


# ---- the spoken text -----------------------------------------------------------------------------------------------

LIST = [("levered", "LEV-erd"), ("levered beta", "LEV-erd BAY-tuh"), ("Modigliani Miller", "mo-dee-LYAH-nee MILL-er")]


def test_whole_words_any_case_are_replaced():
    r = pronounce.respell("Levered firms, unlevered firms and the levered.", LIST)
    assert r.spoken == "LEV-erd firms, unlevered firms and the LEV-erd."


def test_the_longest_entry_wins():
    assert pronounce.respell("A levered beta.", LIST).spoken == "A LEV-erd BAY-tuh."


def test_text_without_a_listed_word_is_the_same_text():
    say = "Water  follows salt.\nAlways."
    assert pronounce.respell(say, LIST).spoken is say
    assert pronounce.respell(say, []).spoken is say


# ---- word timings back onto the written words ----------------------------------------------------------------------

def _timed(text, step=0.1):
    """One timing per whitespace word of text, as the voices give them."""
    return [{"w": w, "s": round(i * step, 3), "e": round(i * step + step * 0.8, 3)} for i, w in enumerate(text.split())]


def test_timings_map_back_to_the_written_words():
    say = "The levered firm."
    r = pronounce.respell(say, [("levered", "lev erd")])   # one written word, two spoken ones
    words = r.written_words(_timed(r.spoken))
    assert [w["w"] for w in words] == ["The", "levered", "firm."]
    assert words[1]["s"] == 0.1 and words[1]["e"] == 0.28   # from "lev" to "erd"
    assert words[2]["s"] == 0.3


def test_several_written_words_share_their_respelling_timing():
    say = "Modigliani Miller said so."
    r = pronounce.respell(say, LIST)
    words = r.written_words(_timed(r.spoken))
    assert [w["w"] for w in words] == say.split()
    assert words[0]["s"] == 0.0 and words[1]["e"] == 0.18 and words[0]["e"] <= words[1]["s"]


def test_timings_that_split_the_words_differently_still_give_the_written_words():
    say = "A levered firm — really."
    r = pronounce.respell(say, LIST)
    # a voice that drops the dash and splits the respelling at its hyphen
    words = r.written_words([{"w": "A", "s": 0, "e": .1}, {"w": "LEV", "s": .2, "e": .3}, {"w": "erd", "s": .3, "e": .4},
                             {"w": "firm", "s": .5, "e": .6}, {"w": "really.", "s": .7, "e": .9}])
    assert [w["w"] for w in words] == say.split()
    assert words[1]["s"] == 0.2 and words[1]["e"] == 0.4


def test_unchanged_text_keeps_the_voices_own_timings():
    say = "Water follows salt."
    timed = _timed(say)
    assert pronounce.respell(say, LIST).written_words(timed) is timed


# ---- narrate with every voice --------------------------------------------------------------------------------------

def _plan(ch, text):
    write_text(ch.parent / "plan.md", text)


def _caption_text(T):
    return " ".join(t for _, _, t in captions.segments(T))


def test_narrate_sends_the_respelling_and_captions_show_the_word(make_chapter, fake_speak):
    ch = make_chapter([{"id": "a", "say": "A levered firm borrows."}, {"id": "b", "say": "Water follows salt."}])
    _plan(ch, PLAN)
    T = narrate.narrate(ch, speak_fn=fake_speak)
    assert fake_speak.calls == ["A LEV-erd firm borrows.", "Water follows salt."]
    assert [w["w"] for w in T["scenes"][0]["words"]] == ["A", "levered", "firm", "borrows."]
    assert "LEV" not in _caption_text(T) and "levered" in _caption_text(T)
    assert "LEV" not in captions.vtt(T)


def test_takes_are_cached_by_the_spoken_text(make_chapter, fake_speak):
    ch = make_chapter([{"id": "a", "say": "A levered firm borrows."}, {"id": "b", "say": "Water follows salt."}])
    _plan(ch, PLAN)
    narrate.narrate(ch, speak_fn=fake_speak)
    voice = config.DEFAULT_VOICE
    assert (ch / "build/voice" / f"a-{narrate.cache_key(voice, 'A LEV-erd firm borrows.')}.mp3").exists()
    narrate.narrate(ch, speak_fn=fake_speak)
    assert len(fake_speak.calls) == 2                       # nothing changed: nothing recorded
    _plan(ch, PLAN.replace("LEV-erd", "leverd"))
    narrate.narrate(ch, speak_fn=fake_speak)
    assert fake_speak.calls[2:] == ["A leverd firm borrows."]   # only the scene with the word again
    _plan(ch, PLAN.replace("- levered → LEV-erd\n", ""))
    narrate.narrate(ch, speak_fn=fake_speak)
    assert fake_speak.calls[3:] == ["A levered firm borrows."]


def _fake_free_voice(calls):
    def speak(text, voice, out):
        calls.append(text)
        subprocess.run([tools.ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i",
                        "anullsrc=r=44100:cl=mono", "-t", "1.5", "-b:a", "128k", str(out)], check=True)
        return voices.estimate_words(text, 1.5)
    return speak


@pytest.mark.parametrize("provider", ["edge", "system"])
def test_the_free_voices_get_the_respelling_too(make_chapter, monkeypatch, provider):
    calls = []
    monkeypatch.setitem(voices.SPEAKERS, provider, _fake_free_voice(calls))
    ch = make_chapter([{"id": "a", "say": "Modigliani Miller on levered firms."}], narrator=provider)
    _plan(ch, PLAN)
    T = narrate.narrate(ch)
    assert calls == ["mo-dee-LYAH-nee Miller on LEV-erd firms."]
    assert [w["w"] for w in T["scenes"][0]["words"]] == ["Modigliani", "Miller", "on", "levered", "firms."]


def test_captions_only_shows_the_written_words(make_chapter):
    ch = make_chapter([{"id": "a", "say": "A levered firm."}], narrator="none")
    _plan(ch, PLAN)
    T = narrate.narrate(ch)
    assert [w["w"] for w in T["scenes"][0]["words"]] == ["A", "levered", "firm."]


# ---- ElevenLabs: the request, and lessons without a list -----------------------------------------------------------

@pytest.fixture
def eleven(monkeypatch, tmp_path):
    """ElevenLabs answered locally: every request is kept, the audio is real silence, the alignment is the text's."""
    monkeypatch.setenv("ELEVENLABS_API_KEY", "sk_test_not_a_real_key_000000")
    mp3 = tmp_path / "silence.mp3"
    subprocess.run([tools.ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i",
                    "anullsrc=r=44100:cl=mono", "-t", "2", "-b:a", "128k", str(mp3)], check=True)
    audio = base64.b64encode(mp3.read_bytes()).decode()
    sent = []

    def request(url, data=None, headers=None, timeout=None):
        sent.append(json.dumps({"url": url, "data": data, "headers": headers, "timeout": timeout}, sort_keys=True))
        text = data["text"]
        return {"audio_base64": audio, "alignment": {"characters": list(text),
                                                     "character_start_times_seconds": [i * 0.03 for i in range(len(text))],
                                                     "character_end_times_seconds": [(i + 1) * 0.03 for i in range(len(text))]}}
    monkeypatch.setattr(narrate.net, "request", request)
    return sent


SCENES = [{"id": "a", "say": "Debt makes a firm riskier."}, {"id": "b", "say": "Its beta goes up, as Hamada shows."}]


def _run(make_chapter, name, plan=None):
    ch = make_chapter(SCENES, name=name)
    if plan is not None:
        write_text(ch.parent / "plan.md", plan)
    else:
        (ch.parent / "plan.md").unlink(missing_ok=True)
    T = narrate.narrate(ch)
    return T, (ch / "build/timing.js").read_bytes(), captions.vtt(T)


def test_lessons_without_a_matching_entry_are_byte_identical(make_chapter, eleven):
    T0, timing0, vtt0 = _run(make_chapter, "ch1")
    req0 = sorted(eleven)   # scenes are voiced in parallel, so in any order
    # exactly today's request: the text as written, the model, the voice settings; nothing else
    body = json.loads(next(r for r in req0 if SCENES[0]["say"] in r))
    assert body["data"] == {"text": SCENES[0]["say"], "model_id": "eleven_multilingual_v2",
                            "voice_settings": config.VOICE_SETTINGS}
    assert body["url"].endswith(f"/text-to-speech/{config.DEFAULT_VOICE}/with-timestamps?output_format=mp3_44100_128")
    # today's captions: the voice's own words, from its alignment
    assert [w["w"] for w in T0["scenes"][1]["words"]] == SCENES[1]["say"].split()
    for name, plan in (("ch2", "# Plan\n\n## Chapter 1 — Debt\n\nSlides: 1\n"),
                       ("ch3", PLAN)):                       # a list, but none of its words are in these scenes
        eleven.clear()
        T, timing, vtt = _run(make_chapter, name, plan)
        assert sorted(eleven) == req0 and timing == timing0 and vtt == vtt0, name


def test_elevenlabs_gets_only_the_text_changed(make_chapter, eleven):
    ch = make_chapter([{"id": "a", "say": "A levered firm."}])
    _plan(ch, PLAN)
    T = narrate.narrate(ch)
    body = json.loads(eleven[0])["data"]
    assert body == {"text": "A LEV-erd firm.", "model_id": config.ELEVEN_MODEL, "voice_settings": config.VOICE_SETTINGS}
    assert [w["w"] for w in T["scenes"][0]["words"]] == ["A", "levered", "firm."]


def test_a_broken_line_is_skipped_and_narrate_says_so(make_chapter, monkeypatch, capsys):
    calls = []
    monkeypatch.setitem(voices.SPEAKERS, "edge", _fake_free_voice(calls))
    ch = make_chapter([{"id": "a", "say": "A levered firm with a high beta."}])
    _plan(ch, "## Pronunciation\n- levered →\n- beta → BAY-tuh\n")
    narrate.narrate(ch)   # the rest of the list still applies; the broken line is the teacher's to fix later
    assert [c for c in calls if "BAY-tuh" in c] and not [c for c in calls if "LEV" in c]
    out = capsys.readouterr().out
    assert "note:" in out and "Pronunciation" in out and "skipped" in out


def test_the_make_skill_asks_for_the_list_in_a_form_narrate_reads():
    from conftest import PLUGIN
    plan = (PLUGIN / "skills/make/references/plan-steps.md").read_text(encoding="utf-8")
    step4 = plan.split("## 4. Plan and approval gate", 1)[1].split("\n## ", 1)[0]
    assert "`## Pronunciation`" in step4
    example = step4.split("`levered → LEV-erd`", 1)
    assert len(example) == 2, "step 4 shows an entry"
    assert pronounce.entries("## Pronunciation\n- levered → LEV-erd\n") == [("levered", "LEV-erd")]
    guide = (PLUGIN / "skills/make/references/guide.md").read_text(encoding="utf-8")
    narration = guide.split("## Narration style", 1)[1]
    assert "Pronunciation" in narration and "as written" in narration


def test_timings_that_spell_something_else_are_spread_over_the_written_words():
    say = "A levered firm."
    r = pronounce.respell(say, LIST)
    words = r.written_words([{"w": "Uh", "s": 0.2, "e": 0.4}, {"w": "lever", "s": 0.5, "e": 0.9}, {"w": "firm.", "s": 1.0, "e": 1.4}])
    assert [w["w"] for w in words] == say.split()
    assert words[0]["s"] >= 0.2 and words[-1]["e"] <= 1.4


def test_entries_match_whatever_the_case_or_spacing():
    r = pronounce.respell("MODIGLIANI\n  miller and İstanbul.", LIST + [("istanbul", "ist-an-BOOL")])
    assert r.spoken.startswith("mo-dee-LYAH-nee MILL-er and ")


def test_two_listed_words_in_one_written_word_are_one_group():
    r = pronounce.respell("A levered/levered firm, re-levered.", LIST)
    assert r.spoken == "A LEV-erd/LEV-erd firm, re-LEV-erd."
    words = r.written_words(_timed(r.spoken))
    assert [w["w"] for w in words] == ["A", "levered/levered", "firm,", "re-levered."]


def test_a_section_under_a_chapter_and_windows_line_ends_count_too():
    plan = "## Chapter 1 — Debt\r\nSlides: 1\r\n\r\n### Pronunciation\r\n- levered → LEV-erd\r\n"
    assert pronounce.entries(plan) == [("levered", "LEV-erd")]


def test_a_dash_the_voice_skipped_at_the_end_still_maps():
    r = pronounce.respell("A levered firm —", LIST)
    words = r.written_words([{"w": "A", "s": 0, "e": .1}, {"w": "LEV-erd", "s": .2, "e": .5}, {"w": "firm", "s": .6, "e": .8}])
    assert [w["w"] for w in words] == ["A", "levered", "firm", "—"]
    assert words[1] == {"w": "levered", "s": 0.2, "e": 0.5} and words[3]["s"] == words[3]["e"] == 0.8


# ---- LV pronounce: which scenes a change to the list records again --------------------------------------------------

def _lesson(make_chapter):
    ch1 = make_chapter([{"id": "a", "say": "A levered firm."}, {"id": "b", "say": "No debt here."},
                        {"id": "c", "say": "Levered beta is higher."}], name="ch1")
    make_chapter([{"id": "a", "say": "Beta again."}], name="ch2")
    return ch1.parent


def test_a_new_entry_names_the_scenes_it_records_again(make_chapter):
    work = _lesson(make_chapter)
    write_text(work / "plan.md", "## Pronunciation\n- beta → BAY-tuh\n")
    got = pronounce.affected(work, "levered → LEV-erd")
    assert [(ch, sid) for ch, sid, _ in got] == [("ch1", "a"), ("ch1", "c")]
    assert [n for *_, n in got] == [len("A LEV-erd firm."), len("LEV-erd BAY-tuh is higher.")]


def test_a_changed_entry_counts_only_where_its_word_is(make_chapter):
    work = _lesson(make_chapter)
    write_text(work / "plan.md", "## Pronunciation\n- beta → BAY-tuh\n- levered → leverd\n")
    assert [(ch, sid) for ch, sid, _ in pronounce.affected(work, "beta -> BEE-tuh")] == [("ch1", "c"), ("ch2", "a")]


def test_the_same_entry_again_records_nothing(make_chapter):
    work = _lesson(make_chapter)
    write_text(work / "plan.md", "## Pronunciation\n- levered → LEV-erd\n")
    assert pronounce.affected(work, "Levered → LEV-erd") == []


def test_without_an_entry_it_lists_every_scene_the_list_changes(make_chapter):
    work = _lesson(make_chapter)
    write_text(work / "plan.md", "## Pronunciation\n- beta → BAY-tuh\n")
    assert [(ch, sid) for ch, sid, _ in pronounce.affected(work)] == [("ch1", "c"), ("ch2", "a")]


def test_an_entry_that_isnt_one_is_refused(make_chapter):
    with pytest.raises(UserError, match="word → respelling"):
        pronounce.affected(_lesson(make_chapter), "levered")


def test_lv_pronounce_prints_scenes_and_characters_and_changes_nothing(make_chapter, capsys):
    from lv import cli
    work = _lesson(make_chapter)
    plan = "## Pronunciation\n- beta → BAY-tuh\n"
    write_text(work / "plan.md", plan)
    before = sorted(p.name for p in work.rglob("*"))
    assert cli.main(["pronounce", str(work), "levered → LEV-erd"]) == 0
    out = capsys.readouterr().out
    assert "ch1: 2 scenes (a, c)" in out and f"{len('A LEV-erd firm.') + len('LEV-erd BAY-tuh is higher.')} characters" in out
    assert (work / "plan.md").read_text(encoding="utf-8") == plan and sorted(p.name for p in work.rglob("*")) == before
    assert cli.main(["pronounce", str(work), "zebra → ZEE-bruh"]) == 0
    assert "no scene" in capsys.readouterr().out.lower()


def test_the_make_skill_turns_feedback_about_a_word_into_an_entry():
    from conftest import PLUGIN
    skill = (PLUGIN / "skills/make/SKILL.md").read_text(encoding="utf-8")
    row = next(line for line in skill.splitlines() if line.startswith("| `feedback` |"))
    assert "Pronunciation" in row
    build = (PLUGIN / "skills/make/references/build-steps.md").read_text(encoding="utf-8")
    fix = build.split("### A word the voice says wrong", 1)[1].split("\n## ", 1)[0]
    for must in ("`LV pronounce", "never", "`say`", "plan.md", "offer"):
        assert must in fix, must


def test_a_table_row_reads_like_a_line():
    plan = "## Pronunciation\n\n| Word | Say it |\n|---|---|\n| levered | → LEV-erd |\n| `WACC` | -> wack |\n"
    assert pronounce.entries(plan) == [("levered", "LEV-erd"), ("WACC", "wack")]
