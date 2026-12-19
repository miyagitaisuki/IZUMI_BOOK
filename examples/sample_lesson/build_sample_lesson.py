"""Build Public Demo Lesson DOCX and export Canonical Lesson Contracts."""
from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from sample_lesson_data import LESSON_CONTRACT, SAMPLE_SYLLABUS

from izumi_book import builder as gb
from izumi_book import kanji as gk
from izumi_book.config import MAIN_CHARACTERS, SUPPORTING_CHARACTER_POLICY
from izumi_book.contracts import (
    export_lesson_contract,
    export_qbank_chapter_scope,
    export_studio_manifest,
)
from izumi_book.postprocess import save_docx


def build_sample(out_docx: Path, contracts_dir: Path | None = None) -> tuple[Path, list[str]]:
    gb.reset_state()
    gb.set_book_title("IZUMI BOOK · Giáo trình Tiếng Nhật Hiện đại")
    doc = gb.setup_document()

    # Front matter: Mục lục + Nhân vật (4 nhân vật chính Đại học IMEJI)
    gb.start_section(doc, "Mục lục · Nhân vật", first=True)
    gb.set_lesson(1, SAMPLE_SYLLABUS, fade=False)
    p_toc = gb.para(doc, "GT_LessonTitle", "目次{もくじ}")
    gb.add_text(p_toc, "　Mục lục", size=16, bold=False, color=gb.BLUE, check=False)
    gb.grid_table(
        doc,
        None,
        [
            ["第{だい}1課{か}", LESSON_CONTRACT["title_jp"], LESSON_CONTRACT["title_vn"]],
            ["付録{ふろく}", "ふろく", "Phụ lục cuối sách"],
        ],
        [2.2, 6.5, 8.0],
    )

    p_cast = gb.para(doc, "GT_SubHead", "登場人物{とうじょうじんぶつ}　Nhân vật chính — Đại học IMEJI")
    _ = p_cast
    cast_rows = [
        [
            f"[Chân dung người thật · {c.id}]",
            f"{c.display_name_vn} ({c.speaker_jp})",
            f"{c.role_vn} · {c.specialty_vn}",
            c.personality_vn,
        ]
        for c in MAIN_CHARACTERS
    ]
    gb.grid_table(
        doc,
        ["Chân dung", "Nhân vật", "Vai trò · Chuyên môn", "Tính cách"],
        cast_rows,
        [3.1, 3.0, 5.8, 4.8],
    )
    c_style = gb.box(doc, "note")
    gb.para(
        c_style,
        "GT_Note",
        "Phong cách vẽ chung: Toàn bộ tranh minh họa nhân vật dùng phiên bản người thật (realistic, không dùng chibi); "
        f"bong bóng thoại 100% tiếng Nhật có furigana. {SUPPORTING_CHARACTER_POLICY}",
        check=False,
    )
    gb.page_break(doc)

    # Lesson 1 (all 9 sections)
    gb.start_section(doc, f"第1課　{LESSON_CONTRACT['title_jp']}", lesson_no=1)
    gb.set_lesson(1, SAMPLE_SYLLABUS, fade=False)
    gb.lesson_banner(
        doc,
        1,
        LESSON_CONTRACT["title_jp"],
        LESSON_CONTRACT["title_vn"],
        LESSON_CONTRACT["can_do_goals"],
    )
    gb.audio_qr(doc, 1, "♪1-01 – ♪1-02")
    gb.placeholder(doc, "1-01", LESSON_CONTRACT["illustration_cues"][0]["description"], 4.0)

    # 1. Hội thoại
    gb.section(doc, "1", "かいわ", "Hội thoại")
    p_sc = gb.para(doc, "GT_SubHead", "Ⅰ　" + LESSON_CONTRACT["dialogues"][0]["title"], check=False)
    gb.audio(p_sc, "1-01")
    gb.dialogue(doc, [(l["speaker"], l["text_ruby"]) for l in LESSON_CONTRACT["dialogues"][0]["lines"]])

    # 2. Từ vựng
    gb.section(doc, "2", "ことば", "Từ vựng")
    gb.vocab_table_4col(
        doc,
        [[v["group"], v["word_ruby"], v["meaning"], v["note"]] for v in LESSON_CONTRACT["vocabulary"]],
    )

    # 3. Ngữ pháp
    gb.section(doc, "3", "ぶんぽう", "Ngữ pháp")
    for gp in LESSON_CONTRACT["grammar_points"]:
        gb.para(doc, "GT_SubHead", gp["title"], check=False)
        c_pat = gb.box(doc, "pattern")
        gb.para(c_pat, "GT_Pattern", gp["pattern"], check=False)
        gb.para(doc, "GT_Body", gp["explanation"], check=False)
        for ex in gp["examples"]:
            gb.para(doc, "GT_Example", "・" + ex)

    # 4. Ghi chú cách nói
    gb.section(doc, "4", "ひょうげんノート", "Ghi chú cách nói")
    c_note = gb.box(doc, "note")
    gb.para(c_note, "GT_Note", "はじめまして：Dùng khi lần đầu gặp mặt, luôn đi kèm どうぞよろしく ở cuối câu.", check=False)

    # 5. Luyện tập
    gb.section(doc, "5", "れんしゅう", "Luyện tập")
    gb.para(doc, "GT_Note", "Mỗi bài tập có nhãn bậc: ① Cơ bản → ② Vận dụng → ③ Giao tiếp.", color=gb.GREY, check=False)
    p_ex = gb.para(doc, "GT_Instruction", "A. Luyện nói theo mẫu", check=False)
    gb.level_tag(p_ex, 1)
    gb.para(doc, "GT_Example", "例{れい}）はな ／ 学生{がくせい} → はなさんは学生{がくせい}です。", color=gb.BLUE)
    gb.para(doc, "GT_Exercise", "(1)\tふみ ／ 三年生{さんねんせい} → ＿＿＿＿＿＿＿＿＿＿＿＿")

    # 6. Đọc - Viết (I, II, III)
    gb.section(doc, "6", "よみかき", "Đọc – Viết")
    gb.para(doc, "GT_SubHead", "Ⅰ　漢字{かんじ}　Chữ Hán")
    gk.kanji_intro(doc)
    for k in LESSON_CONTRACT["kanji"]:
        gk.kanji_entry(doc, k["char"], k["meaning"], k["on"], k["kun"], k["compounds"])
    gk.kanji_vocab_box(doc, [["日本{にほん}", "にほん", "Nhật Bản"], ["学生{がくせい}", "がくせい", "sinh viên"]])

    gb.para(doc, "GT_SubHead", "Ⅱ　読{よ}みもの　Bài đọc")
    c_read = gb.box(doc, "culture")
    gb.para(c_read, "GT_Reading", LESSON_CONTRACT["reading"]["passage_ruby"])
    gb.para(doc, "GT_Instruction", "しつもん　Trả lời câu hỏi.", check=False)
    for idx, q in enumerate(LESSON_CONTRACT["reading"]["questions"], 1):
        gb.para(doc, "GT_Exercise", f"({idx})\t{q}\t→ ＿＿＿＿＿＿＿＿＿＿＿＿")

    gb.para(doc, "GT_SubHead", "Ⅲ　書{か}くれんしゅう　Luyện viết")
    gb.para(doc, "GT_Instruction", "Viết 3 câu tự giới thiệu bản thân.", check=False)
    for _ in range(3):
        gb.para(doc, "GT_Exercise", "＿" * 34, check=False)

    # 7. Luyện tập tổng hợp
    gb.section(doc, "7", "まとめのれんしゅう", "Luyện tập tổng hợp")
    gb.para(doc, "GT_Instruction", "A. Phỏng vấn bạn học trong lớp.", check=False)
    gb.grid_table(doc, ["Tên", "Năm học", "Trường"], [["", "", ""]], [5.0, 5.7, 6.0])

    # 8. Văn hóa
    gb.section(doc, "8", "ぶんか", "Văn hóa")
    gb.culture_box(
        doc,
        "Văn hóa chào hỏi (Ojigi)",
        ["Người Nhật thường cúi chào khi gặp mặt thay vì bắt tay."],
        "1-03",
        LESSON_CONTRACT["illustration_cues"][1]["description"],
    )

    # 9. Tự đánh giá
    gb.section(doc, "9", "じこひょうか", "Tự đánh giá")
    gb.self_eval_table(doc, LESSON_CONTRACT["can_do_goals"])

    # Appendix A-F
    gb.start_section(doc, "付録　Phụ lục cuối sách")
    p_app = gb.para(doc, "GT_LessonTitle", "付録{ふろく}")
    gb.add_text(p_app, "　Phụ lục cuối sách", size=16, bold=False, color=gb.BLUE, check=False)
    for code, title in [("A", "ことばリスト"), ("B", "ぶんぽうリスト"), ("C", "どうしのかつよう"), ("D", "漢字リスト"), ("E", "スクリプト"), ("F", "こたえ")]:
        gb.para(doc, "GT_SubHead", f"{code}　{title}", check=False)

    save_docx(doc, out_docx)

    if contracts_dir is not None:
        contracts_dir.mkdir(parents=True, exist_ok=True)
        export_lesson_contract(LESSON_CONTRACT, contracts_dir / "lesson_contract.json")
        export_studio_manifest(LESSON_CONTRACT, contracts_dir / "studio_manifest.json")
        export_qbank_chapter_scope(LESSON_CONTRACT, contracts_dir / "qbank_chapter_scope.json")

    return out_docx, list(gb.WARNINGS)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "izumi_book_sample.docx"))
    parser.add_argument("--contracts-dir", default=None)
    args = parser.parse_args()
    out, warnings = build_sample(Path(args.out), Path(args.contracts_dir) if args.contracts_dir else None)
    print(f"Built sample: {out} | builder warnings: {len(warnings)}")
    for w in warnings:
        print("  WARN:", w)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
