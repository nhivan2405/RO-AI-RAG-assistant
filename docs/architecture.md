# Kiến trúc Rô AI RAG

![Kiến trúc RAG](diagrams/architecture.png)

## Luồng indexing

TXT/PDF/DOCX → kiểm tra định dạng → trích xuất metadata có sẵn → Chunking → Embedding → Qdrant Local/Docker/Cloud.

![Luồng indexing](diagrams/ingestion.png)

## Luồng query và ứng dụng

Câu hỏi → router (calculator / system guide / tài liệu cá nhân) → Embedding → Dense Retrieval Top-K → Context Builder → Gemini → câu trả lời có citation mapping.

Ứng dụng FastAPI dùng SQLite cho users, documents, conversations và messages; file gốc nằm ở `app_storage/originals/`. Tài liệu cá nhân dùng collection `rag_app_minilm_v1` với filter bắt buộc `user_id` và `document_id`. Hướng dẫn Rô AI dùng collection riêng `rag_system_knowledge_v1`, không trộn evidence với tài liệu cá nhân. Qdrant Local được giữ persistent dưới `app_storage/qdrant_storage/`.

![Indexing và query](diagrams/index_query.png)

## Hướng nghiên cứu mở rộng

![OCR](diagrams/ingestion_ocr.png)

OCR cho PDF scan/ảnh, reranking, hybrid retrieval và public Cloud deployment là **định hướng**, chưa được tính là chức năng đã hoàn thành. FastAPI backend hiện đã có health, auth, document, chat, citation, history và calculator endpoints. React frontend gọi các endpoint này qua các service riêng cho auth, documents và conversations; Markdown không cho phép HTML thô, citation giữ ID do Backend trả về.

## Vấn đề kiến trúc theo dõi cho Tasks 10–13

- Task 10: tách retrieval của `ChatService` qua giao diện có thể thay thế để thử Dense, Hybrid và Reranking mà vẫn giữ filter quyền sở hữu.
- Task 11: tách cập nhật index user guide khỏi đường truy vấn và bảo đảm không mất evidence khi cập nhật thất bại.
- Task 12: làm rõ transaction của việc lưu user/assistant messages và xử lý lỗi giữa hai lần ghi.
- Task 13: so sánh các phương án bằng benchmark nhất quán, rồi hợp nhất các thành phần được chọn thành **một production RAG pipeline**. RAG V1 và V2 là các giai đoạn nghiên cứu; chỉ giữ baseline strategy riêng khi cần tái lập đánh giá.
