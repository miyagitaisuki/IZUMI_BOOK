# GEMINI.md — Quy tắc dự án `IZUMI_BOOK`

1. Tuân thủ nghiêm ngặt [AGENTS.md](AGENTS.md) (R01–R08, cấm `git clean -fdx`, rào chắn Public Repo).
2. Mọi thay đổi định dạng/nội dung giáo trình phải bám sát [docs/STYLE_GUIDE.md](docs/STYLE_GUIDE.md) và chạy `python -m izumi_book qc` đạt `0` errors, `0` warnings.
3. Tuyệt đối không lạm dụng `check=False` để che giấu lỗi thiếu furigana hoặc từ ngoài danh sách kiểm soát.
4. Mọi cấu hình Audio phải dùng **AivisSpeech** (`audio_engine: "aivis"`), nghiêm cấm VOICEVOX.
5. Không tự ý `git push` khi chưa có xác nhận của thầy.
