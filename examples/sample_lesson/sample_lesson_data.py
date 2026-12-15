# -*- coding: utf-8 -*-
"""Public Demo Lesson Data for IZUMI BOOK (original open sample, 0 copyrighted content)."""

SAMPLE_SYLLABUS = {
    1: {
        "kanji": "",
        "vocab": [
            "日本語", "日本", "本", "人", "学生", "先生", "大学", "友達",
            "今日", "明日", "時間", "毎日", "図書館", "教室",
        ],
        "extra": [
            "私", "名前", "国", "ベトナム", "東京",
            "目次", "漢字", "日本人", "読", "来", "勉強", "書", "付録", "例", "第", "課",
        ],
    }
}

LESSON_CONTRACT = {
    "schema_version": "1.0.0",
    "brand": "IZUMI BOOK",
    "booklet_no": 1,
    "lesson_no": 1,
    "jlpt_level": "N5",
    "title_jp": "あたらしいともだち",
    "title_vn": "Bạn mới",
    "can_do_goals": [
        "Có thể chào hỏi và tự giới thiệu tên, quốc tịch.",
        "Có thể hỏi và trả lời về trường học, ngành học.",
        "Có thể sử dụng mẫu câu N は N です trong giao tiếp cơ bản.",
        "Có thể đọc hiểu đoạn giới thiệu ngắn có furigana.",
    ],
    "characters": [
        {
            "id": "NV-01",
            "name": "ミン",
            "voice_profile": "Nam trẻ, nói chậm rõ (AivisSpeech)",
            "studio_host_bridge": "Izumi",
        },
        {
            "id": "NV-02",
            "name": "ゆい",
            "voice_profile": "Nữ trẻ, tự nhiên (AivisSpeech)",
            "studio_host_bridge": "Hana",
        },
    ],
    "dialogues": [
        {
            "scene_id": "1-01",
            "title": "Gặp gỡ tại sảnh trường đại học",
            "audio_track": "1-01",
            "lines": [
                {"speaker": "ミン", "text_ruby": "はじめまして。ミンです。"},
                {"speaker": "ゆい", "text_ruby": "はじめまして。ゆいです。ベトナムの人{ひと}ですか。"},
                {"speaker": "ミン", "text_ruby": "はい、そうです。さくら大学{だいがく}の学生{がくせい}です。"},
                {"speaker": "ゆい", "text_ruby": "わたしは日本{にほん}の学生{がくせい}です。どうぞよろしく。"},
            ],
        }
    ],
    "vocabulary": [
        {"group": "Danh từ", "word_ruby": "日本語{にほんご}", "meaning": "tiếng Nhật", "note": ""},
        {"group": "Danh từ", "word_ruby": "学生{がくせい}", "meaning": "sinh viên, học sinh", "note": ""},
        {"group": "Danh từ", "word_ruby": "先生{せんせい}", "meaning": "giáo viên", "note": ""},
        {"group": "Danh từ", "word_ruby": "大学{だいがく}", "meaning": "trường đại học", "note": ""},
        {"group": "Danh từ", "word_ruby": "友達{ともだち}", "meaning": "bạn bè", "note": ""},
    ],
    "grammar_points": [
        {
            "title": "1.　N₁ は N₂ です　　Khẳng định danh từ",
            "pattern": "N₁ は N₂ です。",
            "explanation": "Dùng để giới thiệu tên, nghề nghiệp hoặc quốc tịch của N₁.",
            "examples": [
                "ミンさんは学生{がくせい}です。",
                "ゆいさんは日本{にほん}の人{ひと}です。",
            ],
        },
        {
            "title": "2.　N₁ の N₂　　Sở hữu / thuộc về",
            "pattern": "N₁ の N₂",
            "explanation": "Nối hai danh từ, trong đó N₁ bổ nghĩa cho N₂ (thuộc về N₁).",
            "examples": [
                "さくら大学{だいがく}の学生{がくせい}です。",
                "日本語{にほんご}の先生{せんせい}です。",
            ],
        },
    ],
    "kanji": [
        {"char": "日", "meaning": "NHẬT (ngày, mặt trời)", "on": "ニチ・ジツ", "kun": "ひ・か", "compounds": [["日本{にほん}", "にほん", "Nhật Bản"], ["今日{きょう}", "きょう", "hôm nay"]]},
        {"char": "本", "meaning": "BẢN (sách, gốc)", "on": "ホン", "kun": "もと", "compounds": [["日本語{にほんご}", "にほんご", "tiếng Nhật"], ["本{ほん}", "ほん", "quyển sách"]]},
        {"char": "人", "meaning": "NHÂN (người)", "on": "ジン・ニン", "kun": "ひと", "compounds": [["日本人{にほんじん}", "にほんじん", "người Nhật"], ["人{ひと}", "ひと", "người"]]},
        {"char": "学", "meaning": "HỌC (học tập)", "on": "ガク", "kun": "まな（ぶ）", "compounds": [["学生{がくせい}", "がくせい", "sinh viên"], ["大学{だいがく}", "だいがく", "đại học"]]},
        {"char": "生", "meaning": "SINH (sống, sinh ra)", "on": "セイ・ショウ", "kun": "い（きる）", "compounds": [["先生{せんせい}", "せんせい", "giáo viên"], ["学生{がくせい}", "がくせい", "sinh viên"]]},
    ],
    "reading": {
        "passage_ruby": "はじめまして。私{わたし}の名前{なまえ}はミンです。ベトナムから来{き}ました。さくら大学{だいがく}の学生{がくせい}です。毎日{まいにち}、図書館{としょかん}で日本語{にほんご}を勉強{べんきょう}します。",
        "questions": [
            "ミンさんはどこの国{くに}の人{ひと}ですか。",
            "ミンさんは毎日{まいにち}どこで日本語{にほんご}を勉強{べんきょう}しますか。",
        ],
    },
    "exercises": [
        {"level": 1, "prompt": "Ghép câu giới thiệu tên và trường học theo mẫu N₁ は N₂ です。"},
        {"level": 2, "prompt": "Đóng vai theo cặp hỏi thăm tên và quốc tịch của bạn mới."},
    ],
    "audio_manifest": {
        "engine": "aivis",
        "tracks": [
            {"track_id": "1-01", "title": "Hội thoại: Gặp gỡ tại sảnh trường"},
            {"track_id": "1-02", "title": "Từ vựng trọng tâm Bài 1"},
        ],
    },
    "illustration_cues": [
        {
            "code": "1-01",
            "ratio": "3.9:1 (ngang)",
            "description": "Min và Yui chào nhau tại sảnh trường đại học.",
            "language": "ja",
        },
        {
            "code": "1-03",
            "ratio": "1:1",
            "description": "Minh họa văn hóa cúi chào Ojigi của Nhật Bản.",
            "language": "ja",
        },
    ],
    "qbank_scope": {
        "vocab_items": ["日本語", "学生", "先生", "大学", "友達"],
        "grammar_points": ["N1 は N2 です", "N1 の N2"],
        "kanji_list": ["日", "本", "人", "学", "生"],
    },
}
