# Task 10 Final Verification

Ngày xác minh: 2026-12-06. Môi trường Python: Conda `ro-ai-rag`.

## Phạm vi và kết quả

- Backend: `python -m unittest discover -s tests -v` — 298 tests, `OK (skipped=2)`. Hai integration được skip có chủ đích: Qdrant Cloud (endpoint trong `.env` không truy cập được) và Qdrant Docker integration (không cấu hình `QDRANT_DOCKER_TEST_URL`). Lần chạy đầu khi test Cloud tự nạp cấu hình `.env` có 1 lỗi kết nối Cloud; lần chạy xác nhận non-live đặt biến test-only không hợp lệ để test tự skip, không sửa `.env`.
- Frontend: `npm test -- --run` — 20 test files, 56 tests passed; `npm run typecheck` passed; `npm run build` passed.
- Task 10 focused backend checks: 128 tests passed trong `tests.test_config`, `tests.test_gemini_diagnostics` và `tests.test_task10_evidence`.
- Không chạy lại benchmark và không thay thế benchmark artifacts trong `results/`.

## Gemini live gần nhất

Số liệu được tái sử dụng từ lượt xác minh live cuối trước lần đóng gói này; không gọi lại Gemini trong lượt finalization:

- Câu hỏi subnet lặp 5 lần: 5/5 thành công, đều trả lời 8 mạng con với citation `[1]`.
- Summary phân cấp 3 lần: 2/3 thành công, dẫn nguồn `[1]`–`[6]` và báo đã xử lý 6/6 đoạn. Lượt còn lại thất bại với provider HTTP 429 (`sdk_error`), không phải citation/claim validation.
- Regression dùng response summary synthetic đã ghi nhận với citation dạng gộp `[3, 4]`: một lần recovery có giới hạn đổi sang marker riêng được chấp nhận sau khi chạy lại validators; response sai số liệu vẫn bị từ chối. Đây là test có mock, không phải bằng chứng rằng live recovery đã phát sinh trong lượt trên.

Ví dụ live subnet: “Chia mạng từ /24 thành /27 sẽ tạo được 8 mạng con [1].” Kết quả này chứng minh lần gọi cụ thể thành công, không bảo đảm Gemini luôn khả dụng.

## Docker và HTTP

Trước khi rebuild, hash source trong backend container khác workspace ở `src/chat/service.py` và `src/llm/gemini.py`; bundle frontend chỉ có accessible label cũ, chưa có nội dung hiển thị mới. Đã rebuild riêng `backend` và `frontend` bằng `docker compose up -d --build backend frontend` sau khi test đạt. Sau rebuild, hai hash backend khớp workspace; frontend bundle có hai lần xuất hiện chuỗi status (accessible label và nội dung hiển thị). Backend báo healthy; frontend, backend `/api/health` và frontend proxy `/api/health` đều trả HTTP 200. Qdrant container vẫn running.

Compose giữ `app_storage`, `qdrant_storage`, logs, Hugging Face cache và named volume Qdrant; không thực hiện xóa volume, reindex hoặc thao tác collection trong xác minh này.

Kiểm tra tồn tại sau recreate: `app_storage/app.db`, `app_storage/originals/`, `app_storage/bm25_v1.db` và `qdrant_storage/` đều còn. Không đọc hoặc ghi nội dung tài liệu riêng tư trong bước này.

## Giới hạn

- HTTP 429 làm kết quả live summary là 2/3; không tự retry quota.
- Qdrant Cloud integration không được xác minh live.
- `AI_USAGE.md` không tồn tại trong workspace tại thời điểm kiểm tra.
- Handbook tổng hợp trong `data/` được commit làm nguồn ground truth để tái lập dataset; 8 tài liệu tải lên riêng tư không được đưa vào commit hoặc benchmark.
