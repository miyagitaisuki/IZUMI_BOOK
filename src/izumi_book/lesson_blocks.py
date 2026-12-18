"""Baked book -> block list for `compose`. Content in, blocks out: every visual decision stays in compose."""
from __future__ import annotations

from .bake import exercise_labels, plain
from .design import BLUE, BLUE_LIGHT, GREY, PLACEHOLDER_FILL, RED

SECTIONS = {
    1: "かいわ　Hội thoại", 2: "ことば　Từ vựng", 3: "ぶんぽう　Ngữ pháp", 4: "ひょうげんノート　Ghi chú cách nói",
    5: "れんしゅう　Luyện tập", 6: "よみかき　Đọc – Viết", 7: "まとめのれんしゅう　Luyện tập tổng hợp",
    8: "ぶんか　Văn hóa", 9: "じこひょうか　Tự đánh giá",
}
APPENDIX = {
    "A": "ことばリスト　Danh sách từ vựng", "B": "ぶんぽうリスト　Danh sách ngữ pháp", "C": "どうしのかつよう　Động từ",
    "D": "漢字{かんじ}リスト　Danh sách chữ Hán", "E": "スクリプト　Kịch bản audio", "F": "こたえ　Đáp án",
}
LEVELS = {1: "① Cơ bản", 2: "② Vận dụng", 3: "③ Giao tiếp"}
LEVEL_NOTE = "Mỗi bài tập có nhãn bậc: ① Cơ bản → ② Vận dụng → ③ Giao tiếp."
ROMAN = "ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ"
ANSWER_LINE = "\t→ " + "＿" * 16
WRITE_LINE = "＿" * 34
WRITE_BOXES = 6
WORD_HEADER = ["Từ", "Cách đọc", "Nghĩa"]

# Semantic tone -> run format (docs/STYLE_GUIDE.md).
TONES = {None: {}, "alert": {"b": True, "color": RED}, "muted": {"color": GREY}}


def _roman(n: int) -> str:
    return ROMAN[n - 1] if n <= len(ROMAN) else str(n)


def _p(style: str, text) -> dict:
    out = {"type": "p", "style": style, "text": plain(text)}
    if not isinstance(text, str):
        out["runs"] = [[s["text"], TONES[s.get("tone")]] for s in text]
    return out


def _toned(style: str, text: str, tone: str) -> dict:
    return _p(style, [{"text": text, "tone": tone}])


def _cell(*paras: dict, fill: str | None = None) -> dict:
    return {"fill": fill, "span": 1, "paras": list(paras)}


def _row(*cells: dict) -> dict:
    return {"type": "table", "rows": [list(cells)]}


def _table(header: list[str] | None, rows: list[list[str]]) -> dict:
    n = max(len(r) for r in [*([header] if header else []), *rows])
    body = [[_cell(_p("GT_TableText", x)) for x in [*r, *[""] * (n - len(r))]] for r in rows]
    if header:
        body.insert(0, [_cell(_p("GT_TableHead", x), fill=BLUE_LIGHT) for x in [*header, *[""] * (n - len(header))]])
    return {"type": "table", "rows": body}


def _picture_cell(cue: dict) -> dict:
    return _cell(_p("GT_Placeholder", f"[HÌNH {cue['code']}]  {cue['description']}"), fill=PLACEHOLDER_FILL)


def _lines(style: str, text: str) -> list[dict]:
    return [_p(style, t) for t in text.split("\n") if t.strip()]


def _passage(title: str | None, text: str) -> dict:
    return _row(_cell(*([_p("GT_SubHead", title)] if title else []), *_lines("GT_Reading", text)))


def _dialogue(lines: list[dict]) -> list[dict]:
    return [_p("GT_Dialogue", f"{j}\t{ln['speaker']}：\t{ln['text_ruby']}") for j, ln in enumerate(lines, 1)]


def _questions(items: list[dict]) -> list[dict]:
    """Each question with its answer when the data holds one, otherwise with the blank lines to write on."""
    out = []
    for i, q in enumerate(items, 1):
        followed = "answer" in q or q.get("answer_lines", 0) > 0  # never at the top of the next page, alone
        track = f"  ♪ {q['audio_ref']}" if "audio_ref" in q else ""
        out.append({**_p("GT_Exercise", f"({i})\t{q['question']}{track}"), "keep": followed})
        if "answer" in q:
            out.append(_toned("GT_Exercise", f"\t→ {q['answer']}", "alert"))
        else:
            out += [_p("GT_Exercise", ANSWER_LINE)] * q.get("answer_lines", 0)
        if "explanation" in q:
            out.append(_toned("GT_Note", f"Giải thích: {q['explanation']}", "muted"))
    return out


def _exercises(lesson: dict, section: int, cues: dict[str, dict]) -> list[dict]:
    out, groups = [], []
    for s, code, e in exercise_labels(lesson):
        if s != section:
            continue
        if e.get("group") and e["group"] not in groups[-1:]:
            groups.append(e["group"])
            out.append(_p("GT_SubHead", f"{_roman(len(groups))}　{e['group']}"))
        out.append(_p("GT_Instruction", f"{code}.　{e['prompt']}  {LEVELS[e['level']]}"))
        if "passage" in e:
            out.append(_passage(e["passage"].get("title"), e["passage"]["text_ruby"]))
        if e.get("example"):
            out.append(_p("GT_Example", "例{れい}）" + e["example"]))
        if "illustration" in e:
            out.append(_row(_picture_cell(cues[e["illustration"]])))
        table = [_table(e["table"].get("header"), e["table"]["rows"])] if "table" in e else []
        after = e.get("table_position") == "after_items"
        out += [*([] if after else table), *_questions(e.get("items", [])), *(table if after else [])]
    return out


def _culture(note: dict, cues: dict[str, dict]) -> list[dict]:
    blocks = note["blocks"]
    paras = [b["text"] for b in blocks if b["type"] == "paragraph"]
    out = [_p("GT_SubHead", note["title"])] if note.get("title") else []
    if paras and len(blocks) == len(paras) + 1 and blocks[-1]["type"] == "illustration":  # text beside its picture
        return [_row(_cell(*out, *(_p("GT_Note", t) for t in paras)), _picture_cell(cues[blocks[-1]["code"]]))]
    for b in blocks:
        if b["type"] == "paragraph":
            out.append(_p("GT_Body", b["text"]))
        elif b["type"] == "table":
            out.append(_table(b["table"].get("header"), b["table"]["rows"]))
        else:
            out.append(_row(_picture_cell(cues[b["code"]])))
    return out


def _read_and_write(lesson: dict) -> list[dict]:
    out, reading = [], lesson["reading"]
    if lesson["kanji"] or lesson.get("kanji_words"):
        out += [_p("GT_SubHead", "Ⅰ　漢字{かんじ}　Chữ Hán"), *_lines("GT_Body", lesson.get("kanji_intro", ""))]
    for k in lesson["kanji"]:
        info = [_p("GT_TableText", f"{label}: {k[f]}") for label, f in (("Âm On", "on"), ("Âm Kun", "kun")) if k[f]]
        out.append(_row(_cell(_p("GT_TableText", k["char"]), fill=BLUE_LIGHT),
                        _cell(_p("GT_TableHead", k["meaning"]), *info), *[_cell()] * WRITE_BOXES))
        if k["compounds"]:
            out.append(_table(WORD_HEADER, k["compounds"]))
    if lesson.get("kanji_words"):
        out += [_p("GT_SubHead", "Từ vựng của bài"), _table(WORD_HEADER, lesson["kanji_words"])]
    out += [_p("GT_SubHead", "Ⅱ　読{よ}みもの　Bài đọc"), _passage(reading.get("title"), reading["passage_ruby"]),
            _p("GT_Instruction", "しつもん　Trả lời câu hỏi."), *_questions(reading["question_items"])]
    if "writing" in lesson:
        out += [_p("GT_SubHead", "Ⅲ　書{か}くれんしゅう　Luyện viết"), _p("GT_Instruction", lesson["writing"]["prompt"]),
                *[_p("GT_Exercise", WRITE_LINE)] * lesson["writing"].get("lines", 0)]
    return out


def lesson_to_blocks(lesson: dict) -> list[dict]:
    n = lesson["lesson_no"]
    cues = {c["code"]: c for c in lesson["illustration_cues"]}
    tracks = [t["track_id"] for t in lesson["audio_manifest"]["tracks"]]
    # Pictures that nothing refers to open the lesson: no picture may silently disappear from the book.
    used = {e.get("illustration") for e in lesson["exercises"]}
    used |= {b.get("code") for b in lesson.get("culture_note", {}).get("blocks", [])}
    out = [
        _row(_cell(_p("GT_Body", f"第{n}課"), fill=RED), _cell(_p("GT_Body", f"B À I   {n}"), fill=BLUE)),
        _p("GT_LessonTitle", f"{lesson['title_jp']}　{lesson['title_vn']}"),
        _p("GT_SubHead", "Mục tiêu bài học"),
        *(_p("GT_LessonGoal", "◆ " + g) for g in lesson["can_do_goals"]),
        _row(_cell(_p("GT_Note", f"♪ Audio Bài {n}: quét mã QR để mở thư mục nghe (♪{tracks[0]} – ♪{tracks[-1]})."),
                   _p("GT_Note", "Giọng mỗi nhân vật cố định cho cả bộ sách (xem trang Nhân vật).")),
             _cell(_p("GT_Placeholder", f"[QR {n}]"), fill=PLACEHOLDER_FILL)),
        *(_row(_picture_cell(c)) for code, c in cues.items() if code not in used),
    ]

    body: dict[int, list[dict]] = {k: [] for k in SECTIONS}
    for i, d in enumerate(lesson["dialogues"], 1):
        body[1] += [_p("GT_SubHead", f"{_roman(i)}　{d['title']}  ♪ {d['audio_track']}"), *_dialogue(d["lines"])]
    rows, last = [], None
    for v in lesson["vocabulary"]:
        rows.append(["" if v["group"] == last else v["group"], v["word_ruby"], v["meaning"], v["note"]])
        last = v["group"]
    body[2].append(_table(["Nhóm", "ことば", "Nghĩa", "＊"], rows))
    for g in lesson["grammar_points"]:
        body[3] += [_p("GT_SubHead", g["title"]), _row(_cell(_p("GT_Pattern", g["pattern"]), fill=BLUE_LIGHT)),
                    *_lines("GT_Body", g["explanation"]), *(_p("GT_Example", "・" + x) for x in g["examples"]),
                    *(_p("GT_Note", x) for x in g.get("notes", []))]
    if lesson.get("expression_notes"):
        body[4].append(_row(_cell(*(_p("GT_Note", x) for x in lesson["expression_notes"]))))
    body[6] += _read_and_write(lesson)
    if "culture_note" in lesson:
        body[8] += _culture(lesson["culture_note"], cues)
    body[9].append(_table(["Tôi có thể…", "◎ Tốt", "○ Được", "△ Chưa"], [[g, "", "", ""] for g in lesson["can_do_goals"]]))
    for k, blocks in body.items():
        practice = _exercises(lesson, k, cues)
        if practice and k == 5:
            blocks.append(_toned("GT_Note", LEVEL_NOTE, "muted"))
        blocks += practice
        if blocks:
            out += [_p("GT_Section", f"{k}　{SECTIONS[k]}"), *blocks]
    return out


def _front_matter(book: dict) -> list[dict]:
    cast = {c["id"]: c for lesson in book["lessons"] for c in lesson["characters"]}
    toc = [[f"第{{だい}}{c['lesson_no']}課{{か}}", c["title_jp"], c["title_vn"]] for c in book["lessons"]]
    return [_p("GT_LessonTitle", "目次{もくじ}　Mục lục"), _table(None, [*toc, ["付録{ふろく}", "ふろく", "Phụ lục cuối sách"]]),
            _p("GT_LessonTitle", "とうじょうじんぶつ　Nhân vật"),
            _table(["Nhân vật", "Giọng audio"], [[c["name"], c["voice_profile"]] for c in cast.values()])]


def _answer_key(rows: list[dict]) -> list[dict]:
    out, last = [], None
    for r in rows:
        if r["lesson_no"] != last:
            last = r["lesson_no"]
            out.append(_p("GT_SubHead", f"Bài {last}"))
        answers = "　".join(f"({a['no']}) {a['answer']}" for a in r["items"]) or "Đáp án mở"
        out.append(_p("GT_Exercise", f"{r['label']}\t{answers}"))
    return out


def _appendix(data: dict) -> list[dict]:
    def table(header: list[str], rows: list[dict], cells) -> list[dict]:
        return [_table([*header, "Bài"], [[*cells(r), str(r["lesson_no"])] for r in rows])] if rows else []

    body = {
        "A": table(["ことば", "Nghĩa"], data["A"], lambda r: [r["word_ruby"], r["meaning"]]),
        "B": table(["Mẫu", "Nghĩa / chức năng"], data["B"], lambda r: [r["pattern"], r["explanation"]]),
        "C": table(["Động từ", "Cách đọc", "Nghĩa"], data["C"], lambda r: [r["word_ruby"], r["reading"], r["meaning"]]),
        "D": table(["Chữ", "Hán Việt", "Âm On", "Âm Kun", "Từ ví dụ"], data["D"],
                   lambda r: [r["char"], r["meaning"], r["on"], r["kun"], "・".join(r["words"])]),
        "E": [b for d in data["E"] for b in
              (_p("GT_SubHead", f"♪ {d['audio_track']}　{d['title']}"), *_dialogue(d["lines"]))],
    }
    if "F" in data:  # absent from the student edition
        body["F"] = _answer_key(data["F"])
    out = [_p("GT_LessonTitle", "付録{ふろく}　Phụ lục cuối sách")]
    for key, blocks in body.items():
        out += [_p("GT_Section", f"{key}　{APPENDIX[key]}"), *(blocks or [_p("GT_Body", "Cuốn này không có mục nào.")])]
    return out


def book_to_blocks(book: dict) -> list[dict]:
    """The whole booklet: contents, characters, lessons, appendices."""
    lessons = [b for lesson in book["lessons"] for b in lesson_to_blocks(lesson)]
    return [*_front_matter(book), *lessons, *_appendix(book["appendix"])]
