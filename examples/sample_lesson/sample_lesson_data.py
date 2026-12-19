"""Public Demo Lesson Data for IZUMI BOOK (original open sample, 0 copyrighted content)."""

SAMPLE_SYLLABUS = {
    1: {
        "kanji": "",
        "vocab": [
            "日本語", "日本", "本", "人", "学生", "先生", "大学", "友達",
            "今日", "明日", "時間", "毎日", "図書館", "教室",
        ],
        "extra": [
            "私", "名前", "国", "一年生", "三年生",
            "目次", "漢字", "日本人", "読", "来", "勉強", "書", "付録", "例", "第", "課",
            "登場人物",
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
    "title_vn": "Bạn mới tại Đại học IMEJI",
    "can_do_goals": [
        "Có thể chào hỏi và tự giới thiệu tên, năm học tại trường.",
        "Có thể hỏi và trả lời về giáo viên, sinh viên và môn học.",
        "Có thể sử dụng mẫu câu N は N です trong giao tiếp cơ bản.",
        "Có thể đọc hiểu đoạn giới thiệu ngắn có furigana.",
    ],
    "characters": [
        {
            "id": "NV-01",
            "name": "いずみ先生",
            "voice_profile": "Giáo viên Đại học IMEJI chuyên dạy ngữ pháp; điềm đạm, kỹ lưỡng, chu đáo (AivisSpeech: まい)",
            "studio_host_bridge": "Izumi",
        },
        {
            "id": "NV-02",
            "name": "はな",
            "voice_profile": "Sinh viên năm 1 Đại học IMEJI; hiền hậu, dễ thương, hay tò mò (AivisSpeech: 花音)",
            "studio_host_bridge": "Hana",
        },
        {
            "id": "NV-03",
            "name": "ふみ",
            "voice_profile": "Sinh viên năm 3, đàn anh của Hana tại Đại học IMEJI; trầm tính, chu đáo, ấm áp (AivisSpeech: fumifumi)",
            "studio_host_bridge": "Fumi",
        },
        {
            "id": "NV-04",
            "name": "なぎ先生",
            "voice_profile": "Giảng viên thực tập Đại học IMEJI chuyên dạy giao tiếp; lạc quan, yêu đời (AivisSpeech: Nagi)",
            "studio_host_bridge": "Nagi",
        },
    ],
    "dialogues": [
        {
            "scene_id": "1-01",
            "title": "Gặp gỡ tại sảnh Đại học IMEJI",
            "audio_track": "1-01",
            "lines": [
                {"speaker": "はな", "text_ruby": "はじめまして。はなです。イメジ大学{だいがく}の一年生{いちねんせい}です。"},
                {"speaker": "ふみ", "text_ruby": "はじめまして。ふみです。三年生{さんねんせい}です。どうぞよろしく。"},
                {"speaker": "いずみ", "text_ruby": "はなさん、ようこそ。いずみです。日本語{にほんご}の先生{せんせい}です。"},
                {"speaker": "なぎ", "text_ruby": "なぎです。いっしょにたのしく勉強{べんきょう}しましょう。"},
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
            "explanation": "Dùng để giới thiệu tên, vai trò hoặc trường học của N₁.",
            "examples": [
                "はなさんは学生{がくせい}です。",
                "いずみさんは日本語{にほんご}の先生{せんせい}です。",
            ],
        },
        {
            "title": "2.　N₁ の N₂　　Sở hữu / thuộc về",
            "pattern": "N₁ の N₂",
            "explanation": "Nối hai danh từ, trong đó N₁ bổ nghĩa cho N₂ (thuộc về N₁).",
            "examples": [
                "イメジ大学{だいがく}の学生{がくせい}です。",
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
        "passage_ruby": "はじめまして。私{わたし}の名前{なまえ}ははなです。イメジ大学{だいがく}の一年生{いちねんせい}です。毎日{まいにち}、図書館{としょかん}でふみさんと日本語{にほんご}を勉強{べんきょう}します。",
        "questions": [
            "はなさんはどこの大学{だいがく}の学生{がくせい}ですか。",
            "はなさんは毎日{まいにち}どこで日本語{にほんご}を勉強{べんきょう}しますか。",
        ],
    },
    "exercises": [
        {"level": 1, "prompt": "Ghép câu giới thiệu tên và trường học theo mẫu N₁ は N₂ です。"},
        {"level": 2, "prompt": "Đóng vai theo cặp hỏi thăm tên và năm học của bạn mới tại Đại học IMEJI."},
    ],
    "audio_manifest": {
        "engine": "aivis",
        "tracks": [
            {"track_id": "1-01", "title": "Hội thoại: Gặp gỡ tại sảnh Đại học IMEJI"},
            {"track_id": "1-02", "title": "Từ vựng trọng tâm Bài 1"},
        ],
    },
    "illustration_cues": [
        {
            "code": "1-01",
            "ratio": "3.9:1 (ngang)",
            "description": "Phong cách người thật (non-chibi): Hana, Fumi, cô Izumi và cô Nagi chào nhau tại sảnh Đại học IMEJI; bong bóng thoại 100% tiếng Nhật có furigana.",
            "language": "ja",
        },
        {
            "code": "1-03",
            "ratio": "1:1",
            "description": "Minh họa người thật (non-chibi): văn hóa cúi chào Ojigi của Nhật Bản.",
            "language": "ja",
        },
    ],
    "qbank_scope": {
        "vocab_items": ["日本語", "学生", "先生", "大学", "友達"],
        "grammar_points": ["N1 は N2 です", "N1 の N2"],
        "kanji_list": ["日", "本", "人", "学", "生"],
    },
}
