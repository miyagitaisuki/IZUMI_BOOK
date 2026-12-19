import copy
import dataclasses
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import docx
import pytest
import yaml

from izumi_book.bake import BakeDoubt, BakeError, bake_book, exercise_labels, iter_entities, registry_lock
from izumi_book.builder import RUBY_RE
from izumi_book.cli import main
from izumi_book.contracts import export_studio_manifest, validate_lesson_contract
from izumi_book.lesson_blocks import book_to_blocks
from izumi_book.postprocess import save_docx
from izumi_book.preflight import check_print_spec, run_preflight
from izumi_book.publication import PublicationError, load_publication, project, publish, qbank_questions
from izumi_book.qc import audit_docx, find_raw_ruby

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "sample_publication"
with zipfile.ZipFile(Path(docx.__file__).parent / "templates" / "default.docx") as _zf:
    TEMPLATE_THUMBNAIL = _zf.read("docProps/thumbnail.jpeg")
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def lessons():
    return [json.loads((SAMPLE / f"lesson_{n}.json").read_text(encoding="utf-8")) for n in ("01", "02")]


def ids(book):
    return [item["stable_id"] for c in book["lessons"] for _, item in iter_entities(c)]


def vocab_ids(result, lesson=0):
    return {v["word_ruby"]: v["stable_id"] for v in result.book["lessons"][lesson]["vocabulary"]}


def all_parts(path):
    """Every text part of a DOCX, joined per part so that runs cannot hide a string."""
    with zipfile.ZipFile(path) as zf:
        return {n: "".join(t.text or "" for t in ET.fromstring(zf.read(n)).iter(f"{W}t")) if n.startswith("word/")
                else zf.read(n).decode("utf-8") for n in zf.namelist() if n.endswith(".xml")}


# --- stable IDs -------------------------------------------------------------------------------------

def test_bake_labels_every_entity_once_and_is_repeatable():
    source = lessons()
    before = copy.deepcopy(source)
    first = bake_book(source)
    assert source == before
    assert len(ids(first.book)) == len(set(ids(first.book)))
    assert {"B01_L01", "B01_L01_VOC05", "B01_L01_EX01_Q02", "B01_L01_RDG01_Q01", "KANJI_U65E5"} <= set(ids(first.book))
    for c in first.book["lessons"]:
        validate_lesson_contract(c)  # a baked lesson is still a v1 contract
    registry = copy.deepcopy(first.registry)
    again = bake_book(source, first.registry)
    assert (again.book, again.registry, again.warnings) == (first.book, registry, [])
    assert first.registry == registry


def test_inserting_deleting_and_reordering_keeps_old_ids():
    first = bake_book(lessons())
    old = vocab_ids(first)
    changed = lessons()
    vocab = changed[0]["vocabulary"]
    new = {"group": "Danh từ", "word_ruby": "駅{えき}", "meaning": "nhà ga", "note": ""}
    removed = vocab.pop(1)
    changed[0]["vocabulary"] = [new, *reversed(vocab)]
    items = changed[0]["exercises"][0]["items"]
    items.insert(0, {"question": "ジョン ／ 会社員{かいしゃいん}", "answer": "ジョンさんは会社員{かいしゃいん}です。"})

    second = bake_book(changed, first.registry)
    now = vocab_ids(second)
    assert all(now[w] == old[w] for w in now if w != new["word_ruby"])
    assert now[new["word_ruby"]] == "B01_L01_VOC06"
    assert [q["stable_id"] for q in second.book["lessons"][0]["exercises"][0]["items"]] == [
        "B01_L01_EX01_Q03", "B01_L01_EX01_Q01", "B01_L01_EX01_Q02"]
    retired = old[removed["word_ruby"]]
    assert second.registry["ids"][retired]["status"] == "retired"
    assert any(retired in w for w in second.warnings)

    # Put the word back: the retired ID is not issued again.
    third = bake_book(lessons(), second.registry, accept_new_ids=True)
    assert vocab_ids(third)[removed["word_ruby"]] == "B01_L01_VOC07"


def test_an_exercise_is_recognised_by_its_questions_or_a_unique_prompt():
    c = lessons()
    drill = c[0]["exercises"][0]
    twin = {**copy.deepcopy(drill), "items": [{"question": "きょうは月曜日{げつようび}ですか。"}, {"question": "あしたは？"}]}
    c[0]["exercises"].append(twin)  # same prompt as the first one
    first = bake_book(c)
    changed = copy.deepcopy(c)
    one, two, three = changed[0]["exercises"]
    one["items"].append({"question": "ジョン ／ 会社員{かいしゃいん}"})
    two["items"] = [{"question": "お名前{なまえ}は？"}]
    three["items"].append({"question": "あさっては？"})
    changed[0]["exercises"] = [three, two, one]
    second = bake_book(changed, first.registry)
    assert [e["stable_id"][-4:] for e in second.book["lessons"][0]["exercises"]] == ["EX03", "EX02", "EX01"]


def test_fixing_answer_reading_or_a_typo_keeps_the_id():
    first = bake_book(lessons())
    fixed = lessons()
    fixed[0]["exercises"][0]["items"][0]["answer"] = "はい、ゆいさんは学生{がくせい}です。"
    fixed[0]["vocabulary"][0]["word_ruby"] = "日本語{ニホンゴ}"
    fixed[0]["reading"]["passage_ruby"] = fixed[0]["reading"]["passage_ruby"].replace("毎日", "まいにち毎日")
    second = bake_book(fixed, first.registry)
    assert ids(second.book) == ids(first.book)
    assert second.book["lessons"][0]["exercises"][0]["items"][0]["answer"].startswith("はい")
    assert [w.split(":")[0] for w in second.warnings] == ["lesson 1"] * 2  # the word and the passage, not the answer
    assert all("wording changed" in w for w in second.warnings)


def test_bake_asks_when_an_item_may_be_edited_or_replaced():
    first = bake_book(lessons())
    changed = lessons()
    changed[1]["writing"]["prompt"] = "Viết lịch cuối tuần của gia đình bạn."
    with pytest.raises(BakeError, match="B01_L02_WRT01"):
        bake_book(changed, first.registry)
    assert first.registry["ids"]["B01_L02_WRT01"]["status"] == "active"
    other = bake_book(changed, first.registry, accept_new_ids=True)
    assert other.book["lessons"][1]["writing"]["stable_id"] == "B01_L02_WRT02"
    changed[1]["writing"]["stable_id"] = "B01_L02_WRT01"
    same = bake_book(changed, first.registry)
    assert same.book["lessons"][1]["writing"]["stable_id"] == "B01_L02_WRT01"
    with pytest.raises(BakeError, match="retired"):
        bake_book(changed, other.registry)


def test_source_ids_win_and_duplicates_or_foreign_kinds_are_refused():
    c = lessons()
    c[0]["vocabulary"][2]["stable_id"] = "B01_L01_VOC09"
    result = bake_book(c)
    assert list(vocab_ids(result).values()) == ["B01_L01_VOC10", "B01_L01_VOC11", "B01_L01_VOC09", "B01_L01_VOC12", "B01_L01_VOC13"]
    c[1]["vocabulary"][0]["stable_id"] = "B01_L01_VOC09"
    with pytest.raises(BakeError, match="used twice"):
        bake_book(c)
    c = lessons()
    c[0]["grammar_points"][0]["stable_id"] = "B01_L01_VOC09"
    with pytest.raises(BakeError, match="VOC"):
        bake_book(c, result.registry)


def test_baking_one_lesson_does_not_retire_the_others():
    first = bake_book(lessons())
    second = bake_book(lessons()[:1], first.registry)
    assert all(e["status"] == "active" for e in second.registry["ids"].values())


@pytest.mark.parametrize(("change", "message"), [
    (lambda c: c["exercises"][0].update(illustration="9-99"), "illustration"),
    (lambda c: c["exercises"][0]["items"][0].update(audio_ref="9-99"), "audio_ref"),
    (lambda c: c["reading"]["questions"].reverse(), "question_items"),
    (lambda c: c.pop("title_jp"), "title_jp"),
    (lambda c: c.update(booklet_no=2), "one booklet"),
])
def test_bake_refuses_broken_lessons(change, message):
    c = lessons()
    change(c[0])
    with pytest.raises(BakeError, match=message):
        bake_book(c)


def test_kanji_accumulate_over_lessons_and_books():
    book = bake_book(lessons(), prior_kanji="山川").book
    assert (book["kanji"]["total"], book["kanji"]["series_target"]) == (12, 640)
    assert "".join(k["char"] for k in book["kanji"]["taught"]) == "日本人学生月火水木金"
    assert book["kanji"]["taught"][0]["no"] == 3
    repeated = bake_book(lessons(), prior_kanji="月")
    assert repeated.book["kanji"]["total"] == 10
    assert any("月" in w for w in repeated.warnings)


def test_lesson_count_issues_treats_kanji_as_ceiling():
    from izumi_book.qc import lesson_count_issues

    c = lessons()[0]
    c["kanji"] = c["kanji"][:3]  # under the <= 5 ceiling
    assert lesson_count_issues(c) == []
    c["kanji"] = c["kanji"] + c["kanji"][:3]  # 6 kanji exceeds ceiling
    assert any("6 kanji" in msg and "ceiling is 5" in msg for msg in lesson_count_issues(c))
    c["kanji"] = c["kanji"][:5]
    c["can_do_goals"] = c["can_do_goals"][:3]  # can-do remains exact == 4
    assert any("3 can-do goals" in msg and "standard is 4" in msg for msg in lesson_count_issues(c))


def test_appendix_is_collected_from_the_lessons():
    data = bake_book(lessons()).book["appendix"]
    assert {k: len(v) for k, v in data.items()} == {"A": 10, "B": 3, "C": 2, "D": 10, "E": 2, "F": 5}
    assert data["A"][5]["reading"] == "げつようび"
    assert [(r["label"], r["open_answer"]) for r in data["F"][:3]] == [("5-A", False), ("7-A", True), ("Bài đọc", False)]


def drill(*answers):
    c = lessons()
    c[0]["exercises"][0]["items"] = [{"question": "（　）に何{なに}を入れますか。", "answer": a} for a in answers]
    return c


def test_repeated_questions_are_never_matched_by_guess():
    first = bake_book(drill("は", "を", "に"))
    with pytest.raises(BakeDoubt, match=r"EX01_Q0"):
        bake_book(drill("が", "に"), first.registry)
    same = bake_book(drill("に", "は", "を"), first.registry)  # unchanged items are still recognised
    assert [q["stable_id"][-3:] for q in same.book["lessons"][0]["exercises"][0]["items"]] == ["Q03", "Q01", "Q02"]


def test_exercises_that_differ_only_in_example_are_never_matched_by_guess():
    def two(a, b):
        c = lessons()
        c[0]["exercises"] = [{"section": 5, "level": 1, "prompt": "Nói theo mẫu.", "example": x} for x in (a, b) if x]
        return c

    first = bake_book(two("AAAA", "BBBB"))
    swapped = bake_book(two("BBBB", "AAAA"), first.registry).book["lessons"][0]["exercises"]
    assert [e["stable_id"][-4:] for e in swapped] == ["EX02", "EX01"]
    for changed in (two("BBBB!", "AAAA!"), two(None, "BBBB!")):
        with pytest.raises(BakeDoubt, match="B01_L01_EX01"):
            bake_book(changed, first.registry)


def test_a_prompt_used_twice_does_not_identify_an_exercise():
    def two(*questions):
        c = lessons()
        c[0]["exercises"] = [{"section": 5, "level": 1, "prompt": "Nói theo mẫu.", "items": [{"question": q}]} for q in questions]
        return c

    first = bake_book(two("学校{がっこう}はどこですか。", "いま何時{なんじ}ですか。"))
    with pytest.raises(BakeDoubt, match="EX0"):
        bake_book(two("これはだれの本{ほん}ですか。", "きのう雨{あめ}でしたか。"), first.registry)


def test_an_id_cannot_be_taken_from_a_lesson_outside_this_bake():
    first = bake_book(lessons())
    c = lessons()[0]
    c["vocabulary"][0]["stable_id"] = "B01_L02_VOC01"
    with pytest.raises(BakeError, match="not in this bake"):
        bake_book([c], first.registry)


def test_renumbering_a_lesson_is_noticed_and_can_keep_the_ids():
    first = bake_book(lessons())
    c = lessons()
    c[1]["lesson_no"] = 3
    with pytest.raises(BakeDoubt, match="B01_L02"):
        bake_book(c, first.registry)
    with pytest.raises(BakeDoubt, match="B01_L02"):
        bake_book(c[1:], first.registry)
    assert any("B01_L02" in w for w in bake_book(c, first.registry, accept_new_ids=True).warnings)
    c[1]["stable_id"] = "B01_L02"
    assert ids(bake_book(c, first.registry).book) == ids(first.book)


def test_a_renumbered_and_rewritten_lesson_still_leaves_a_warning():
    first = bake_book(lessons())
    c = lessons()
    c[1]["lesson_no"] = 3
    for item in [*c[1]["vocabulary"][1:], *c[1]["grammar_points"], *c[1]["dialogues"], *c[1]["illustration_cues"]]:
        item.update({k: v + " (bản mới)" for k, v in item.items() if k in ("meaning", "explanation", "title", "description")})
    c[1]["writing"]["prompt"] += " (bản mới)"
    c[1]["culture_note"]["title"] += " (bản mới)"
    result = bake_book(c, first.registry)
    assert any("must carry stable_id B01_L02" in w for w in result.warnings)
    new = bake_book(lessons()[1:], bake_book(lessons()[:1]).registry)
    assert new.warnings == []  # a really new lesson is nothing to warn about


def test_half_of_the_items_is_enough_to_ask_about_renumbering():
    first = bake_book(lessons())
    total = sum(e["lesson"] == "B01_L02" and e["kind"] != "LESSON" for e in first.registry["ids"].values())
    c = lessons()
    c[1]["lesson_no"] = 3
    edited = [*c[1]["vocabulary"], *c[1]["grammar_points"], *c[1]["illustration_cues"]]
    for item in edited:
        item.update({k: v + " (bản mới)" for k, v in item.items() if k in ("meaning", "explanation", "description")})
    assert 0.5 <= (total - len(edited)) / total < 0.6
    with pytest.raises(BakeDoubt, match="renumbered"):
        bake_book(c, first.registry)


def test_the_same_lesson_twice_is_refused():
    c = lessons()
    c[1]["lesson_no"] = 1
    with pytest.raises(BakeError, match="given twice"):
        bake_book(c)


def test_moving_an_item_to_another_lesson_is_questioned():
    first = bake_book(lessons())
    c = lessons()
    c[1]["vocabulary"].append(c[0]["vocabulary"].pop())
    with pytest.raises(BakeDoubt, match="B01_L01_VOC05"):
        bake_book(c, first.registry)


def test_short_words_that_look_alike_are_not_the_same_word():
    first = bake_book(lessons())
    c = lessons()
    c[1]["vocabulary"][1].update(word_ruby="土曜日{どようび}")  # over 85% alike
    with pytest.raises(BakeDoubt, match="B01_L02_VOC02"):
        bake_book(c, first.registry)


def test_damaged_counter_never_issues_an_id_in_use():
    first = bake_book(lessons())
    first.registry["next"]["B01_L01_VOC"] = 1
    c = lessons()
    c[0]["vocabulary"].append({"group": "Danh từ", "word_ruby": "駅{えき}", "meaning": "nhà ga", "note": ""})
    assert list(vocab_ids(bake_book(c, first.registry)).values())[-1] == "B01_L01_VOC06"
    c[0]["vocabulary"][0]["stable_id"] = "B01_L01_VOC02"  # a source ID below the counter does not pull it back
    used = list(vocab_ids(bake_book(c)).values())
    assert len(used) == len(set(used))


def test_kanji_ids():
    c = lessons()
    c[0]["kanji"][0]["stable_id"] = "B01_L01_KNJ01"
    first = bake_book(c)
    c[0]["kanji"][0]["stable_id"], c[0]["kanji"][1]["stable_id"] = "KANJI_U65E5", "B01_L01_KNJ01"
    with pytest.raises(BakeError, match="日"):
        bake_book(c, first.registry)
    c = lessons()
    c[0]["vocabulary"][0]["stable_id"] = "KANJI_U65E5"
    with pytest.raises(BakeError, match="another kanji"):
        bake_book(c)


def test_exercise_letters_do_not_collide():
    made = [{"code": "B"}, {}, {}, *[{}] * 25]
    letters = [x for _, x, _ in exercise_labels({"exercises": made})]
    assert letters[:3] == ["B", "A", "C"]
    assert letters[-2:] == ["AA", "AB"]
    assert len(letters) == len(set(letters))


# --- editions -----------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """Every edition of the sample, with each answer and explanation replaced by a traceable marker."""
    source, n = lessons(), 0
    for c in source:
        for q in [q for e in c["exercises"] for q in e.get("items", [])] + c["reading"]["question_items"]:
            n += 1
            q.update(answer=f"ANSWER{n:02d}", explanation=f"WHY{n:02d}")
    out = tmp_path_factory.mktemp("published")
    files = publish(bake_book(source).book, load_publication(SAMPLE / "book_publication.yaml"), out)
    return n, out, files


def test_student_edition_never_contains_an_answer(built):
    _, out, files = built
    (path,) = files["docx_student"]
    assert path.name == "IZUMI_N5_B01_1.0.0_docx_student.docx"
    with zipfile.ZipFile(path) as zf:  # raw bytes: comments, properties and hidden text included
        blob = b"".join(zf.read(x) for x in zf.namelist())
    blob += b"".join(p.read_bytes() for p in (out / "docx_student").iterdir() if p != path)
    assert b"ANSWER" not in blob
    assert b"WHY" not in blob
    text = all_parts(path)["word/document.xml"]
    assert "Đáp án" not in text
    assert "→ ＿＿＿" in text


def leaks(folder, answers):
    """Answers found anywhere in a folder: every part of every DOCX, runs joined, without and with furigana."""
    found = set()
    for path in (p for p in folder.rglob("*") if p.is_file()):
        texts = []
        if path.suffix == ".docx":
            with zipfile.ZipFile(path) as zf:
                for name in zf.namelist():
                    if name == "docProps/thumbnail.jpeg":  # comes with python-docx, shows its empty template
                        assert zf.read(name) == TEMPLATE_THUMBNAIL
                        continue
                    if name.startswith("word/media/") and name.endswith(".png"):
                        from izumi_book.builder import allowed_decorative_pngs

                        assert zf.read(name) in allowed_decorative_pngs(), f"unexpected media image: {name}"
                        continue
                    assert name.endswith((".xml", ".rels")), f"part not scanned: {name}"
                    root = ET.fromstring(zf.read(name))
                    texts += [v for e in root.iter() for v in e.attrib.values()] + ["".join(root.itertext())]
                    for ruby in root.iter(f"{W}ruby"):
                        ruby.remove(ruby.find(f"{W}rt"))
                    texts.append("".join(root.itertext()))
        else:
            texts.append(path.read_text(encoding="utf-8"))
        blob = "".join("\n".join(texts).split(" "))
        found |= {a for a in answers if {a, RUBY_RE.sub(r"\1", a)} & {x for x in (a, RUBY_RE.sub(r"\1", a)) if x in blob}}
    return found


def test_answers_with_furigana_do_not_leak_into_any_part(tmp_path):
    source, answers = lessons(), []
    for c in source:
        for q in [q for e in c["exercises"] for q in e.get("items", [])] + c["reading"]["question_items"]:
            n = len(answers)
            q.update(answer=f"秘密{{ひみつ}}の答{{こた}}え{n}番{{ばん}}", explanation=f"理由{{りゆう}}は{n}番{{ばん}}")
            answers += [q["answer"], q["explanation"]]
    publish(bake_book(source).book, load_publication(SAMPLE / "book_publication.yaml"), tmp_path)
    assert leaks(tmp_path / "docx_teacher", answers) == set(answers)  # the scan does find them
    student = tmp_path / "docx_student"
    assert leaks(student, [*answers, "秘密", "ひみつ", "理由", "りゆう"]) == set()
    assert sorted(p.name for p in student.iterdir()) == ["IZUMI_N5_B01_1.0.0_docx_student.docx", "build_warnings.json"]
    assert json.loads((student / "build_warnings.json").read_text(encoding="utf-8")) == []


def test_student_pages_do_not_depend_on_the_answers():
    without = lessons()
    for c in without:
        for q in [q for e in c["exercises"] for q in e.get("items", [])] + c["reading"]["question_items"]:
            q.pop("answer", None)
            q.pop("explanation", None)
    target = load_publication(SAMPLE / "book_publication.yaml").targets["docx_student"]
    assert (book_to_blocks(project(bake_book(lessons()).book, target))
            == book_to_blocks(project(bake_book(without).book, target)))


def test_notes_and_answers_are_separate_switches():
    target = load_publication(SAMPLE / "book_publication.yaml").targets["docx_teacher"]
    shown = json.dumps(project(bake_book(lessons()).book, dataclasses.replace(target, show_teacher_notes=False))["lessons"],
                       ensure_ascii=False)
    assert "ゆいさんは学生{がくせい}です。" in shown
    assert "Xem câu cuối của bài đọc." not in shown


@pytest.mark.parametrize("leftover", ["IZUMI_N5_B01_0.9.0_docx_student.docx", "B01_L01/qbank_questions.json"])
def test_student_folder_with_files_of_another_build_is_refused(tmp_path, leftover):
    old = tmp_path / "docx_student" / leftover
    old.parent.mkdir(parents=True)
    old.write_text("answers", encoding="utf-8")
    publication = load_publication(SAMPLE / "book_publication.yaml")
    with pytest.raises(PublicationError, match=old.name):
        publish(bake_book(lessons()).book, publication, tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == ["docx_student"]  # nothing built, nothing deleted
    assert old.exists()
    old.unlink()
    for _ in range(2):  # building the same edition again is fine
        publish(bake_book(lessons()).book, publication, tmp_path, ["docx_student"])


def test_office_lock_files_do_not_stop_a_build(tmp_path):
    (tmp_path / "docx_student").mkdir()
    for name in ("~$UMI.docx", "desktop.ini"):
        (tmp_path / "docx_student" / name).write_bytes(b"x")
    publish(bake_book(lessons()).book, load_publication(SAMPLE / "book_publication.yaml"), tmp_path, ["docx_student"])


def test_a_failed_build_does_not_leave_the_teacher_edition_in_a_student_folder(tmp_path, monkeypatch):
    publication = load_publication(SAMPLE / "book_publication.yaml")
    old = tmp_path / "docx_student" / "IZUMI_N5_B01_1.0.0_docx_student.docx"
    old.parent.mkdir()
    old.write_text("answers", encoding="utf-8")
    monkeypatch.setattr("izumi_book.publication.compose_blocks", lambda *a, **k: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        publish(bake_book(lessons()).book, publication, tmp_path, ["docx_teacher", "docx_student"])
    assert not old.exists()


def test_unknown_target_is_refused(tmp_path):
    with pytest.raises(PublicationError, match="unknown target: docx_studnet"):
        publish(bake_book(lessons()).book, load_publication(SAMPLE / "book_publication.yaml"), tmp_path, ["docx_studnet"])


def test_track_of_a_question_and_many_dialogues_are_printed():
    c = lessons()
    c[0]["dialogues"] = [{**c[0]["dialogues"][0], "scene_id": f"1-{i:02d}", "title": f"Cảnh {i}"} for i in range(1, 13)]
    texts = [b.get("text", "") for b in book_to_blocks(bake_book(c).book)]
    assert "(1)\t金曜日{きんようび}にどこへ行{い}きますか。  ♪ 2-02" in texts
    assert any(t.startswith("12　Cảnh 12") for t in texts)


def test_kanji_keep_their_furigana_in_the_lesson_that_teaches_them(tmp_path):
    publication = load_publication(SAMPLE / "book_publication.yaml")
    student = publication.targets["docx_student"]
    publication = dataclasses.replace(publication, targets={m: dataclasses.replace(student, name=m, furigana_mode=m)
                                                            for m in ("full", "progressive")})
    count = {}
    for name, (path,) in publish(bake_book(lessons()[:1]).book, publication, tmp_path).items():
        with zipfile.ZipFile(path) as zf:
            count[name] = zf.read("word/document.xml").decode("utf-8").count("がくせい")
    assert count["full"] == count["progressive"] > 0


def test_question_file_holds_what_is_needed_to_answer():
    book = bake_book(lessons()).book
    data = qbank_questions(book["lessons"][1], include_explanations=False)
    drill, reading = data["groups"]
    assert drill["table"]["rows"][0] == ["金曜日{きんようび}", "としょかん"]
    assert drill["questions"] == [{"stable_id": "B01_L02_EX01_Q01", "question": "金曜日{きんようび}にどこへ行{い}きますか。",
                                   "answer": "図書館{としょかん}へ行{い}きます。", "audio_ref": "2-02"}]
    assert "水曜日" in reading["passage"]["text_ruby"]
    first = qbank_questions(book["lessons"][0], include_explanations=False)
    assert [(g.get("open_answer", False), len(g["questions"])) for g in first["groups"]] == [(False, 2), (True, 0), (False, 2)]
    assert "explanation" not in json.dumps(first)
    assert first["groups"][0]["example"].startswith("ミン")
    c = lessons()
    c[0]["exercises"][0].update(passage={"text_ruby": "おしらせ"}, illustration="1-01")
    group = qbank_questions(bake_book(c).book["lessons"][0], include_explanations=False)["groups"][0]
    assert (group["passage"], group["illustration"]) == ({"text_ruby": "おしらせ"}, "1-01")


def test_kanji_of_earlier_books_lose_their_furigana_too(tmp_path):
    publication = load_publication(SAMPLE / "book_publication.yaml")
    count = []
    for prior in ("", "図書館"):
        (path,) = publish(bake_book(lessons(), prior_kanji=prior).book, publication, tmp_path, ["docx_student"])["docx_student"]
        with zipfile.ZipFile(path) as zf:
            count.append(zf.read("word/document.xml").decode("utf-8").count("としょかん"))
    assert count[1] < count[0]


def test_print_target_needs_a_valid_print_spec(tmp_path):
    publication = load_publication(SAMPLE / "book_publication.yaml")
    broken = dataclasses.replace(publication, print_spec={**publication.print_spec, "bleed_mm": -1})
    with pytest.raises(PublicationError, match="bleed_mm"):
        publish(bake_book(lessons()).book, broken, tmp_path)


def test_teacher_edition_has_every_answer_twice_and_every_explanation(built):
    n, _, files = built
    text = all_parts(files["docx_teacher"][0])["word/document.xml"]
    for i in range(1, n + 1):
        assert text.count(f"ANSWER{i:02d}") == 2  # under the question and in appendix F
        assert f"WHY{i:02d}" in text


def test_furigana_mode_and_medium(built):
    files = built[2]
    ruby = {}
    for name in ("docx_student", "docx_teacher"):
        with zipfile.ZipFile(files[name][0]) as zf:
            root = ET.fromstring(zf.read("word/document.xml"))
        ruby[name] = ["".join(t.text for t in r.find(f"{W}rubyBase").iter(f"{W}t")) for r in root.iter(f"{W}ruby")]
        odd = [s.get(f"{W}val") == "oddPage" for s in root.iter(f"{W}type")]
        assert any(odd) == (name == "docx_student")
    # 学生 is taught in lesson 1: lesson 2 of the progressive edition prints it bare, lesson 1 does not.
    assert 0 < ruby["docx_student"].count("学生") < ruby["docx_teacher"].count("学生")
    assert "月曜日" in ruby["docx_student"]


def test_data_targets(built):
    n, _, files = built
    qbank = [json.loads(f.read_text(encoding="utf-8")) for f in files["qbank"] if f.name == "qbank_questions.json"]
    questions = [q for d in qbank for g in d["groups"] for q in g["questions"]]
    assert len({q["stable_id"] for q in questions}) == n
    assert all({"answer", "explanation"} <= set(q) for q in questions)
    assert [f.name for f in files["audio"]] == ["studio_manifest.json"] * 2


def test_published_docx_pass_qc_and_lose_no_text(tmp_path):
    book = bake_book(lessons()).book
    publication = load_publication(SAMPLE / "book_publication.yaml")
    files = publish(book, publication, tmp_path)
    for name in ("docx_student", "docx_teacher"):
        path = files[name][0]
        report = audit_docx(path, builder_warnings=json.loads((path.parent / "build_warnings.json").read_text("utf-8")))
        assert (report.errors, report.warnings) == ([], [])

    def squeeze(s):
        return "".join(RUBY_RE.sub(r"\1", s).split())

    printed = squeeze("".join(
        t.text or "" for t in _body_text(files["docx_teacher"][0])))
    shown = project(book, publication.targets["docx_teacher"])
    for c in shown["lessons"]:
        for s in _prose(c):
            assert squeeze(s) in printed, s


def _body_text(path):
    """Body text without the furigana."""
    with zipfile.ZipFile(path) as zf:
        root = ET.fromstring(zf.read("word/document.xml"))
    for ruby in list(root.iter(f"{W}ruby")):
        ruby.remove(ruby.find(f"{W}rt"))
    return root.iter(f"{W}t")


def _prose(x, key=""):
    internal = {"schema_version", "brand", "jlpt_level", "id", "studio_host_bridge", "stable_id", "ratio", "alt_text", "language",
                "engine", "placement", "type", "tone", "illustration", "table_position", "qbank_scope", "audio_manifest"}
    if key in internal:
        return
    if isinstance(x, str):
        yield from x.split("\n")
    else:
        for k, v in x.items() if isinstance(x, dict) else [(key, v) for v in x] if isinstance(x, list) else []:
            yield from _prose(v, k)


def test_old_v1_contract_can_be_published():
    from test_contracts import LESSON_CONTRACT
    blocks = book_to_blocks(bake_book([LESSON_CONTRACT]).book)
    text = "\n".join(b.get("text", "") for b in blocks)
    assert LESSON_CONTRACT["exercises"][1]["prompt"] in text


@pytest.mark.parametrize(("change", "message"), [
    (lambda d: d["targets"]["docx_student"].update(show_answers=True), "student edition"),
    (lambda d: d["targets"]["docx_student"].update(show_teacher_notes=True), "student edition"),
    (lambda d: d["targets"]["docx_student"].pop("audience"), "audience is required"),
    (lambda d: d["targets"]["docx_student"].update(show_answer=False), "show_answer is not"),
    (lambda d: d["targets"]["docx_teacher"].update(show_answers="no"), "true or false"),
    (lambda d: d["targets"]["qbank"].update(format="h5p_json"), "format must be"),
    (lambda d: d["targets"].update({"../x": {"format": "studio_manifest"}}), "target name"),
    (lambda d: d["targets"].update(DOCX_student=d["targets"]["docx_teacher"]), "differ only in case"),
    (lambda d: d.update(edition=1.0), "edition"),
    (lambda d: d.update(page_size="A4"), "page_size"),
    (lambda d: d.pop("print_spec"), "print_spec is required"),
    (lambda d: d.update(print_spec="missing.yaml"), "cannot read"),
])
def test_publication_file_is_checked(tmp_path, change, message):
    data = yaml.safe_load((SAMPLE / "book_publication.yaml").read_text(encoding="utf-8"))
    change(data)
    shutil.copy(SAMPLE / "print_spec.yaml", tmp_path)
    (tmp_path / "p.yaml").write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    with pytest.raises(PublicationError, match=message):
        load_publication(tmp_path / "p.yaml")


def test_a_yaml_key_given_twice_is_refused(tmp_path):
    text = (SAMPLE / "book_publication.yaml").read_text(encoding="utf-8")
    shutil.copy(SAMPLE / "print_spec.yaml", tmp_path)
    (tmp_path / "p.yaml").write_text(text.replace("docx_teacher:", "docx_student:"), encoding="utf-8")
    with pytest.raises(PublicationError, match="given twice"):
        load_publication(tmp_path / "p.yaml")


def test_publish_refuses_another_book(tmp_path):
    book = bake_book([{**c, "booklet_no": 2} for c in lessons()]).book
    with pytest.raises(PublicationError, match="IZUMI_N5_B02"):
        publish(book, load_publication(SAMPLE / "book_publication.yaml"), tmp_path)


def test_studio_manifest_keeps_old_nested_keys(tmp_path):
    c = lessons()[1]
    assert "ratio" not in c["illustration_cues"][0]
    assert "title" not in c["audio_manifest"]["tracks"][1]
    before = copy.deepcopy(c)
    out = json.loads(export_studio_manifest(c, tmp_path / "s.json").read_text(encoding="utf-8"))
    assert [t["title"] for t in out["tracks"]] == ["Hội thoại: Hẹn nhau học nhóm", ""]
    assert [i["ratio"] for i in out["illustration_cues"]] == [""]
    assert c == before


# --- preflight ------------------------------------------------------------------------------------------

def baked():
    return bake_book(lessons()).book["lessons"]


def test_preflight_passes_the_sample():
    spec = load_publication(SAMPLE / "book_publication.yaml").print_spec
    report = run_preflight(baked(), print_spec=spec, strict=True)
    assert (report.passed, report.errors, report.warnings) == (True, [], [])


def test_goal_and_kanji_counts_warn_by_default_and_fail_when_strict():
    c = baked()
    c[0]["can_do_goals"].pop()
    extra = {**c[1]["kanji"][0], "stable_id": "KANJI_U5C71", "char": "山"}
    c[1]["kanji"].append(extra)  # 6 kanji exceeds the <= 5 ceiling
    relaxed, strict = run_preflight(c), run_preflight(c, strict=True)
    assert (relaxed.passed, relaxed.errors, len(relaxed.warnings)) == (True, [], 2)
    assert (strict.passed, strict.errors, strict.warnings) == (False, relaxed.warnings, [])


def test_preflight_finds_missing_alt_text_and_id_problems():
    c = baked()
    del c[0]["illustration_cues"][0]["alt_text"]
    c[0]["illustration_cues"][1]["alt_text"] = " "
    c[1]["vocabulary"][0]["stable_id"] = c[0]["vocabulary"][0]["stable_id"]  # across lessons
    c[1]["exercises"][0]["items"][0]["stable_id"] = c[1]["reading"]["question_items"][0]["stable_id"]  # within one
    del c[1]["dialogues"][0]["stable_id"]
    errors = run_preflight(c).errors
    assert sum("alt_text" in e for e in errors) == 2
    assert sum("already used" in e for e in errors) == 2
    assert sum("has no stable_id" in e for e in errors) == 1


@pytest.mark.parametrize("change", [
    {"bleed_mm": "3"}, {"bleed_mm": True}, {"bleed_mm": -1}, {"crop_marks": "yes"}, {"binding": "glue"}, {"binding": ["perfect"]},
    {"color_mode": "rgb"}, {"page_count_multiple": 0}, {"page_count_multiple": 2.5}, {"page_size": "A4"},
    {"binding": "saddle_stitch", "page_count_multiple": 2},
])
def test_print_spec_errors(change):
    good = yaml.safe_load((SAMPLE / "print_spec.yaml").read_text(encoding="utf-8"))
    assert check_print_spec(good) == []
    assert len(check_print_spec({**good, **change})) == 1
    for key in good:
        assert check_print_spec({k: v for k, v in good.items() if k != key}) == [f"print_spec.{key} is required"]


def test_raw_ruby_is_found_in_body_and_footer(tmp_path):
    from izumi_book import builder as gb
    assert find_raw_ruby("漢字{かんじ} きのう{昨日} 昨日{} 本{ほん") == ["漢字{かんじ}", "きのう{昨日}", "昨日{}", "本{ほん"]
    for text in ("set {a, b}", "chọn {は・が・を}", "chọn {の}", "({は・が})"):
        assert find_raw_ruby(text) == []
    for text in ("漢字｛かんじ｝", "漢字 {かんじ}", "10{じゅう}", "CD{シーディー}", "𠮟{しか}", "50％{パーセント}", "CD{シー・ディー}", "30℃{ど}",
                 "10 {じゅう}", "「月」{げつ}", "〜{から}", "CD {シー・ディー}", "50％ {パーセント}", "A {えい}"):
        assert find_raw_ruby(text), text
    gb.reset_state()
    doc = gb.setup_document()
    gb.start_section(doc, "駅", first=True)
    doc.add_paragraph("これは漢").add_run("字{かんじ}です")  # split over two runs
    doc.sections[0].footer.add_paragraph("駅{えき}")
    path = save_docx(doc, tmp_path / "x.docx")
    (error,) = run_preflight(baked(), docx_paths=[path]).errors
    assert "漢字{かんじ}" in error
    assert "駅{えき}" in error
    assert "cannot be read" in run_preflight(baked(), docx_paths=[tmp_path / "none.docx"]).errors[0]


def test_preflight_does_not_pass_what_it_could_not_check(tmp_path):
    assert not run_preflight([]).passed
    c = baked()
    c[0]["illustration_cues"][0]["alt_text"] = None
    assert not run_preflight(c).passed
    (tmp_path / "a.docx").write_bytes(b"")
    with zipfile.ZipFile(tmp_path / "b.docx", "w") as zf:
        zf.writestr("x.txt", "x")
    report = run_preflight(baked(), docx_paths=[tmp_path / "a.docx", tmp_path / "b.docx"])
    assert len(report.errors) == 2


@pytest.mark.parametrize("part", ["header1", "footnotes", "endnotes"])
def test_raw_ruby_is_found_in_every_text_part(tmp_path, part):
    text = f'<w:x xmlns:w="{W[1:-1]}"><w:t>駅{{えき}}</w:t></w:x>'
    with zipfile.ZipFile(tmp_path / "x.docx", "w") as zf:
        zf.writestr("word/document.xml", text.replace("駅{えき}", ""))
        zf.writestr(f"word/{part}.xml", text)
    assert len(run_preflight(baked(), docx_paths=[tmp_path / "x.docx"]).errors) == 1


# --- command line ------------------------------------------------------------------------------------------

def test_cli_bake_publish_preflight(tmp_path, capsys):
    src = [str(SAMPLE / "lesson_01.json"), str(SAMPLE / "lesson_02.json")]
    registry, out = tmp_path / "ids.json", tmp_path / "baked"
    bake = ["bake", *src, "--registry", str(registry), "--out-dir", str(out)]
    assert main(bake) == 1  # a missing registry is not created silently
    assert not registry.exists()
    assert main(["bake", src[0], "--registry", str(tmp_path / "typo" / "ids.json"), "--out-dir", str(out)]) == 1
    assert not (tmp_path / "typo").exists()
    assert main([*bake, "--new-registry"]) == 0
    saved = registry.read_bytes()
    assert main(bake) == 0
    assert registry.read_bytes() == saved
    assert (out / "B01_L02" / "baked_lesson.json").exists()

    book, publication = str(out / "baked_book.json"), str(SAMPLE / "book_publication.yaml")
    assert main(["publish", publication, "--baked-book", book, "--out-dir", str(tmp_path / "pub"), "--target", "docx_student"]) == 0
    assert [p.name for p in (tmp_path / "pub").iterdir()] == ["docx_student"]
    docx = next((tmp_path / "pub" / "docx_student").glob("*.docx"))
    assert main(["preflight", book, "--publication", publication, "--docx", str(docx), "--strict"]) == 0

    data = json.loads(Path(book).read_text(encoding="utf-8"))
    extra = {**data["lessons"][0]["kanji"][0], "stable_id": "KANJI_U5C71", "char": "山"}
    data["lessons"][0]["kanji"].append(extra)  # 6 kanji exceeds the <= 5 ceiling
    Path(book).write_text(json.dumps(data), encoding="utf-8")
    capsys.readouterr()
    assert main(["preflight", book]) == 0
    assert "WARN" in capsys.readouterr().out
    assert main(["preflight", book, "--strict"]) == 1
    assert "ERROR" in capsys.readouterr().out


def cli(*args, **env):
    """The real command, without console or stdin and with a code page that cannot print Japanese."""
    return subprocess.run([sys.executable, "-m", "izumi_book", *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True,
                          env={**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252", **env}, timeout=60, check=False)


def test_cli_in_a_script_never_waits_and_saves_nothing_when_in_doubt(tmp_path):
    registry, out = tmp_path / "ids.json", tmp_path / "baked"
    source = lessons()
    files = [tmp_path / "1.json", tmp_path / "2.json"]

    def bake(*options):
        for f, c in zip(files, source):
            f.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        return cli("bake", *files, "--registry", registry, "--out-dir", out, *options)

    assert bake("--new-registry").returncode == 0
    before = {p: p.read_bytes() for p in [registry, *out.rglob("*.json")]}
    source[1]["writing"]["prompt"] = "Viết lịch cuối tuần của gia đình bạn."
    doubt = bake()
    assert doubt.returncode == 3
    assert "B01_L02_WRT01" in doubt.stderr.decode("utf-8")
    assert "--accept-new-ids" in doubt.stderr.decode("utf-8")
    assert {p: p.read_bytes() for p in [registry, *out.rglob("*.json")]} == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["1.json", "2.json", "baked", "ids.json"]  # no lock, no .tmp
    accepted = bake("--accept-new-ids")
    assert accepted.returncode == 0, accepted.stderr
    assert "cuối tuần" not in accepted.stderr.decode("utf-8")

    published = cli("publish", SAMPLE / "book_publication.yaml", "--baked-book", out / "baked_book.json", "--out-dir", tmp_path / "p")
    assert published.returncode == 0, published.stderr
    assert len(list((tmp_path / "p").iterdir())) == 4


def test_cli_one_bake_at_a_time(tmp_path, capsys):
    registry = tmp_path / "ids.json"
    bake = ["bake", str(SAMPLE / "lesson_01.json"), "--registry", str(registry), "--out-dir", str(tmp_path / "o"), "--new-registry"]
    with registry_lock(registry):
        assert main(bake) == 1
        assert "another bake" in capsys.readouterr().err
        assert not registry.exists()
    assert main(bake) == 0


@pytest.mark.parametrize("content", ["", "[]", "{}", '{"registry_format": 1, "next": {}, "ids": {"x": {}}}', "\ufeff{"])
def test_cli_damaged_registry_is_an_error_and_is_left_alone(tmp_path, capsys, content):
    registry = tmp_path / "ids.json"
    registry.write_text(content, encoding="utf-8")
    assert main(["bake", str(SAMPLE / "lesson_01.json"), "--registry", str(registry), "--out-dir", str(tmp_path / "o"),
                 "--new-registry"]) == 1
    assert capsys.readouterr().err.startswith("ERROR")
    assert registry.read_text(encoding="utf-8") == content
    assert not (tmp_path / "o").exists()


def test_cli_prior_books_and_print_spec(tmp_path, capsys):
    def bake(name, *options):
        assert main(["bake", str(SAMPLE / f"lesson_0{name}.json"), "--registry", str(tmp_path / f"{name}.ids"), "--new-registry",
                     "--out-dir", str(tmp_path / name), *options]) == 0
        return tmp_path / name / "baked_book.json"

    book = bake("2", "--prior", str(bake("1")))
    assert json.loads(book.read_text(encoding="utf-8"))["kanji"]["total"] == 10
    for f in ("book_publication.yaml", "print_spec.yaml"):
        shutil.copy(SAMPLE / f, tmp_path)
    (tmp_path / "print_spec.yaml").write_text("bleed_mm: 3\n", encoding="utf-8")
    assert main(["preflight", str(book)]) == 0
    assert "no DOCX was scanned" in capsys.readouterr().out
    assert main(["preflight", str(book), "--publication", str(tmp_path / "book_publication.yaml")]) == 1

    data = json.loads(book.read_text(encoding="utf-8"))
    for broken in ({**data, "bake_format": "9.9"}, {**data, "lessons": [{"lesson_no": 1}]}, [], {**data, "lessons": []}, {**data, "lessons": None},
                   {**data, "kanji": {}}, {**data, "appendix": {}}, {k: v for k, v in data.items() if k != "booklet_no"}):
        book.write_text(json.dumps(broken), encoding="utf-8")
        for command in (["preflight", str(book)],
                        ["publish", str(SAMPLE / "book_publication.yaml"), "--baked-book", str(book), "--out-dir", str(tmp_path / "p")]):
            assert main(command) == 1
    assert not (tmp_path / "p").exists()

    (tmp_path / "x.py").write_text("A = 1", encoding="utf-8")
    (tmp_path / "x.json").write_text("{}", encoding="utf-8")
    (tmp_path / "x.docx").write_bytes(b"x")
    (tmp_path / "bad.py").write_text("A = (", encoding="utf-8")
    with zipfile.ZipFile(tmp_path / "y.docx", "w") as zf:
        zf.writestr("x.txt", "x")
    assert main(["qc", str(tmp_path / "y.docx")]) == 1
    capsys.readouterr()
    for command in (["export-contract", str(tmp_path / "bad.py"), "--out-dir", str(tmp_path / "e")],
                    ["export-contract", str(tmp_path / "x.py"), "--out-dir", str(tmp_path / "e")],
                    ["export-contract", str(tmp_path / "x.json"), "--out-dir", str(tmp_path / "e")], ["qc", str(tmp_path / "x.docx")]):
        assert main(command) == 1
        assert capsys.readouterr().err.startswith("ERROR")


def test_cli_status_uses_curriculum_ranges(tmp_path, capsys):
    for n in (6, 7, 12, 13, 21):
        (tmp_path / "booklets" / f"b{n:02d}").mkdir(parents=True)
    assert main(["status", "--root", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "B06 (N5)" in out and "B07 (N4)" in out and "B12 (N4)" in out and "B13 (N3)" in out and "B21 (N3)" in out
