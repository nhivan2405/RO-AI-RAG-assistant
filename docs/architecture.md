# Kiến trúc Rô AI RAG

![Kiến trúc RAG](diagrams/architecture.png)

## Luồng indexing

TXT/PDF/DOCX → kiểm tra định dạng → trích xuất metadata có sẵn → Chunking → Embedding → Qdrant Local/Docker/Cloud.

![Luồng indexing](diagrams/ingestion.png)

## Luồng query và ứng dụng

Câu hỏi → phân loại intent/context → calculator grounded hoặc retrieval trong scope → Dense hoặc Dense + BM25/RRF → query decomposition có giới hạn khi bật → Context Builder → Gemini → kiểm tra citation/claim → grounded answer hoặc abstention.

Ứng dụng FastAPI dùng SQLite cho users, documents, conversations và messages; file gốc nằm ở `app_storage/originals/`. Tài liệu cá nhân dùng collection `rag_app_minilm_v1` với filter bắt buộc `user_id` và `document_id`. Hướng dẫn Rô AI dùng collection riêng `rag_system_knowledge_v1`, không trộn evidence với tài liệu cá nhân. Qdrant Local được giữ persistent dưới `app_storage/qdrant_storage/`.

![Indexing và query](diagrams/index_query.png)

## Trạng thái Phase 5

![OCR](diagrams/ingestion_ocr.png)

Dense retrieval, BM25/RRF tùy chọn, multi-hop có giới hạn, context assembly, grounded calculation, summary phân cấp có giới hạn tài nguyên và citation/claim validation đã có trong code và regression tests. Bằng chứng live gần nhất và giới hạn tích hợp Cloud được ghi trong `docs/testing/task10-final-verification.md`; test mock không được xem là xác minh live.

FastAPI backend có health, auth, document, chat, citation, history và calculator endpoints. React frontend gọi các endpoint qua service riêng; Markdown không cho phép HTML thô và citation giữ ID do Backend trả về. OCR cho PDF scan/ảnh, reranking và public Cloud deployment vẫn là hướng nghiên cứu, chưa được tính là chức năng hoàn thành.

## Hướng tiếp theo

Tiếp tục theo dõi quota/availability của Gemini và chạy Cloud integration chỉ trong môi trường có endpoint được cấp phép. Các task kế tiếp tách khỏi phạm vi Task 10; không coi OCR, reranking hoặc Cloud deployment công khai là đã nghiệm thu.
