"""Command line: `uv run slide2video.py <command>`."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .util import NOT_FINISHED, NotFinished, UserError


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="slide2video", description="Turn a slide deck into narrated study videos.")
    p.add_argument("--version", action="version", version=f"slide2video {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="command")
    d = sub.add_parser("doctor", help="install and check everything, then render a 3-second test video")
    d.add_argument("--no-keys", action="store_true", help="skip the API key checks (for CI)")
    k = sub.add_parser("keys", help="open the keys file; `keys check` tests them; `keys paste elevenlabs|gemini` "
                                    "saves the key on the clipboard; `keys load FILE` imports a keys file (or .zip)")
    k.add_argument("action", nargs="?", choices=["open", "check", "paste", "load"], default="open")
    k.add_argument("target", nargs="?", help="paste: elevenlabs or gemini; load: the keys file")
    ini = sub.add_parser("init", help="optional: keep lessons in a project folder (text there, videos and paid media "
                                      "in a results folder)")
    ini.add_argument("--path", type=Path, required=True)
    wh = sub.add_parser("where", help="where a lesson's (or chapter's) files go")
    wh.add_argument("path", type=Path, nargs="?", default=Path("."))
    n = sub.add_parser("narrate", help="record narration for a chapter (cached; only changed scenes cost credits)")
    n.add_argument("chapter", type=Path)
    n.add_argument("--cached-only", action="store_true", help="never record a new take; fail and name the scenes "
                                                               "that need one")
    s = sub.add_parser("stills", help="contact sheet of frames at the given seconds")
    s.add_argument("chapter", type=Path)
    s.add_argument("times", type=float, nargs="+")
    r = sub.add_parser("render", help="render the finished MP4 and captions")
    r.add_argument("chapter", type=Path)
    r.add_argument("--workers", type=int)
    r.add_argument("--fps", type=int, default=30)
    r.add_argument("--out", type=Path)
    o = sub.add_parser("open", help="open a web page in the default browser")
    o.add_argument("url")
    a = sub.add_parser("asset", help="copy a deck image into a chapter's assets (upright, <=1600 px, JPEG-safe)")
    a.add_argument("src", type=Path)
    a.add_argument("dst", type=Path)
    a.add_argument("--max", type=int, default=1600)
    i = sub.add_parser("ingest", help="read a .pptx/.pdf deck into slide2video/_work/deck/")
    i.add_argument("deck", type=Path)
    i.add_argument("--work", type=Path)
    e = sub.add_parser("estimate", help="estimated ElevenLabs characters and Gemini dollars")
    e.add_argument("work", type=Path)
    e.add_argument("--chapters", type=int, help="plan stage: number of chapters (else count the written scripts)")
    e.add_argument("--minutes", type=float, default=5)
    e.add_argument("--clips", type=int, default=0)
    e.add_argument("--music", action="store_true")
    e.add_argument("--json", action="store_true", help="print the plan card's estimate (total and parts) as JSON")
    pro = sub.add_parser("pronounce", help="which scenes a change to plan.md's Pronunciation list would record again "
                                           "(reads only)")
    pro.add_argument("work", type=Path)
    pro.add_argument("entry", nargs="?", help="the entry to add or replace, as `word → respelling`")
    st = sub.add_parser("status", help="which chapters are done and what each needs next")
    st.add_argument("work", type=Path)
    chp = sub.add_parser("chapter", help="one chapter's slides and part of the brief (from plan.md's Slides: line), "
                                         "and a contact sheet of its pictures, next to slides.md")
    chp.add_argument("work", type=Path)
    chp.add_argument("n", type=int)
    sts = sub.add_parser("styles", help="the installed styles (School)")
    sts.add_argument("--json", action="store_true")
    sty = sub.add_parser("style", help="one style's questions, check, brief, outline, clips, music and guide path, as JSON")
    sty.add_argument("id")
    m = sub.add_parser("music", help="one Lyria music bed (~$0.08) into _work/music/bed.mp3")
    m.add_argument("work", type=Path)
    m.add_argument("--prompt", required=True)
    c = sub.add_parser("clip", help="one AI clip (~$1.02, 10 seconds) from a photo into _work/clips/")
    c.add_argument("image", type=Path)
    c.add_argument("--work", type=Path, required=True)
    c.add_argument("--name", required=True)
    c.add_argument("--prompt", required=True)
    c.add_argument("--frac", type=float, default=0.5)
    f = sub.add_parser("frames", help="turn a clip into JPEG frames for clip() in scenes.js")
    f.add_argument("clip", type=Path)
    f.add_argument("dest", type=Path)
    f.add_argument("--max", type=int)
    cd = sub.add_parser("card", help="check a site-mode card (site/card.json) before stopping")
    cd.add_argument("file", type=Path)
    pr = sub.add_parser("pair", help="connect this computer to slide2video.com (shows a code to type on the website)")
    pr.add_argument("--name", help="what the website calls this computer (default: its computer name)")
    wk = sub.add_parser("worker", help="take this computer's next job from slide2video.com and run it")
    mode = wk.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true", help="run at most one job, then exit (the default)")
    mode.add_argument("--watch", action="store_true",
                      help="keep running jobs as they come, keeping the computer awake, until stopped or disconnected")
    mode.add_argument("--status", action="store_true", help="show which account this computer is connected to")
    wk.add_argument("--api-key", action="store_true",
                    help="run Claude Code with the API key in ANTHROPIC_API_KEY instead of this computer's Claude sign-in")
    mode.add_argument("--turn", type=Path, metavar="TURN.json",
                      help="run the job in this file without taking one from the website or finishing it; "
                           "needs --card-out")
    wk.add_argument("--card-out", type=Path, metavar="CARD.json", help="where --turn writes the resulting card")
    pt = sub.add_parser("_part")   # one of render's workers: some pieces of the video
    for a in ("chapter", "folder"):
        pt.add_argument(a, type=Path)
    for a in ("fps", "size", "frames"):
        pt.add_argument(a, type=int)
    pt.add_argument("deadline", type=float)
    pt.add_argument("pieces", type=int, nargs="+")
    return p


def main(argv=None) -> int:
    # Line-buffered even when the output is a pipe (Claude Code's background Bash, a log file): `pair` prints its code
    # and then waits for minutes, and `worker` prints progress, so each line must show as soon as it's printed.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        except AttributeError:
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "worker" and (args.turn is None) != (args.card_out is None):
        parser.error("worker --turn and --card-out go together")
    try:
        from . import config
        config.migrate_home()
    except (OSError, RuntimeError) as e:      # never block a command over the one-time copy
        print(f"note: couldn't copy the old lesson-videos settings ({e}); they are still in place.", file=sys.stderr)
    try:
        return dispatch(args)
    except NotFinished as e:
        print(f"not finished: {e}")
        return NOT_FINISHED
    except UserError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001
        from . import net
        if isinstance(e, net.ApiError):
            print(f"error: {e}", file=sys.stderr)
            return 1
        raise
    except KeyboardInterrupt:
        return 130


def _site_mode_paths_ok(args) -> None:
    """In site mode every path argument must stay inside the lesson folder (LV_SITE_ROOT, which the worker sets; else the
    current directory, which Claude could change with cd), and no registered project folder (env or settings file) may
    redirect output elsewhere."""
    from . import project
    if os.environ.get("LESSON_VIDEOS_PROJECT") or project.project_home() is not None:
        raise UserError("A slide2video project folder can't be used while working for slide2video.com.")
    root = Path(os.environ.get("LV_SITE_ROOT") or Path.cwd()).resolve()
    for v in vars(args).values():
        for item in (v if isinstance(v, list) else [v]):
            if isinstance(item, Path):
                r = item.resolve()
                if r != root and root not in r.parents:
                    raise UserError(f"{item} is outside this lesson's folder; in site mode only files in the lesson folder can be used.")


CLIPS_OFF = ("No AI clips are left for this video project: they weren't chosen on slide2video.com, or the plan's clips "
             "are made. Plan and make no more, and leave them out of the plan.")


def _site_clips() -> int | None:
    """In site mode, the most AI clips this video project may have (LV_SITE_CLIPS, which the worker sets from the turn's
    `clips`), else None: no limit. A value that isn't a whole number counts as 0."""
    if os.environ.get("LV_SITE_MODE") != "1":
        return None
    value = os.environ.get("LV_SITE_CLIPS", "").strip()
    if not value:
        return None
    try:
        return max(0, int(value))
    except ValueError:
        return 0


def _plan_clips_ok(planned: int) -> None:
    """In site mode, refuses (UserError) a plan of more AI clips than the video project may have."""
    limit = _site_clips()
    if limit is not None and planned > limit:
        raise UserError(CLIPS_OFF if limit == 0 else f"This video project may have at most {limit} AI "
                        f"clip{'' if limit == 1 else 's'}: plan no more than that.")


def _clip_place():
    """In site mode with a clip limit, one of this step's clip places, taken before the clip is asked for
    (clips.reserve_place in LV_SITE_CLIP_LEDGER, the folder the worker keeps outside the lesson); None without a limit.
    Refused (UserError) with the limit 0, with no place left, or with a limit but no ledger (never so from the worker)."""
    from . import clips
    limit = _site_clips()
    if limit is None:
        return None
    if limit == 0:
        raise UserError(CLIPS_OFF)
    ledger = os.environ.get("LV_SITE_CLIP_LEDGER", "").strip()
    if not ledger:
        raise UserError("AI clips can't be made here: this step has nowhere to count them.")
    return clips.reserve_place(Path(ledger), limit)


def dispatch(args) -> int:
    from . import keys
    if os.environ.get("LV_SITE_MODE") == "1" and (
            args.cmd in ("open", "pair", "worker", "init") or (args.cmd == "keys" and args.action != "check")):
        raise UserError(f"{args.cmd} isn't available while working for slide2video.com.")
    if os.environ.get("LV_SITE_MODE") == "1":
        _site_mode_paths_ok(args)
    if args.cmd == "doctor":
        from . import doctor
        return doctor.run_doctor(args.no_keys)
    if args.cmd == "keys":
        if args.action == "paste":
            if args.target not in keys.SERVICES:
                raise UserError("Say which key: `keys paste elevenlabs` or `keys paste gemini`.")
            var, cleared = keys.paste(args.target)
            stored = [var]
            print(f"Saved the {keys.NAMES[var]} key and cleared the clipboard." if cleared else
                  f"Saved the {keys.NAMES[var]} key, but couldn't clear the clipboard: copy something else "
                  "so the key isn't pasted somewhere by accident.")
        elif args.action == "load":
            if not args.target:
                raise UserError("Give the attached keys file: `keys load <file>`.")
            stored = keys.load(Path(args.target))
            if not stored:
                print("No keys found in that file. Check each key is pasted right after its = sign, then attach it again.")
                return 1
            print("Saved: " + ", ".join(keys.NAMES[v] for v in stored) + ".")
        elif args.action == "check":
            stored = list(keys.VARS)
        else:
            f = keys.ensure_file()
            keys.open_in_editor(f)
            print(f"Opened {f}. Paste the keys after the = signs, save, close the editor, then run `keys check`.")
            return 0
        for var in stored:
            if os.environ.get(var, "").strip() and args.action != "check":
                print(f"note: {var} is also set in this computer's environment, and that value is used instead.")
        names = {keys.NAMES[v] for v in stored}
        rows = [r for r in keys.check() if r[0] in names]
        for name, good, msg in rows:
            print(f"{'✓' if good else '✗'} {name}: {msg}")
        if args.action == "check" and os.environ.get("LV_NARRATORS", "").strip():
            from . import voices
            print("Allowed voices: " + ", ".join(voices.LABELS[n] for n in voices.allowed()) + ".")
        return 0 if all(good for _, good, _ in rows) else 1
    if args.cmd == "card":
        from . import contract
        from .util import read_json
        try:
            obj = read_json(args.file)
        except (OSError, ValueError) as e:
            print(f"{args.file}: not readable JSON ({e})")
            return 1
        bad = contract.problems("card", obj)
        if not bad and obj.get("kind") == "review":   # the worker's own path rule, checked now rather than after the turn
            from .worker import _inside
            folder = Path(os.environ.get("LV_SITE_ROOT") or Path.cwd())
            for field in ("video", "captions", "stills"):
                if obj.get(field):
                    try:
                        _inside(folder, obj[field], field)
                    except UserError as e:
                        bad.append(f"{field}: {e} Use the path `render` printed.")
        print("card ok" if not bad else "\n".join(bad))
        return 0 if not bad else 1
    if args.cmd == "pair":
        from . import site
        email = site.pair(name=args.name)
        print(f"This computer is connected to {site.site_url()} for {email}.")
        return 0
    if args.cmd == "worker":
        from . import site
        if args.status:
            import lv
            from . import version
            s = site.status()
            print(f"Connected to {site.site_url()} as {s['user_email']} "
                  f"(this device: {s['device_name']}, slide2video {lv.__version__}).")
            line = version.update_line(site.LATEST)
            if line:
                print(line)
            return 0
        from . import worker
        if args.turn:
            return worker.run_given(args.turn, args.card_out, api_key=args.api_key)
        if args.watch:
            return worker.watch(api_key=args.api_key)
        return worker.run_once(api_key=args.api_key)
    if args.cmd == "open":
        import webbrowser
        webbrowser.open(args.url)
        print(f"Opened {args.url} in the browser.")
        return 0
    if args.cmd == "init":
        from . import project
        p, created = project.init_project(args.path)
        print(f"{'created' if created else 'kept'} {p.home / project.CONFIG}")
        if not created and "lessons_dir" not in project._config(p.home):
            print("note: it has no lessons_dir line; lessons go in lessons/ (add `lessons_dir: lessons` to make it explicit)")
        print(f"lessons: {p.lessons_dir}\nvideos:  {p.results_dir / 'lessons'}\nwork:    {p.work_dir / 'lessons'}")
        return 0
    if args.cmd == "where":
        print(where(args.path))
        return 0
    if args.cmd in ("styles", "style"):
        from . import styles
        # in site mode a turn sees only its own lesson's style (the worker sets LV_SITE_STYLE)
        own = (os.environ.get("LV_SITE_STYLE") or "school") if os.environ.get("LV_SITE_MODE") == "1" else None
        if args.cmd == "style":
            if own is not None and args.id != own:
                raise UserError(f"This lesson's style is {own!r}; in site mode only that style can be looked up.")
            s = styles.get(args.id)
            print(json.dumps({**s.data, "guide": str(s.guide)}, ensure_ascii=False, indent=1))
            return 0
        rows = [s for s in styles.installed().values() if own is None or s.id == own]
        if args.json:
            print(json.dumps([{"id": s.id, "name": s.data["name"], "description": s.data["description"],
                               "origin": s.origin} for s in rows], ensure_ascii=False))
        else:
            for s in rows:
                print(f"{s.id}: {s.data['name']}: {s.data['description']} ({s.origin})")
        return 0
    from . import ingest
    if args.cmd == "asset":
        print(ingest.prepare_asset(args.src, args.dst, args.max))
        return 0
    if args.cmd == "ingest":
        ingest.ingest(args.deck, args.work or ingest.default_work(args.deck))
        return 0
    from . import chapter, config, estimate, status
    if args.cmd == "chapter":
        out, sheets = chapter.extract(args.work.resolve(), args.n)
        print(f"chapter {args.n}: {out}")
        print("pictures: " + (", ".join(str(s) for s in sheets) if sheets else "none on these slides"))
        return 0
    if args.cmd == "estimate":
        if args.chapters:
            chapter.check_plan(args.work.resolve(), args.chapters)
        _plan_clips_ok(args.clips)
        chars = estimate.plan_chars(args.chapters, args.minutes) if args.chapters else estimate.chars_in_scripts(args.work)
        paid = bool(keys.get("ELEVENLABS_API_KEY", required=False))
        if args.json:
            print(json.dumps(estimate.breakdown(chars, args.clips, args.music, paid_voice=paid,
                                              chapters=args.chapters or None, minutes=args.minutes if args.chapters else None)))
        else:
            print(estimate.report(chars, args.clips, args.music, paid_voice=paid))
        return 0
    if args.cmd == "status":
        print(status.report(args.work.resolve()))
        return 0
    if args.cmd == "pronounce":
        from . import pronounce
        print(pronounce.report(args.work.resolve(), args.entry))
        return 0
    from . import clips, music
    if args.cmd == "music":
        print(music.make_bed(args.work.resolve(), args.prompt))
        return 0
    if args.cmd == "clip":
        clips.check_name(args.name)  # a bad name never takes a place
        clips.make_clip(args.image, args.prompt, args.name, args.work.resolve(), args.frac, place=_clip_place())
        return 0
    if args.cmd == "frames":
        print(f"{clips.frames(args.clip, args.dest, args.max)} frames → {args.dest}")
        return 0
    from . import narrate, render
    if args.cmd == "narrate":
        T = narrate.narrate(args.chapter.resolve(), cached_only=args.cached_only, seconds=config.step_seconds())
        print(f"narration {T['duration']:.1f}s, {len(T['scenes'])} scenes")
        for s in T["scenes"]:
            print(f"  {s['id']:<16} start {s['start']:7.2f}  dur {s['dur']:6.2f}")
        return 0
    if args.cmd == "stills":
        print(render.stills(args.chapter.resolve(), args.times))
        return 0
    if args.cmd == "render":
        render.render(args.chapter.resolve(), args.workers, args.fps, args.out.resolve() if args.out else None,
                      seconds=config.step_seconds())
        return 0
    if args.cmd == "_part":
        render.video_pieces(args.chapter, args.folder, args.fps, args.size, args.frames, args.pieces,
                            deadline=args.deadline or None)
        return 0
    raise UserError(f"unknown command {args.cmd}")


def where(path: Path) -> str:
    from . import paths, project
    proj = project.load_project()
    lines = []
    if proj is None:
        lines.append("No project folder registered: everything goes next to the deck, in slide2video/.")
    elif not proj.exists:
        lines.append(f"The registered project folder {proj.home} doesn't exist; run `init --path` again. "
                     "Until then everything goes next to the deck.")
    path = Path(path).resolve()
    if (path / "script.json").exists():
        c = paths.chapter(path)
        if c.project:
            lines.append(f"lesson:  {c.lesson_id}")
        lines += [f"chapter: {c.code}", f"assets:  {c.assets}", f"voice:   {c.voice}", f"build:   {c.build}",
                  f"videos:  {c.out}"]
        return "\n".join(lines)
    if proj is not None and proj.exists and paths._below(path, proj.home) is not None \
            and paths._below(path, proj.lessons_dir.resolve()) in (None, Path(".")):
        lines += [f"project: {proj.home}", f"lessons: {proj.lessons_dir}  (one folder per lesson: <course>/<unit>)",
                  f"videos:  {proj.results_dir / 'lessons'}", f"work:    {proj.work_dir / 'lessons'}",
                  "Run `where` on a lesson folder (lessons/<course>/<unit>) to see where its files go."]
        return "\n".join(lines)
    les = paths.lesson(path)
    if les.project:
        lines += [f"lesson:  {les.lesson_id}", f"text:    {les.code}", f"sources: {les.sources}",
                  f"work:    {les.work}", f"videos:  {les.out}"]
    elif proj is not None and proj.exists:
        lines.append(f"{path} is not inside the project's lessons folder ({proj.lessons_dir}): everything goes next "
                     "to the deck, in slide2video/.")
    return "\n".join(lines)
