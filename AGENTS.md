# Hướng dẫn cho mọi agent trong repo `IZUMI_BOOK`

- **Quy tắc Dọn rác Repo 2 lớp & Cấm `git clean -fdx` (R08 — Bắt buộc):**
  - **Nhịp 1 — Chặn rác TRƯỚC commit/merge:** luôn chạy `git status --short` và `git diff --stat` trước khi báo xong; dọn sạch file nháp AI vào thư mục scratch của phiên và khóa `.gitignore` để rác không lọt vào lịch sử Git.
  - **Nhịp 2 — Dọn đĩa local NGAY SAU merge:** xóa nhánh local đã merge (`git branch -d`, không dùng `-D`), dọn worktree cũ (`git worktree remove` + `git worktree prune`), xóa cache/file `.tmp` 0 byte cũ >24h (không đi xuyên symlink/junction; khóa `.env*`).
  - **Cấm tuyệt đối `git clean -fdx`:** luôn kiểm tra bằng `--dry-run` hoặc `git clean -nd` trước khi xóa bất kỳ file untracked nào.
  - `tools/clean_repo.py` CHỈ dùng riêng cho `demix`; không chép sang `IZUMI_BOOK`.
- **Rào chắn Repo Public (R05 — Sống còn):**
  - `IZUMI_BOOK` trên GitHub là **PUBLIC**. Tuyệt đối KHÔNG commit `booklets/`, `sources/`, `dist/`, `assets/`, `archive/`, `local_docs/`, file nhị phân > 5 MB, sách bản quyền (Genki, Mimikara, Soumatome, Try, Speed Master...), hay thông tin cá nhân/API key.
  - Bắt buộc chạy `python scripts/check_public_guardrails.py` và `pytest -q` trước khi commit/push.
- **Quy ước Agent (`1-in-flight / repo`):**
  - Hermes Agent chỉ còn duy nhất 1 bot là `Aoi`; `Izumi` là tên trợ lý Antigravity; cùng `Nagi` và `Claude`.
- **Sổ Cái Tổng (`QUY_LUAT` R01–R07):**
  - Sau khi thầy duyệt `git push` lần đầu, nhân bản 1 tab chuẩn trên `Sổ Cái Tổng` đặt tên chính xác `IZUMI_BOOK` (R06) và ghi mọi sự kiện `COMMIT`, `PUSH`, `PR_OPEN`, `MERGE`, `CI_CHECK`, `BLOCKED`, `NOTE` vào tab `IZUMI_BOOK`.
