"""book_publication.yaml: build every edition (student/teacher, print/screen, data) from one baked book."""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, fields
from pathlib import Path

import yaml

from .bake import write_json
from .compose import compose_blocks
from .config import BookConfig
from .contracts import export_qbank_chapter_scope, export_studio_manifest
from .lesson_blocks import book_to_blocks
from .preflight import check_print_spec

CHOICES = {
    "format": ("docx", "qbank_json", "studio_manifest"),
    "audience": ("student", "teacher"),
    "medium": ("print", "screen"),
    "furigana_mode": ("full", "progressive"),
}


class PublicationError(ValueError):
    """book_publication.yaml cannot be used; the message lists every problem found."""


@dataclass(frozen=True)
class Target:
    name: str
    format: str
    audience: str | None = None
    medium: str | None = None
    show_answers: bool = False
    show_teacher_notes: bool = False
    furigana_mode: str = "full"
    include_explanations: bool = False


# Which options mean something for which format.
_OPTIONS = {
    "docx": {"audience", "medium", "show_answers", "show_teacher_notes", "furigana_mode"},
    "qbank_json": {"include_explanations"},
    "studio_manifest": set(),
}
_BOOLS = {f.name for f in fields(Target) if f.type == "bool"}


@dataclass(frozen=True)
class Publication:
    book_id: str
    edition: str
    title: str
    print_spec: dict | None
    targets: dict[str, Target]


class _Loader(yaml.SafeLoader):
    """Safe YAML that refuses a key given twice: plain YAML silently keeps the last one."""

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key, _ in node.value:
            if str(key.value) in seen:
                raise yaml.constructor.ConstructorError(None, None, f"{key.value!r} is given twice", key.start_mark)
            seen.add(str(key.value))
        return super().construct_mapping(node, deep)


def _read_yaml(path: Path) -> dict:
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise PublicationError(f"cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise PublicationError(f"{path} must be a mapping of settings")
    return data


def _parse_target(name: str, raw, errors: list[str]) -> Target | None:
    at = f"targets.{name}"
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        errors.append(f"{at}: use only letters, digits, _ and - in a target name")  # it becomes a folder name
    if not isinstance(raw, dict) or raw.get("format") not in CHOICES["format"]:
        errors.append(f"{at}.format must be one of {', '.join(CHOICES['format'])}")
        return None
    before, allowed = len(errors), _OPTIONS[raw["format"]]
    errors += [f"{at}.{k} is not a setting of format {raw['format']}" for k in raw if k != "format" and k not in allowed]
    for k in sorted(allowed & raw.keys()):
        if k in _BOOLS and not isinstance(raw[k], bool):
            errors.append(f"{at}.{k} must be true or false")
        elif k in CHOICES and raw[k] not in CHOICES[k]:
            errors.append(f"{at}.{k} must be one of {', '.join(CHOICES[k])}")
    errors += [f"{at}.{k} is required" for k in ("audience", "medium") if k in allowed and k not in raw]
    if raw.get("audience") == "student" and (raw.get("show_answers") or raw.get("show_teacher_notes")):
        errors.append(f"{at}: a student edition cannot show answers or teacher notes")
    return Target(name=name, **raw) if len(errors) == before else None


def load_publication(path: str | Path) -> Publication:
    path = Path(path)
    data = _read_yaml(path)
    known = {"book_id", "edition", "title", "print_spec", "targets"}
    errors = [f"{k} is not a setting of book_publication.yaml" for k in data if k not in known]
    if not re.fullmatch(r"IZUMI_N[345]_B\d{2}", str(data.get("book_id"))):
        errors.append("book_id must look like IZUMI_N5_B01")
    if not isinstance(data.get("edition"), str) or not re.fullmatch(r"\d+\.\d+\.\d+", data["edition"]):
        errors.append('edition must be a quoted "Edition.Revision.Patch", for example "1.0.0"')
    if not isinstance(data.get("title", ""), str):
        errors.append("title must be text")
    raw = data.get("targets")
    if not isinstance(raw, dict) or not raw:
        errors.append("targets must name at least one edition to build")
        raw = {}
    targets = {str(name): _parse_target(str(name), t, errors) for name, t in raw.items()}
    if len({name.casefold() for name in targets}) < len(raw):
        errors.append("targets: two names differ only in case, which is one folder on Windows")
    if not data.get("print_spec") and any(t and t.medium == "print" for t in targets.values()):
        errors.append("print_spec is required when a target has medium: print")
    if errors:
        raise PublicationError("\n".join(errors))
    spec = _read_yaml(path.parent / str(data["print_spec"])) if data.get("print_spec") else None
    return Publication(data["book_id"], data["edition"], data.get("title") or BookConfig().book_title, spec, targets)


def project(book: dict, target: Target) -> dict:
    """The baked book as one audience may see it. Hidden answers are removed from the data, not just not drawn."""
    out = copy.deepcopy(book)
    hidden = {k for k, shown in (("answer", target.show_answers), ("explanation", target.show_teacher_notes)) if not shown}

    def strip(x) -> None:
        if isinstance(x, dict):
            for k in hidden & x.keys():
                del x[k]
            for v in x.values():
                strip(v)
        elif isinstance(x, list):
            for v in x:
                strip(v)

    for lesson in out["lessons"]:
        # Grammar points also have an `explanation`: that one is the lesson itself.
        strip([e.get("items", []) for e in lesson["exercises"]])
        strip(lesson["reading"]["question_items"])
    if target.show_answers:
        strip(out["appendix"]["F"])
    else:
        del out["appendix"]["F"]
    return out


def qbank_questions(lesson: dict, include_explanations: bool) -> dict:
    """Every exercise with all that is needed to answer it, keyed by stable_id.

    An interchange file: no program reads it yet. demix imports multiple-choice tables and writes
    furigana as {base|reading}, so a converter has to come first.
    """
    keep = ["stable_id", "question", "answer", "audio_ref"] + ["explanation"] * include_explanations
    shown = ("stable_id", "prompt", "example", "passage", "table", "illustration", "open_answer")
    reading = lesson["reading"]
    groups = [({k: e[k] for k in shown if k in e}, e.get("items", [])) for e in lesson["exercises"]]
    groups.append(({"stable_id": reading["stable_id"], "passage": {"text_ruby": reading["passage_ruby"]}},
                   reading["question_items"]))
    return {"format": "izumi_question_interchange", "schema_version": lesson["schema_version"],
            "lesson_id": lesson["stable_id"], "booklet_no": lesson["booklet_no"], "lesson_no": lesson["lesson_no"],
            "jlpt_level": lesson["jlpt_level"],
            "groups": [{**g, "questions": [{k: q[k] for k in keep if k in q} for q in items]} for g, items in groups]}


def _docx_path(publication: Publication, target: Target, folder: Path) -> Path:
    return folder / f"{publication.book_id}_{publication.edition}_{target.name}.docx"


def _foreign_files(publication: Publication, target: Target, folder: Path) -> list[str]:
    """Files of a student folder that this build will not replace. Any of them may hold answers."""
    own = {_docx_path(publication, target, folder), folder / "build_warnings.json"}
    return [str(p) for p in sorted(folder.rglob("*")) if p.is_file() and p not in own
            and p.name.lower() not in ("desktop.ini", "thumbs.db", ".ds_store") and not p.name.startswith("~$")]


def publish(book: dict, publication: Publication, out_dir: str | Path, only: list[str] | None = None) -> dict[str, list[Path]]:
    """Build the targets, each in its own folder. A student folder with leftover files stops the build."""
    expected = f"IZUMI_{book['jlpt_level']}_B{book['booklet_no']:02d}"
    if publication.book_id != expected:
        raise PublicationError(f"book_id is {publication.book_id} but the baked book is {expected}")
    if unknown := sorted(set(only or []) - publication.targets.keys()):
        raise PublicationError(f"unknown target: {', '.join(unknown)}")
    targets = [t for name, t in publication.targets.items() if not only or name in only]
    if any(t.medium == "print" for t in targets) and (errors := check_print_spec(publication.print_spec)):
        raise PublicationError("\n".join(errors))
    if left := [x for t in targets if t.audience == "student" for x in _foreign_files(publication, t, Path(out_dir) / t.name)]:
        raise PublicationError("\n".join(["A student folder must hold only the student edition. Nothing was built. Not part of it:", *left,
                                          "Move these files away, or choose another --out-dir."]))
    for t in targets:
        if t.audience == "student":  # it may be a teacher edition of the same name: gone even if the build fails
            _docx_path(publication, t, Path(out_dir) / t.name).unlink(missing_ok=True)
    built = {}
    for t in targets:
        folder = Path(out_dir) / t.name
        if t.format == "docx":
            built[t.name] = [_publish_docx(book, publication, t, folder)]
            continue
        built[t.name] = files = []
        for lesson in book["lessons"]:
            at = folder / lesson["stable_id"]
            if t.format == "studio_manifest":
                files.append(export_studio_manifest(lesson, at / "studio_manifest.json"))
            else:
                files.append(export_qbank_chapter_scope(lesson, at / "qbank_chapter_scope.json"))
                files.append(write_json(qbank_questions(lesson, t.include_explanations), at / "qbank_questions.json"))
    return built


def _publish_docx(book: dict, publication: Publication, target: Target, folder: Path) -> Path:
    learned, so_far = {}, book["kanji"]["prior"]
    for lesson in book["lessons"]:
        learned[lesson["lesson_no"]] = so_far
        so_far += "".join(k["char"] for k in lesson["kanji"])
    return compose_blocks(
        book_to_blocks(project(book, target)),
        _docx_path(publication, target, folder),
        book_title=publication.title,
        learned_kanji=so_far,
        learned_by_lesson=learned,
        fade=target.furigana_mode == "progressive",
        odd_page=target.medium == "print",
        version=publication.edition,
    )
