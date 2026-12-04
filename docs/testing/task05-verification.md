# Task 05 và 05B — xác minh đóng gói

Ngày cập nhật: 2026-12-04. Môi trường phát triển: Windows, Conda `ro-ai-rag`.

## Bằng chứng live do chủ dự án xác nhận

- `gemini-3.1-flash-lite` trả HTTP 503; lời gọi standalone `gemini-3.5-flash-lite` thành công. Log backend xác nhận đã nạp model `gemini-3.5-flash-lite`.
- Follow-up và câu hỏi “Rô AI là gì?” đã tạo câu trả lời live từ Gemini. PDF retrieval, citation trang 35, calculator `1250000 * 12% = 150000`, UTF-8, lịch sử và extractive fallback đã được chủ dự án xác nhận.
- Các kết quả fallback là đoạn trích có citation; chúng không chứng minh Gemini generation thành công.

## Kiểm tra cục bộ trong lượt đóng gói

- Đọc `app_storage/app.db` ở chế độ read-only: có ba assistant messages không mang nhãn fallback với citation đến PDF đã chọn ở trang 35. Bản gần nhất chứa đủ MySQL, PostgreSQL, SQLite, Microsoft SQL Server và Oracle Database; conversation đó có bốn messages. Có hai câu trả lời không mang nhãn fallback với citation `ro_ai_user_guide.md`. Kết quả SQLite chứng minh persistence tại thời điểm kiểm tra, chưa chứng minh tự thân một lần restart mới.
- System Help trước khi sửa: chunk hướng dẫn có `PDF`, `DOCX`, `TXT` và `100 MiB` được xếp thứ tư với score `0.410`, dưới `retrieval.min_score=0.5`. Ba chunk được chọn không chứa giới hạn file; context còn dư token nên không phải lỗi cắt context.
- Sau khi chỉnh câu chữ guide và re-index **chỉ** `rag_system_knowledge_v1`, chunk liên quan lên hạng nhất, score `0.715`. Context chứa đủ ba định dạng và `100 MiB`, có ba citations, dùng 343/1200 tokens.
- Collection system knowledge vẫn có bốn points sau lần re-index này. Không ghi hoặc re-index collection tài liệu cá nhân.
- `config.yaml` quy định `104857600` bytes = **100 MiB/file**. Yêu cầu kiểm tra 20 MiB không khớp cấu hình đang chạy; giới hạn không được đổi trong Task 05.
- Kiểm tra model sau cập nhật: `config.yaml` và effective `GEMINI_MODEL` đều là `gemini-3.5-flash-lite`; key chỉ được kiểm tra là có cấu hình, không ghi lại giá trị.
- Targeted pytest: `31 passed in 18.23s`. Non-live regression: `117 passed, 1 skipped, 8 deselected, 6 subtests passed in 21.61s`.
- Full pytest: `1 failed, 124 passed, 1 skipped, 1 warning, 6 subtests passed in 22.16s`. Failure duy nhất là Qdrant Cloud live integration bị chặn kết nối `WinError 10013` trong môi trường công cụ; không phải lỗi Chat API. Docker integration bị skip theo cấu hình hiện tại.

## Tệp thay đổi và giới hạn

- `config.yaml`: mặc định `gemini-3.5-flash-lite`.
- `.env.example`: đã có `GEMINI_MODEL=gemini-3.5-flash-lite`; giữ placeholder key.
- `knowledge_base/ro_ai_user_guide.md`: diễn đạt lại mục định dạng và dung lượng để retrieval tìm đúng evidence.
- `README.md`, tài liệu này: đồng bộ cấu hình, kết quả và cách kiểm tra.
- `scripts/verify_task05_live.ps1`: script có sẵn để chủ dự án chạy với UTF-8 và nhãn `PASS`/`FALLBACK`/`FAIL`.

Gemini live trên môi trường công cụ chưa được xác nhận trong lượt này. Cần chạy lại script sau khi khởi động backend với source mới; dùng `-ExistingConversationId` sau restart để kiểm tra history/citation cũ. Chỉ xem PDF và System Help đạt nghiệm thu generation khi script in `PASS`, không phải `FALLBACK`.
