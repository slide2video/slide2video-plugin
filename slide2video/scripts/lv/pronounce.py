"""The lesson's pronunciation list: a `Pronunciation` section in `plan.md`, one `word → respelling` per line (`->` works
too). The narration stays as written; the voice is sent the text with each listed word (whole word, any case) replaced
by its respelling, and the voice's word timings are put back onto the written words, so captions and `s.cue()` see
only what the script says."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .chapter import sections
from .util import read_text
from .voices import _norm

_TITLE = re.compile(r"^pronunciations?\b", re.I)
_ARROW = re.compile(r"\s*(?:→|->)\s*")
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_EDGES = "`*_\"“”| \t"   # a table row (| word | → say |) reads like a line
_NOTE = re.compile(r"\s*\([^()]*\)\s*$")   # "wack (rhymes with track)": the bracketed note isn't spoken


def entries(plan: str, note: Callable[[str], None] | None = None) -> list[tuple[str, str]]:
    """The (written, spoken) pairs of every Pronunciation section in a plan, in order. Lines without an arrow are
    the teacher's notes and are skipped. A line missing a side, or a second respelling of a word already listed, is
    skipped too (the rest of the list still applies) and told to `note`."""
    out: dict[str, tuple[str, str]] = {}
    for head, _, lines in sections(plan):
        if head is None or not _TITLE.match(head.strip(_EDGES)):
            continue
        for line in lines[1:]:
            if not _ARROW.search(line):
                continue
            left, right = _ARROW.split(_BULLET.sub("", line), maxsplit=1)
            written, spoken = left.strip(_EDGES), _NOTE.sub("", right).strip(_EDGES)
            if not written or not spoken:
                if note:
                    note(f"plan.md's Pronunciation section has a line without a word or its respelling, skipped: "
                         f"`{line.strip()}`. Write it as `word → respelling`.")
                continue
            key = " ".join(written.lower().split())
            if key in out and out[key][1] != spoken:
                if note:
                    note(f'plan.md\'s Pronunciation section gives "{written}" a second respelling, skipped: '
                         f'"{spoken}" (the voice says "{out[key][1]}"). Keep one.')
                continue
            out.setdefault(key, (written, spoken))
    return list(out.values())


def for_lesson(code: Path, note: Callable[[str], None] | None = None) -> list[tuple[str, str]]:
    """The list in the lesson's plan.md (`code` is the lesson's text folder); none when it has no plan.md."""
    f = Path(code) / "plan.md"
    return entries(read_text(f), note) if f.is_file() else []


@dataclass(frozen=True)
class Respelling:
    say: str
    spoken: str
    groups: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...]   # (written words, spoken words), in order

    def written_words(self, words: list[dict]) -> list[dict]:
        """The voice's word timings (for `spoken`) as timings of the written words. Unchanged text: the same list."""
        if not self.groups or not words:
            return words
        spans = _spoken_spans([w for _, sp in self.groups for w in sp], words)
        if spans is None:   # the voice's words don't spell the text sent: spread the written words over the take
            from .voices import estimate_words
            first = words[0]["s"]
            return estimate_words(self.say, words[-1]["e"], lead=first)
        out, k = [], 0
        for written, spoken in self.groups:
            mine = spans[k:k + len(spoken)]
            k += len(spoken)
            s, e = mine[0][0], mine[-1][1]
            weights = [max(1, len(_norm(t))) for t in written]
            t0 = s
            for tok, wt in zip(written, weights):
                span = (e - s) * wt / sum(weights)
                out.append({"w": tok, "s": round(t0, 3), "e": round(t0 + span, 3)})
                t0 += span
        return out


def _spoken_spans(tokens: list[str], words: list[dict]) -> list[tuple[float, float]] | None:
    """(start, end) of each spoken token, from the voice's words: one for one when they match, else letter by letter
    (a voice may split a respelling at its hyphen, or drop a dash); None when the letters differ."""
    if len(tokens) == len(words) and all(_norm(t) == _norm(w["w"]) for t, w in zip(tokens, words)):
        return [(w["s"], w["e"]) for w in words]
    letters: list[tuple[float, float]] = []
    for w in words:
        n = len(_norm(w["w"]))
        for i in range(n):
            letters.append((w["s"] + (w["e"] - w["s"]) * i / n, w["s"] + (w["e"] - w["s"]) * (i + 1) / n))
    if "".join(_norm(t) for t in tokens) != "".join(_norm(w["w"]) for w in words):
        return None
    out, i, last = [], 0, words[0]["s"]
    for t in tokens:
        n = len(_norm(t))
        if n == 0:   # punctuation alone ("—"): no time of its own
            out.append((last, last))
            continue
        out.append((letters[i][0], letters[i + n - 1][1]))
        last = letters[i + n - 1][1]
        i += n
    return out


def _pattern(items: list[tuple[str, str]]) -> re.Pattern:
    """Every listed word or phrase, whole, in any case and spacing; group `e<i>` is the i-th entry, longest first
    (so "levered beta" wins over "levered")."""
    order = sorted(range(len(items)), key=lambda i: len(items[i][0]), reverse=True)
    body = "|".join(rf"(?P<e{i}>" + r"\s+".join(re.escape(p) for p in items[i][0].split()) + ")" for i in order)
    return re.compile(rf"(?<!\w)(?:{body})(?!\w)", re.I)


def respell(say: str, items: list[tuple[str, str]]) -> Respelling:
    """The text to send to the voice for `say`, and which spoken words stand for which written ones."""
    matches = list(_pattern(items).finditer(say)) if items else []
    if not matches:
        return Respelling(say, say, ())

    def swap(a: int, b: int) -> str:
        """say[a:b] with every listed word in it respelled."""
        out, at = "", a
        for m in matches:
            if a <= m.start() and m.end() <= b:
                out += say[at:m.start()] + items[int(m.lastgroup[1:])][1]
                at = m.end()
        return out + say[at:b]

    toks = [(t.start(), t.end()) for t in re.finditer(r"\S+", say)]
    runs: dict[int, int] = {}   # first written word a respelling touches -> its last; runs sharing a word merge
    last = None
    for m in matches:
        lo = next(i for i, (_, b) in enumerate(toks) if b > m.start())
        hi = max(i for i, (a, _) in enumerate(toks) if a < m.end())
        if last is not None and lo <= runs[last]:
            runs[last] = max(runs[last], hi)
        else:
            runs[lo], last = hi, lo
    groups, i = [], 0
    while i < len(toks):
        hi = runs.get(i, i)
        written = tuple(say[a:b] for a, b in toks[i:hi + 1])
        groups.append((written, tuple(swap(toks[i][0], toks[hi][1]).split()) if i in runs else written))
        i = hi + 1
    return Respelling(say, swap(0, len(say)), tuple(groups))


def affected(work: Path, entry: str | None = None) -> list[tuple[str, str, int]]:
    """(chapter, scene, characters spoken) of every scene whose spoken text the list changes: with `entry`
    (`word → respelling`), the scenes that adding or replacing it would record again; without one, every scene the
    lesson's current list respells. Reads only; changes nothing."""
    from . import paths, status
    from .util import UserError, read_json
    now = for_lesson(paths.lesson(work).code)
    new = now
    if entry is not None:
        given = entries("## Pronunciation\n" + entry)
        if len(given) != 1:
            raise UserError(f"`{entry}` isn't an entry: write it as `word → respelling`.")
        word = " ".join(given[0][0].lower().split())
        new = [e for e in now if " ".join(e[0].lower().split()) != word] + given
    out = []
    for ch in status.chapters(work):
        for sc in read_json(ch / "script.json").get("scenes", []):
            say = sc.get("say", "").strip()
            if not say:
                continue
            after = respell(say, new).spoken
            if after != (respell(say, now).spoken if entry is not None else say):
                out.append((ch.name, sc["id"], len(after)))
    return out


def report(work: Path, entry: str | None = None) -> str:
    """`LV pronounce`'s answer: per chapter, the scenes recorded again and their characters."""
    found = affected(work, entry)
    if not found:
        return "No scene changes: nothing would be recorded again."
    lines, by = [], {}
    for ch, sid, n in found:
        by.setdefault(ch, []).append((sid, n))
    for ch, scenes in by.items():
        lines.append(f"{ch}: {len(scenes)} scene{'s' if len(scenes) != 1 else ''} ({', '.join(s for s, _ in scenes)}), "
                     f"{sum(n for _, n in scenes):,} characters")
    lines.append(f"total: {len(found)} scene{'s' if len(found) != 1 else ''}, {sum(n for *_, n in found):,} characters"
                 " (finished chapters keep their old takes until narrated again)")
    return "\n".join(lines)
