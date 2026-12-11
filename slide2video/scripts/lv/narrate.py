"""Narration: one take per scene (cached by the text spoken), word timings, the narration track. The text spoken is the
scene's `say` with the lesson's pronunciation list applied (`pronounce`); timings are of the words as written."""
from __future__ import annotations

import base64
import concurrent.futures as cf
import hashlib
import json
import os
import time
from pathlib import Path

from . import config, keys, net, paths, pronounce, tools, voices
from .util import NotFinished, UserError, read_json, read_text, run, write_json, write_text


def cache_key(voice: str, say: str) -> str:
    raw = f"{voice}|{config.ELEVEN_MODEL}|{json.dumps(config.VOICE_SETTINGS)}|{say}"
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


class NeedsNewTakes(UserError):
    """--cached-only found scenes without a recorded take: nothing is recorded, no other voice is tried."""


def words_from(al: dict) -> list[dict]:
    words, cur, s, e = [], "", None, None
    for ch, cs, ce in zip(al["chars"], al["starts"], al["ends"]):
        if ch.isspace():
            if cur:
                words.append({"w": cur, "s": round(s, 3), "e": round(e, 3)})
            cur, s = "", None
            continue
        if s is None:
            s = cs
        cur += ch
        e = ce
    if cur:
        words.append({"w": cur, "s": round(s, 3), "e": round(e, 3)})
    return words


def speak(text: str, voice: str, out: Path) -> None:
    body = {"text": text, "model_id": config.ELEVEN_MODEL, "voice_settings": config.VOICE_SETTINGS}
    url = f"{config.eleven_root()}/text-to-speech/{voice}/with-timestamps?output_format={config.ELEVEN_FORMAT}"
    d = net.request(url, data=body, headers={"xi-api-key": keys.get("ELEVENLABS_API_KEY")}, timeout=180)
    a = d.get("alignment") or {}
    write_json(out.with_suffix(".json"), {"chars": a.get("characters", []), "starts": a.get("character_start_times_seconds", []),
                                          "ends": a.get("character_end_times_seconds", [])})
    out.write_bytes(base64.b64decode(d["audio_base64"]))  # the mp3 is the cache marker, so it is written last


def build_timing(spec: dict, takes: dict) -> dict:
    """Pure: scenes + {id: (speech_seconds, words, audio_relpath)} -> timing dict."""
    t, out = 0.0, []
    for sc in spec["scenes"]:
        lead, tail, hold = sc.get("lead", 0.5), sc.get("tail", 0.7), sc.get("hold", 0)
        speech, words, audio = takes.get(sc["id"], (0.0, [], None))
        words = [{**w, "s": round(w["s"] + lead, 3), "e": round(w["e"] + lead, 3)} for w in words]
        dur = max(sc.get("min", 0), lead + speech + tail + hold)
        out.append({"id": sc["id"], "start": round(t, 3), "dur": round(dur, 3), "lead": lead,
                    "speech": round(speech, 3), "words": words, "audio": audio})
        t += dur
    return {"chapter": spec.get("chapter", ""), "title": spec.get("title", ""), "duration": round(t, 3), "scenes": out}


def _service_message(detail: str) -> str:
    """ElevenLabs' own explanation (e.g. "You have 12 credits remaining"), if the error body has one."""
    try:
        d = json.loads(detail).get("detail")
    except (ValueError, AttributeError):
        return ""
    return str(d.get("message", "")).strip() if isinstance(d, dict) else str(d or "").strip()


def narration_error(e: net.ApiError, done: int, total: int) -> str:
    msg = (f"Narration stopped after {done} of {total} new scenes ({e.host} said {e.status}). "
           "Finished scenes are saved and won't be paid for again.")
    said = _service_message(e.detail)
    if said:
        msg += f" ElevenLabs says: {said[:240]}"
    d = e.detail.lower()
    if "missing_permissions" in d or "permission" in d:
        msg += (" The key can't use Text to Speech: edit it at https://elevenlabs.io/app/developers/api-keys, set "
                "Text to Speech to Access, then run `narrate` again.")
    elif "quota" in d or e.status == 402:
        msg += (" Your ElevenLabs credits for this month are used up: run `keys check` to see what's left, "
                "or upgrade the plan, then run `narrate` again.")
    elif e.status == 401:
        msg += " The ElevenLabs key was rejected or can't use Text to Speech: run `keys check`."
    elif e.status == 429:
        msg += " ElevenLabs is limiting requests: wait a minute and run `narrate` again."
    else:
        msg += f" Details: {e.detail[:200]}"
    return msg


def check_slides(spec: dict, ch: Path) -> None:
    """Each scene's optional `slide` is a slide number of the deck (1 to its count, when ingest recorded one)."""
    deck = paths.lesson(Path(ch).resolve().parent).work / "deck" / "deck.json"
    count = read_json(deck).get("slides") if deck.exists() else None
    for sc in spec["scenes"]:
        n = sc.get("slide")
        if n is None:
            continue
        if type(n) is not int or n < 1 or (count is not None and n > count):
            span = f" (1 to {count})" if count is not None else ""
            raise UserError(f'Scene "{sc.get("id")}": "slide" must be a slide number of the deck{span}.')


def narrate(ch: Path, speak_fn=None, workers: int = config.NARRATION_WORKERS, cached_only: bool = False,
            seconds: float | None = None) -> dict:
    """Voice every scene with the first voice in the chain that works for the whole chapter. With `seconds`, stop
    starting new takes once they would end after that many seconds (at least one take is always made) and raise
    NotFinished if scenes are left: the takes made are kept, so the next run records only the rest."""
    deadline = None if seconds is None else time.monotonic() + seconds
    p = paths.chapter(ch)
    spec = read_json(p.code / "script.json")
    check_slides(spec, ch)
    listed = pronounce.for_lesson(p.code.parent, lambda m: print(f"note: {m}", flush=True))  # a broken line is skipped
    if speak_fn is not None:  # a single, caller-supplied voice (tests, tools)
        return _narrate(p, spec, "elevenlabs", speak_fn, workers, cached_only, deadline, listed)
    order = voices.chain(spec)
    for k, provider in enumerate(order):
        try:
            return _narrate(p, spec, provider, None, workers, cached_only, deadline, listed)
        except (NeedsNewTakes, NotFinished):
            raise
        except (voices.VoiceUnavailable, UserError) as e:
            if k == len(order) - 1:
                if isinstance(e, UserError):
                    raise
                msg = f"{voices.LABELS[provider]} didn't work for this chapter: {e}."
                ok = voices.allowed()
                if ok != voices.ORDER:
                    msg += f" This setup allows only these voices: {', '.join(voices.LABELS[n] for n in ok)}."
                raise UserError(msg) from None
            print(f"note: {voices.LABELS[provider]} didn't work for this chapter: {e}\n"
                  f"      Using {voices.LABELS[order[k + 1]]} instead.", flush=True)
    raise UserError("no narration voice worked")  # unreachable: chain() never returns an empty list


def _take(provider: str, say: str, voice: str, f: Path) -> None:
    """One scene's take: f (mp3, the cache marker, written last) plus f.json with its word timings."""
    if provider == "elevenlabs":
        speak(say, voice, f)
        return
    part = f.with_name(f.stem + ".part.mp3")
    words = voices.SPEAKERS[provider](say, voice, part)
    write_json(f.with_suffix(".json"), {"words": words})
    os.replace(part, f)


def _words(f: Path) -> list[dict]:
    d = read_json(f.with_suffix(".json"))
    return d["words"] if "words" in d else words_from(d)


def _out_of_time(deadline: float | None, took: list[float]) -> bool:
    """Whether a take started now would likely end after the deadline (judged by the takes so far)."""
    if deadline is None:
        return False
    return time.monotonic() + (max(took) if took else 0.0) > deadline


def _narrate(p: paths.ChapterPaths, spec: dict, provider: str, speak_fn, workers: int, cached_only: bool = False,
             deadline: float | None = None, listed: list[tuple[str, str]] = ()) -> dict:
    voice = voices.voice_for(provider, spec)
    vd = p.voice
    vd.mkdir(parents=True, exist_ok=True)
    files, jobs, silent, spelled = {}, [], {}, {}
    for sc in spec["scenes"]:
        say = sc.get("say", "").strip()
        if not say:
            continue
        if provider == "none":
            silent[sc["id"]] = say
            continue
        r = spelled[sc["id"]] = pronounce.respell(say, listed)
        spoken = r.spoken  # the take is of the text the voice says, so a changed respelling records the scene again
        key = cache_key(voice, spoken) if provider == "elevenlabs" else voices.cache_key(provider, voice, spoken)
        f = vd / f"{sc['id']}-{key}.mp3"
        files[sc["id"]] = f
        if not f.exists():
            jobs.append((spoken, f))
    if jobs and cached_only:
        need = [f.name.rsplit("-", 1)[0] for _, f in jobs]
        raise NeedsNewTakes(f"{p.name}: {len(jobs)} scene(s) have no recorded take with {voices.LABELS[provider]}: "
                            f"{', '.join(need)}. Nothing was recorded; run `narrate` without --cached-only to record them.")
    if jobs and provider == "elevenlabs" and speak_fn is None:
        keys.get("ELEVENLABS_API_KEY")  # fail early with the friendly message
    fn = speak_fn or (lambda say, v, f: _take(provider, say, v, f))

    def timed(say, v, f) -> float:
        t0 = time.monotonic()
        fn(say, v, f)
        return time.monotonic() - t0

    done, took = 0, []
    parallel = workers if provider == "elevenlabs" else 1  # the free voices dislike parallel calls
    ex = cf.ThreadPoolExecutor(parallel)
    queue, running = list(jobs), set()
    try:
        while queue or running:
            # a take starts only while it would likely end in time; the first one always starts
            while queue and len(running) < parallel and (not (done or running) or not _out_of_time(deadline, took)):
                say, f = queue.pop(0)
                running.add(ex.submit(timed, say, voice, f))
            if not running:
                break
            finished, running = cf.wait(running, return_when=cf.FIRST_COMPLETED)
            for fu in finished:
                took.append(fu.result())
                done += 1
                print(f"  voiced {done}/{len(jobs)}", flush=True)
    except (net.ApiError, voices.VoiceUnavailable) as e:
        ex.shutdown(wait=True, cancel_futures=True)  # don't keep spending on scenes still in the queue
        if isinstance(e, voices.VoiceUnavailable):
            raise
        saved = sum(1 for _, f in jobs if f.exists())
        raise UserError(narration_error(e, saved, len(jobs))) from None
    finally:
        ex.shutdown(wait=True)
    if queue:
        (p.build / "timing.js").unlink(missing_ok=True)  # an older narration's timing no longer matches the script
        raise NotFinished(f"Narration isn't finished: {done} of {len(jobs)} new scenes recorded so far, {len(queue)} "
                          "left. Run the same narrate command again to record the rest (recorded scenes are kept).")
    takes = {sid: (tools.duration(f), spelled[sid].written_words(_words(f)), f.name) for sid, f in files.items()}
    for sid, say in silent.items():
        dur = voices.reading_time(say)
        takes[sid] = (dur, voices.estimate_words(say, dur), None)
    T = build_timing(spec, takes)
    T["narrator"] = provider
    write_text(p.build / "timing.js", "window.TIMING = " + json.dumps(T) + ";\n")
    narration_track(p.code, T)
    print(f"voice: {voices.LABELS[provider]}" if files or silent else "voice: none (no narration in this chapter)",
          flush=True)
    return T


def read_timing(ch: Path) -> dict:
    p = paths.chapter(ch)
    f = p.build / "timing.js"
    if not f.exists():
        raise UserError(f"{p.name}: no narration yet. Run `narrate` first.")
    return json.loads(read_text(f).split("=", 1)[1].strip().rstrip(";"))


def narration_track(ch: Path, T: dict) -> Path:
    p = paths.chapter(ch)
    out = p.build / "narration.mp3"
    total = T["duration"]
    voiced = [s for s in T["scenes"] if s["audio"]]
    if not voiced:
        run(tools.ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", total, "-b:a", "192k", out)
        return out
    ins, flt = [], []
    for i, s in enumerate(voiced):
        ins += ["-i", str(p.voice / Path(s["audio"]).name)]
        ms = int((s["start"] + s["lead"]) * 1000)
        flt.append(f"[{i}:a]adelay={ms}|{ms},aformat=channel_layouts=stereo[a{i}]")
    flt.append("".join(f"[a{i}]" for i in range(len(voiced))) + f"amix=inputs={len(voiced)}:normalize=0,apad=whole_dur={total}[out]")
    run(tools.ffmpeg(), "-v", "error", "-y", *ins, "-filter_complex", ";".join(flt), "-map", "[out]", "-t", total,
        "-ar", 44100, "-b:a", "192k", out)
    return out
