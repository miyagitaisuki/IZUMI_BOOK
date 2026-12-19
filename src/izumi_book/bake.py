"""Bake pass: validated lesson contracts -> one normalised book with permanent stable IDs.

IDs are issued once and kept in a registry file next to the baked data. An item that carries no
`stable_id` in its source is recognised by its content, never by its position, so inserting,
deleting or reordering items leaves every other ID untouched. IDs of deleted items are retired
and never issued again. When it is unclear whether an item was edited or replaced, the bake stops
and asks instead of guessing: an ID given to the wrong item cannot be taken back.

The registry and the baked files hold book text and answers: keep them with the private book data.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from string import ascii_uppercase

import jsonschema

from .builder import RUBY_RE
from .contracts import validate_lesson_contract

BAKE_FORMAT = "1.0"
REGISTRY_FORMAT = 1
KANJI_TARGET = 640  # whole 21-booklet series (OpenJLPT N5=84, N4=169, N3=387; docs/CURRICULUM_21_BOOKS.md)

# At or above SAME an unlabelled item is the old one with its wording fixed; between the two
# thresholds only the author can tell.
SAME, MAYBE = 0.85, 0.6

_LISTS = (("dialogues", "DLG"), ("vocabulary", "VOC"), ("grammar_points", "GRM"), ("exercises", "EX"),
          ("illustration_cues", "ILL"))
_SINGLES = (("reading", "RDG"), ("writing", "WRT"), ("culture_note", "CUL"))
_KINDS = {"lesson": "LESSON", "kanji": "KNJ", "items": "Q", "question_items": "Q", **dict(_LISTS), **dict(_SINGLES)}


class BakeError(ValueError):
    """The lessons cannot be baked; the message lists every problem found."""


class BakeDoubt(BakeError):
    """Only the author can say whether an item was edited or replaced. Never prompts: scripts get this error."""


@dataclass
class BakeResult:
    book: dict
    registry: dict
    warnings: list[str] = field(default_factory=list)


# --- reading a lesson ---------------------------------------------------------------------------

def base_text(text: str) -> str:
    return RUBY_RE.sub(r"\1", text)


def reading_text(text: str) -> str:
    return RUBY_RE.sub(r"\2", text)


def plain(rich) -> str:
    """Text of a rich_text value (plain string or toned spans)."""
    return rich if isinstance(rich, str) else "".join(span["text"] for span in rich)


def iter_entities(lesson: dict) -> Iterator[tuple[str, dict]]:
    """Every (path, object) of a lesson that can carry a stable_id, the lesson itself included."""
    yield "lesson", lesson
    for name, _ in _LISTS:
        for i, item in enumerate(lesson.get(name, [])):
            yield f"{name}[{i}]", item
            for j, q in enumerate(item.get("items", []) if name == "exercises" else []):
                yield f"{name}[{i}].items[{j}]", q
    for name, _ in _SINGLES:
        if name in lesson:
            yield name, lesson[name]
    for j, q in enumerate(lesson["reading"].get("question_items", [])):
        yield f"reading.question_items[{j}]", q
    for i, item in enumerate(lesson.get("kanji", [])):
        yield f"kanji[{i}]", item


def exercise_labels(lesson: dict) -> list[tuple[int, str, dict]]:
    """(section, letter, exercise) as printed; exercises without a letter get A, B, C... in their section."""
    letters = [*ascii_uppercase, *(a + b for a in ascii_uppercase for b in ascii_uppercase)]
    used = {(e.get("section", 5), e.get("code")) for e in lesson["exercises"]}
    out = []
    for e in lesson["exercises"]:
        s = e.get("section", 5)
        code = e.get("code") or next(x for x in letters if (s, x) not in used)
        used.add((s, code))
        out.append((s, code, e))
    return out


def check_references(lesson: dict) -> list[str]:
    """What JSON Schema cannot see: codes that point at nothing, questions stored twice differently."""
    codes = [c["code"] for c in lesson["illustration_cues"]]
    tracks = {t["track_id"] for t in lesson["audio_manifest"]["tracks"]}
    out = [f"illustration_cues: code {c!r} is used twice" for c in sorted({c for c in codes if codes.count(c) > 1})]
    for i, d in enumerate(lesson["dialogues"]):
        if d["audio_track"] not in tracks:
            out.append(f"dialogues[{i}].audio_track {d['audio_track']!r} is not in audio_manifest")
    for i, e in enumerate(lesson["exercises"]):
        if "illustration" in e and e["illustration"] not in codes:
            out.append(f"exercises[{i}].illustration {e['illustration']!r} is not in illustration_cues")
    for i, b in enumerate(lesson.get("culture_note", {}).get("blocks", [])):
        if b["type"] == "illustration" and b["code"] not in codes:
            out.append(f"culture_note.blocks[{i}].code {b['code']!r} is not in illustration_cues")
    for path, item in iter_entities(lesson):
        if "audio_ref" in item and item["audio_ref"] not in tracks:
            out.append(f"{path}.audio_ref {item['audio_ref']!r} is not in audio_manifest")
    items = lesson["reading"].get("question_items")
    if items is not None and [q["question"] for q in items] != lesson["reading"]["questions"]:
        out.append("reading.question_items and reading.questions are not the same questions in the same order")
    return out


def _identity(kind: str, item: dict) -> tuple[str | None, str]:
    """(key, text). Equal keys mean the same item; texts are compared when no key decides.

    Printed numbers and letters (scene_id, code) are left out: they move when a neighbour is added.
    """
    if kind == "Q":
        return item["question"], item["question"]
    if kind == "VOC":
        return base_text(item["word_ruby"]), f"{item['word_ruby']} {item['meaning']}"
    if kind == "GRM":
        return item["pattern"], f"{item['pattern']} {item['explanation']}"
    if kind == "DLG":
        return None, "\n".join([item["title"], *(line["text_ruby"] for line in item["lines"])])
    if kind == "EX":
        passage = item.get("passage", {}).get("text_ruby", "")
        return item["prompt"], "\n".join([item["prompt"], passage, *(q["question"] for q in item.get("items", []))])
    if kind == "ILL":
        return None, item["description"]
    if kind == "RDG":
        return None, item["passage_ruby"]
    if kind == "WRT":
        return None, item["prompt"]
    return None, "\n".join([item.get("title", ""), *(plain(b["text"]) for b in item["blocks"] if "text" in b)])


def _digest(item: dict) -> str:
    def clean(x):
        if isinstance(x, dict):
            return {k: clean(v) for k, v in x.items() if k != "stable_id"}
        return [clean(v) for v in x] if isinstance(x, list) else x
    return hashlib.sha256(json.dumps(clean(item), ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


# --- ID registry ----------------------------------------------------------------------------------

def new_registry() -> dict:
    return {"registry_format": REGISTRY_FORMAT, "next": {}, "ids": {}}


def load_registry(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    entry = {"status", "kind", "lesson", "scope", "digest", "key", "text"}
    if (not isinstance(data, dict) or data.get("registry_format") != REGISTRY_FORMAT
            or not isinstance(data.get("next"), dict) or not all(isinstance(n, int) for n in data["next"].values())
            or not isinstance(data.get("ids"), dict)
            or not all(isinstance(e, dict) and entry <= set(e) for e in data["ids"].values())):
        raise BakeError(f"{path} is not an ID registry of format {REGISTRY_FORMAT}, or it is damaged: restore a backup")
    return data


@contextmanager
def registry_lock(path: str | Path) -> Iterator[None]:
    """One bake at a time per registry: two at once would issue the same ID twice. Fails at once, never waits."""
    lock = Path(f"{path}.lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
    except FileExistsError:
        raise BakeError(f"{lock} exists: another bake is using this registry. "
                        "If none is running, an earlier one was killed: delete that file and retry") from None
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def write_json(data: dict, path: str | Path) -> Path:
    """Replace the file in one step: a crash must not leave half a registry behind."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f"{out.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)
    return out


class _Issuer:
    def __init__(self, registry: dict, lessons: set[str]):
        self.reg = registry
        self.lessons = lessons  # IDs of the lessons being baked
        self.seen: set[str] = set()
        self.new: list[tuple[str, str]] = []  # (id, where)
        self.warnings: list[str] = []
        self.errors: list[str] = []

    def claim(self, sid: str, kind: str, where: str, char: str | None = None) -> None:
        """An ID written in the source. All of them are claimed before anything is issued."""
        if sid in self.seen:
            self.errors.append(f"{where}: stable_id {sid} is used twice")
        self.seen.add(sid)
        known = self.reg["ids"].get(sid)
        if known and known["status"] == "retired":
            self.errors.append(f"{where}: stable_id {sid} is retired and cannot be used again")
        elif known and known["kind"] != kind:
            self.errors.append(f"{where}: stable_id {sid} already belongs to a {known['kind']} item")
        elif known and known["lesson"] not in self.lessons:
            self.errors.append(f"{where}: stable_id {sid} belongs to {known['lesson']}, which is not in this bake. "
                               "To move an item, bake both lessons together")
        elif known and char and known["key"] != char:
            self.errors.append(f"{where}: stable_id {sid} already belongs to the kanji {known['key']}")
        if m := re.fullmatch(r"(.+?)(\d+)", sid):
            self.reg["next"][m[1]] = max(self.reg["next"].get(m[1], 1), int(m[2]) + 1)

    def _issue(self, prefix: str) -> str:
        n = self.reg["next"].get(prefix, 1)
        while f"{prefix}{n:02d}" in self.reg["ids"] or f"{prefix}{n:02d}" in self.seen:  # counter damaged by a bad merge
            n += 1
        self.reg["next"][prefix] = n + 1
        return f"{prefix}{n:02d}"

    def assign(self, items: list[dict], kind: str, scope: str, lesson: str, where: str) -> None:
        ids = self.reg["ids"]
        ident = [(_digest(it), *_identity(kind, it)) for it in items]
        todo = [i for i, it in enumerate(items) if "stable_id" not in it]
        free = [s for s, e in ids.items()
                if e["status"] == "active" and e["kind"] == kind and e["scope"] == scope and s not in self.seen]

        old = [ids[s] for s in ids if ids[s]["status"] == "active" and ids[s]["kind"] == kind and ids[s]["scope"] == scope]

        def repeated(*groups: list) -> set:
            return {x for group in groups for x, n in Counter(group).items() if n > 1}

        # Items that read the same (only their example, picture or answer differs) cannot be told apart by
        # wording: only an unchanged one is recognised, retire() asks about the others.
        twins = repeated([t for _, _, t in ident], [e["text"] for e in old])
        # "Answer the questions" or "Fill in the particle" used several times identifies nothing.
        shared = {None} | repeated([k for _, k, _ in ident], [e["key"] for e in old])

        def take(i: int, sid: str) -> None:
            items[i]["stable_id"] = sid
            todo.remove(i)
            free.remove(sid)

        def take_most_alike(same_item) -> None:
            pairs = [(_ratio(ident[i][2], ids[s]["text"]), i, s) for i in todo for s in free
                     if not {ident[i][2], ids[s]["text"]} & twins and same_item(i, s)]
            for ratio, i, sid in sorted(pairs, key=lambda p: (-p[0], p[1], p[2])):
                if i in todo and sid in free:
                    if ratio < 1:
                        self.warnings.append(f"{where}[{i}]: wording changed, kept {sid}: "
                                             f"{ids[sid]['text'][:40]!r} -> {ident[i][2][:40]!r}")
                    take(i, sid)

        for i in list(todo):  # unchanged items first
            if sid := next((s for s in free if ids[s]["digest"] == ident[i][0]), None):
                take(i, sid)
        if kind == "EX":  # adding a question changes most of the text of a short exercise: look at its questions first
            take_most_alike(lambda i, s: self._shares_questions(items[i], s))
        take_most_alike(lambda i, s: ident[i][1] == ids[s]["key"] and ident[i][1] not in shared)
        if kind != "VOC":  # two short words look alike without being the same word
            take_most_alike(lambda i, s: _ratio(ident[i][2], ids[s]["text"]) >= SAME)
        for i in list(todo):
            sid = self._issue(f"{scope}_{kind}")
            items[i]["stable_id"] = sid
            self.new.append((sid, f"{where}[{i}]"))
        for it, (digest, key, text) in zip(items, ident):
            self.seen.add(it["stable_id"])
            ids[it["stable_id"]] = {"status": "active", "kind": kind, "lesson": lesson, "scope": scope,
                                    "digest": digest, "key": key, "text": text}

    def _shares_questions(self, exercise: dict, sid: str) -> bool:
        new = {q["question"] for q in exercise.get("items", [])}
        old = {e["text"] for e in self.reg["ids"].values() if e["scope"] == sid and e["status"] == "active"}
        return bool(new & old) and 2 * len(new & old) >= min(len(new), len(old))

    def repeats(self, lesson: dict) -> tuple[str, int, int] | None:
        """(old lesson, items in common, its items): the registered lesson absent from this bake that shares
        most unchanged items with this unregistered one."""
        own = {_digest(item) for path, item in iter_entities(lesson) if path != "lesson"}
        old: dict[str, set[str]] = {}
        for e in self.reg["ids"].values():
            if e["status"] == "active" and e["kind"] != "LESSON":
                old.setdefault(e["lesson"], set()).add(e["digest"])
        if lesson["stable_id"] in old:
            return None
        common = [(len(own & digests), s) for s, digests in old.items() if s not in self.lessons and own & digests]
        return (max(common)[1], max(common)[0], len(old[max(common)[1]])) if common else None

    def retire(self) -> list[str]:
        """Retire what disappeared from the baked lessons; returns the cases only the author can settle."""
        ids = self.reg["ids"]
        gone = [s for s, e in ids.items() if e["status"] == "active" and e["lesson"] in self.lessons and s not in self.seen]
        doubts = []
        for sid, where in self.new:
            new = ids[sid]
            for old in (g for g in gone if ids[g]["kind"] == new["kind"]):
                ratio = _ratio(new["text"], ids[old]["text"])
                if ratio == 1 or (ratio >= MAYBE and ids[old]["scope"] == new["scope"]):
                    doubts.append(f"{where} looks like {old} ({ratio:.0%} alike)")
        for sid in gone:
            ids[sid]["status"] = "retired"
            self.warnings.append(f"{sid}: item removed, ID retired")
        return doubts


# --- bake -----------------------------------------------------------------------------------------

def bake_book(contracts: Iterable[dict], registry: dict | None = None, *, prior_kanji: str = "",
              accept_new_ids: bool = False) -> BakeResult:
    """Bake the lessons of one booklet. Neither the contracts nor the registry passed in are modified.

    `prior_kanji`: characters taught in earlier booklets. `accept_new_ids`: the caller confirms that
    items resembling a vanished one really are different items.
    """
    lessons = copy.deepcopy(list(contracts))
    if not lessons:
        raise BakeError("no lesson to bake")
    errors = []
    for k, c in enumerate(lessons, 1):
        try:
            validate_lesson_contract(c)
        except jsonschema.ValidationError as exc:
            errors.append(f"lesson file {k}: {exc.json_path}: {exc.message[:200]}")
    if errors:
        raise BakeError("\n".join(errors))
    lessons.sort(key=lambda c: c["lesson_no"])
    if len({(c["booklet_no"], c["jlpt_level"]) for c in lessons}) > 1:
        raise BakeError("bake one booklet at a time: booklet_no and jlpt_level must be the same in every lesson")
    if len({c["lesson_no"] for c in lessons}) < len(lessons):
        raise BakeError("the same lesson_no is given twice")

    for c in lessons:
        c.setdefault("stable_id", f"B{c['booklet_no']:02d}_L{c['lesson_no']:02d}")
    issuer = _Issuer(copy.deepcopy(registry) if registry else new_registry(), {c["stable_id"] for c in lessons})
    for c in lessons:
        at = f"lesson {c['lesson_no']}: "
        errors += [at + e for e in check_references(c)]
        c["reading"].setdefault("question_items", [{"question": q} for q in c["reading"]["questions"]])
        for path, item in iter_entities(c):
            kind = _KINDS[re.sub(r"\[\d+\]", "", path).rsplit(".", 1)[-1]]
            if kind == "KNJ":
                item.setdefault("stable_id", f"KANJI_U{ord(item['char']):04X}")
            sid = item.get("stable_id", "")
            if sid.startswith("KANJI_U"):  # one ID per character, the same in every book: nothing to register
                if kind != "KNJ" or sid != f"KANJI_U{ord(item['char']):04X}":
                    errors.append(f"{at}{path}: stable_id {sid} belongs to another kanji")
            elif sid:
                issuer.claim(sid, kind, at + path, item.get("char") if kind == "KNJ" else None)
    errors += issuer.errors
    if errors:
        raise BakeError("\n".join(errors))

    moved = []
    for c in lessons:
        if found := issuer.repeats(c):
            old, n, total = found
            issuer.warnings.append(f"lesson {c['lesson_no']} gets new IDs, but {n} of {total} items of {old} are in it. "
                                   f"A renumbered lesson must carry stable_id {old}")
            if 2 * n >= total:
                moved.append((c, old))
    if moved and not accept_new_ids:
        raise BakeDoubt("\n".join([
            "A lesson seems to have been renumbered. Nothing was saved.",
            *(f"lesson {c['lesson_no']} repeats the content of {old}" for c, old in moved),
            "Same lesson: write that stable_id at the top of the lesson source. Different lesson: bake again with --accept-new-ids."]))

    for c in lessons:
        lid, at = c["stable_id"], f"lesson {c['lesson_no']}: "
        issuer.reg["ids"][lid] = {"status": "active", "kind": "LESSON", "lesson": lid, "scope": "", "digest": "",
                                  "key": None, "text": c["title_jp"]}
        for k in c["kanji"]:
            if not k["stable_id"].startswith("KANJI_U"):
                issuer.reg["ids"][k["stable_id"]] = {"status": "active", "kind": "KNJ", "lesson": lid, "scope": lid,
                                                     "digest": _digest(k), "key": k["char"], "text": k["char"]}
        for name, kind in _LISTS:
            issuer.assign(c[name], kind, lid, lid, at + name)
        for name, kind in _SINGLES:
            issuer.assign([c[name]] if name in c else [], kind, lid, lid, at + name)
        for i, e in enumerate(c["exercises"]):
            issuer.assign(e.get("items", []), "Q", e["stable_id"], lid, f"{at}exercises[{i}].items")
        issuer.assign(c["reading"]["question_items"], "Q", c["reading"]["stable_id"], lid, at + "reading.question_items")
    doubts = issuer.retire()
    if doubts and not accept_new_ids:
        raise BakeDoubt("\n".join([
            "Cannot tell an edited item from a replaced one. Nothing was saved.", *doubts,
            "Same item: write that stable_id into the lesson source. Different item: bake again with --accept-new-ids."]))

    kanji, warnings = _collect_kanji(lessons, prior_kanji)
    book = {
        "bake_format": BAKE_FORMAT,
        "brand": lessons[0]["brand"],
        "booklet_no": lessons[0]["booklet_no"],
        "jlpt_level": lessons[0]["jlpt_level"],
        "lessons": lessons,
        "kanji": kanji,
        "appendix": _appendix(lessons),
    }
    return BakeResult(book, issuer.reg, issuer.warnings + warnings)


def _collect_kanji(lessons: list[dict], prior: str) -> tuple[dict, list[str]]:
    known = list(dict.fromkeys(prior))
    start, taught, warnings = len(known), [], []
    for c in lessons:
        for k in c["kanji"]:
            if k["char"] in known:
                warnings.append(f"lesson {c['lesson_no']}: kanji {k['char']} was already taught")
                continue
            known.append(k["char"])
            taught.append({"no": len(known), "char": k["char"], "stable_id": k["stable_id"],
                           "lesson_no": c["lesson_no"]})
    return {"prior": "".join(known[:start]), "taught": taught, "total": len(known), "series_target": KANJI_TARGET}, warnings


def _appendix(lessons: list[dict]) -> dict:
    """Data of appendices A-F. C lists the verbs only: the contract holds no conjugated forms."""
    out: dict[str, list[dict]] = {k: [] for k in "ABCDEF"}
    for c in lessons:
        n, reading = c["lesson_no"], c["reading"]
        for v in c["vocabulary"]:
            row = {"stable_id": v["stable_id"], "word_ruby": v["word_ruby"], "reading": reading_text(v["word_ruby"]),
                   "meaning": v["meaning"], "lesson_no": n}
            out["A"].append(row)
            if v["group"].strip().lower().startswith("động từ"):
                out["C"].append(dict(row))
        out["B"] += [{"stable_id": g["stable_id"], "pattern": g["pattern"], "explanation": g["explanation"],
                      "lesson_no": n} for g in c["grammar_points"]]
        out["D"] += [{"stable_id": k["stable_id"], "char": k["char"], "meaning": k["meaning"], "on": k["on"],
                      "kun": k["kun"], "words": [w[0] for w in k["compounds"]], "lesson_no": n} for k in c["kanji"]]
        out["E"] += [{"stable_id": d["stable_id"], "audio_track": d["audio_track"], "title": d["title"],
                      "lines": copy.deepcopy(d["lines"]), "lesson_no": n} for d in c["dialogues"]]
        sources = [(f"{s}-{code}", e, e.get("items", [])) for s, code, e in exercise_labels(c)]
        for label, e, items in [*sources, ("Bài đọc", reading, reading["question_items"])]:
            answers = [{"no": i, **{k: q[k] for k in ("stable_id", "answer", "explanation") if k in q}}
                       for i, q in enumerate(items, 1) if "answer" in q]
            if answers or e.get("open_answer"):
                out["F"].append({"stable_id": e["stable_id"], "label": label, "lesson_no": n,
                                 "open_answer": bool(e.get("open_answer")), "items": answers})
    return out
