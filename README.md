<div align="center">
  <img src="assets/fie-hcmute-logo.png" alt="Logo khoa FIE HCMUTE" width="160">
  <h1>Rô AI RAG Assistant</h1>
  <p>Hệ thống tra cứu tài liệu học tập có căn cứ cho sinh viên.</p>
</div>

## Mục tiêu

Sinh viên thường phải tìm lại quy định, công thức, bảng số liệu và hướng dẫn trong nhiều tài liệu, đặc biệt khi ôn tập hoặc làm bài thi mở tài liệu nhưng thời gian có hạn. Rô AI dùng Retrieval-Augmented Generation (RAG) để tìm các đoạn liên quan trước, sau đó chỉ tạo câu trả lời dựa trên evidence được chọn.

Đây là hệ thống RAG theo tài liệu, không phải chatbot trả lời theo kiến thức không kiểm soát. Nếu evidence không đủ, hệ thống trả về thông báo an toàn thay vì suy đoán.

## Thành phần đã triển khai

- Nạp TXT, PDF có text extractable và DOCX; giữ metadata nguồn khi có.
- Chunking fixed, recursive và structure-aware với chunk ID ổn định.
- Embedding MiniLM/BGE-M3, kiểm tra dimension và persistence Qdrant.
- Dense retrieval có Top-K, threshold, lọc metadata, xếp hạng ổn định và khử trùng lặp.
- Context Builder chọn evidence theo token budget, không cắt nội dung làm hỏng citation.
- Gemini RAG có prompt tiếng Việt grounded, citation mapping, kiểm tra claim theo evidence và xử lý lỗi API.
- Qdrant Local mặc định; Docker và Cloud chỉ được dùng khi cấu hình backend rõ ràng.
- Evaluation có Recall@K, Precision@K, MRR, nDCG@K, Hit@K và artifact đã lưu trong `results/`.

FastAPI backend hiện có xác thực cá nhân, thư viện tài liệu SQLite, lưu file gốc, upload/indexing, chat grounded có citation, lịch sử hội thoại và calculator an toàn. React frontend đã nối các luồng xác thực, tài liệu, chat, citation và lịch sử với API hiện có. Hybrid Search là chế độ tùy chọn; OCR và reranking chưa được triển khai.

### Task 10 — Retrieval và Answer Intelligence

Task 10.2–10.5 bổ sung giao diện retrieval Dense/Hybrid, BM25 + RRF, multi-hop có giới hạn, đánh giá evidence, phép tính grounded, summary phân cấp có ngân sách, kiểm tra citation/claim và document scope. Heuristic claim validation ở chế độ `advisory` không chặn các khác biệt ngữ nghĩa chưa chắc chắn; citation ID và mismatch số liệu/điều kiện được xác nhận vẫn được kiểm tra. `llm.temperature` mặc định `0.0`. Nếu câu trả lời gộp citation nhiều nguồn sai định dạng và claim validator báo mismatch, hệ thống cho phép tối đa một lần sinh lại trong scope hiện tại; câu trả lời mới phải vượt lại toàn bộ validation. Điều này không bảo đảm Gemini luôn sẵn sàng hoặc summary luôn đầy đủ khi API/resource budget cạn.

Kết quả kiểm thử Task 10, giới hạn và số liệu live được ghi tại [docs/testing/task10-final-verification.md](docs/testing/task10-final-verification.md). Benchmark artifacts hiện có trong `results/` được giữ theo run ID; Task này không chạy lại benchmark.

### Cập nhật Phase 4

Phase 4 hiện dùng SQLite ở `app_storage/app.db`, file gốc ở `app_storage/originals/` và Qdrant Local riêng ở `app_storage/qdrant_storage/`. Collection ứng dụng là `rag_app_minilm_v1`, tách biệt với collection demo `rag_demo`.

### Hybrid Retrieval (Task 10.3)

`retrieval.strategy` mặc định là `dense`; đặt `hybrid` để kết hợp Dense và BM25 trên tài liệu người dùng đã chọn. BM25 lưu riêng ở `app_storage/bm25_v1.db`, không thay schema Qdrant. Khi index thành công, toàn bộ chunk của tài liệu được thay nguyên tử theo hash và scope người dùng; upload/index lại tài liệu đã indexed chỉ tái sử dụng, xóa tài liệu sẽ xóa mục từ vựng. Tài liệu có sẵn từ trước chưa có BM25 đầy đủ sẽ dùng Dense cho toàn bộ truy vấn đó, không tự reindex. Tóm tắt/quiz toàn tài liệu tiếp tục đọc chunk theo thứ tự qua Qdrant.

BM25 tách từ Unicode, giữ các dạng như `BGE-M3`, `C++`, `3.8` và `50%`; tiếng Việt hiện tách theo từ cách khoảng trắng, chưa phân đoạn từ ghép. RRF dùng tổng `1 / (rrf_k + thứ_hạng)` của hai nhánh và chuẩn hóa bằng `2 / (rrf_k + 1)` để dùng ngưỡng hiện hành. Các tham số `rrf_k`, `bm25_k1`, `bm25_b` nằm trong `config.yaml`. Điểm Hybrid không phải cosine và ngưỡng không xác nhận tính đúng của evidence. Kho BM25 chứa nội dung tài liệu cá nhân và phải được bảo vệ/backup cùng `app_storage`.

### Advanced Retrieval (Task 10.4)

`retrieval.advanced_enabled` bật bộ truy xuất nâng cao cho Hybrid; đặt `false` để trở về Hybrid cũ. Dense không đổi. Thứ hạng dựa trên độ bao phủ từ khóa và cosine Dense khi có; điểm RRF gốc được giữ riêng ở `retrieval_score`, không được coi là xác suất đúng. Tối đa `multi_hop_limit` vế được tìm thêm trong cùng phạm vi chủ sở hữu và tài liệu đã chọn. Câu hỏi tiếp nối chỉ dùng lịch sử có citation thuộc tài liệu hiện hành. Không dùng LLM hoặc mô hình reranker mới. Từ khóa khớp một phần vẫn có thể vượt ngưỡng evidence; tầng sinh vẫn phải kiểm tra tính grounded.

### Frontend

Frontend React, TypeScript và Vite nằm trong `frontend/`. Để chạy backend bằng Conda `ro-ai-rag` trên máy Windows phát triển, dùng `npm run backend` từ thư mục gốc. Để chạy riêng frontend dev server, mở PowerShell khác tại thư mục gốc repository:

```powershell
cd frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

Mở `http://127.0.0.1:5173`. Biến `VITE_API_BASE_URL` trong `.env.local` là URL công khai của backend, mặc định `http://127.0.0.1:8000`; không đặt API key tại đây. Backend cho phép CORS từ `http://127.0.0.1:5173` và `http://localhost:5173`. Tài khoản được đăng ký, đăng nhập, kiểm tra phiên và đăng xuất qua API thật. Token được giữ trong `sessionStorage` để khôi phục khi tải lại tab, rồi xác minh bằng `/api/auth/me`; đóng tab sẽ xóa phiên phía trình duyệt. Thư viện hỗ trợ upload, lập chỉ mục, chọn và xóa tài liệu; chat hỗ trợ nhiều tài liệu, hướng dẫn hệ thống, phép tính, lịch sử và citation. Chạy kiểm thử bằng `npm test`, kiểm tra kiểu bằng `npm run typecheck`, tạo bản build bằng `npm run build`.

Renderer hỗ trợ Markdown, citation và biểu thức toán thông dụng; cú pháp LaTeX không được hỗ trợ được giữ nguyên. Khi gửi câu hỏi, giao diện hiển thị “Rô AI đang tạo câu trả lời” với ba dấu chấm, khóa gửi trùng và tự cuộn đến phản hồi đang chờ.

### Docker Compose

Khởi động bằng `docker compose up -d`. Compose giữ `app_storage`, Qdrant Local và log qua bind mounts, Qdrant Server qua named volume, đồng thời mount model cache chỉ đọc. Không dùng `docker compose down -v` nếu cần giữ dữ liệu. Cấu hình mặc định của ứng dụng vẫn chọn Qdrant Local; service Qdrant Server được chạy độc lập và chỉ được ứng dụng dùng khi `vectordb.backend` cùng URL được cấu hình rõ ràng. Frontend Nginx proxy `/api/` đến backend.

## Kiến trúc

`Ingestion → Chunking → Embedding → Qdrant → Dense Retrieval (tùy chọn Dense + BM25 + RRF) → Context Builder → Gemini`

Chi tiết sơ đồ và các giới hạn nghiên cứu: [docs/architecture.md](docs/architecture.md).

## Cài đặt

Từ một bản clone mới, tạo môi trường Conda và cài Python dependencies (Python 3.11):

```powershell
git clone https://github.com/nhivan2405/RO-AI-RAG-assistant.git
cd RO-AI-RAG-assistant
conda env create -f environment.yml
conda run -n ro-ai-rag python -m pip install -r requirements.txt
conda run -n ro-ai-rag python -m pip check
Copy-Item .env.example .env
```

Thay `GEMINI_API_KEY` trong `.env` bằng key cá nhân để tạo câu trả lời qua Gemini; xác nhận `GEMINI_MODEL` đang có quyền truy cập. Với Qdrant Local mặc định, không cần server hoặc `QDRANT_API_KEY`. Không commit `.env`, API key, Qdrant Local storage hay dữ liệu học tập riêng tư.

## Cấu hình

`config.yaml` là nguồn cấu hình không nhạy cảm. Model sinh mặc định là `gemini-3.5-flash-lite`; có thể ghi đè bằng `GEMINI_MODEL` trong `.env` hoặc environment variables. Biến bí mật đọc từ `.env` hoặc environment variables:

- `GEMINI_API_KEY`, `GEMINI_MODEL`
- `QDRANT_URL`, `QDRANT_API_KEY`
- `EMBED_MODEL`, `CHUNK_SIZE`, `CHUNK_OVERLAP`, `TOP_K`

Tóm tắt phân cấp có giới hạn theo request trong `prompts`: `summary_max_gemini_calls` (24), `summary_max_processing_seconds` (120) và `summary_max_context_chars` (40000). Khi chạm giới hạn, hệ thống trả các nhóm đã hoàn tất cùng số đoạn đã xử lý/bỏ qua và ghi rõ phạm vi có thể chưa đầy đủ.

Mặc định dùng Qdrant Local tại `qdrant_storage/`, collection `rag_demo`. Không đổi model trong một collection đã index.

### Qdrant Docker

```powershell
docker compose up -d
$env:QDRANT_URL = "http://localhost:6335"
```

Đặt `vectordb.backend: docker` trong `config.yaml`. Docker Compose dùng named volume `qdrant_docker_storage`; không tự di chuyển Local storage.

### Qdrant Cloud

Đặt endpoint HTTPS và API key trong `.env`, sau đó chọn backend Cloud:

```env
QDRANT_URL=https://your-cluster.cloud.qdrant.io
QDRANT_API_KEY=your-api-key
```

```yaml
vectordb:
  backend: cloud
  cloud_collection_name: ro_ai_handbook_cloud
```

Cloud dùng collection và metadata path riêng. Không upload tài liệu riêng tư nếu chưa được phép.

## Sử dụng

### Backend API cục bộ

Backend không tải embedding model, không kết nối Qdrant và không tạo collection khi khởi động. Từ thư mục gốc repository, chạy:

```powershell
conda run -n ro-ai-rag python -m uvicorn src.api.app:create_app --factory --host 127.0.0.1 --port 8000
```

Mở Swagger UI tại `http://127.0.0.1:8000/docs`; health endpoint là `http://127.0.0.1:8000/api/health`. CORS chỉ cho phép các origin Vite cục bộ đã khai báo trong `config.yaml`.

Nếu đã có Uvicorn process cũ, hãy dừng process đó rồi khởi động lại từ workspace hiện tại để nạp source mới. Runtime diagnostics ghi vào `logs/app.log`, chỉ gồm request ID, route, stage, model, error type và provider status; không ghi key, prompt hoặc private evidence. Dùng `scripts/verify_task05_live.ps1` để kiểm tra Gemini, citation và lịch sử; nhãn `FALLBACK` chỉ xác nhận trích xuất evidence khi Gemini tạm thời không khả dụng.

Các endpoint tài liệu yêu cầu bearer session: `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/documents`, `GET /api/documents`, `GET /api/documents/{document_id}`, `POST /api/documents/{document_id}/index` và `DELETE /api/documents/{document_id}`. Upload nhận PDF có text extractable, DOCX, TXT và MD; giới hạn mặc định là 100 MiB/file, 1.000 tài liệu active/người dùng và 10 GiB file gốc retained/người dùng (kể cả soft delete). Upload ghi theo block 1 MiB, còn embedding/Qdrant ghi theo batch 32 chunks để tránh giữ cả tài liệu lớn trong RAM. Tài liệu trùng nội dung của cùng người dùng dùng lại metadata/index đã có; xóa API là soft delete và giữ file gốc để đảm bảo chính sách dung lượng.

Chat có các endpoint `POST /api/conversations`, `GET /api/conversations`, `GET /api/conversations/{conversation_id}`, `DELETE /api/conversations/{conversation_id}` và `POST /api/conversations/chat`. Bốn intent `qa`, `summary`, `explanation`, `quiz` có đường xử lý riêng trong cùng pipeline. Q&A dùng semantic Top-K; tóm tắt xử lý chunk theo thứ tự qua các nhóm có giới hạn; giải thích và quiz theo chủ đề dùng semantic retrieval, quiz toàn tài liệu dùng sample chunk tuần tự giới hạn. Tác vụ trên tài liệu yêu cầu chọn ít nhất một tài liệu đã index; không tự chuyển yêu cầu tài liệu sang knowledge base. Mỗi truy vấn chỉ lấy tài liệu thuộc người dùng và document IDs được chọn; server áp filter `user_id` và `document_id` cho Qdrant. Lịch sử gần nhất được giới hạn sáu messages và citation excerpts hỗ trợ follow-up. Không gửi `document_ids` để hỏi knowledge base hướng dẫn sử dụng Rô AI, lưu ở collection tách biệt `rag_system_knowledge_v1`. Response lưu số chunk được xem xét riêng với citations thực sự được câu trả lời dùng. Gửi `calculation_expression` hoặc yêu cầu rõ dạng `Tính 1250000 * 12%` để tính số học deterministic; kết quả được gắn nhãn đã xác minh và không do Gemini tạo.

Đặt tài liệu được phép sử dụng vào `data/`, rồi chạy retrieval không dùng LLM:

```powershell
& "C:\Users\Lenovo\anaconda3\envs\ro-ai-rag\python.exe" main.py --no-llm --question "Sinh viên được mượn bao nhiêu quyển sách?"
```

Chỉ gọi Gemini khi thêm `--gemini` và đã có `GEMINI_API_KEY`:

```powershell
& "C:\Users\Lenovo\anaconda3\envs\ro-ai-rag\python.exe" main.py --gemini --question "Sinh viên được mượn bao nhiêu quyển sách?"
```

## Đánh giá và kiểm thử

Chạy toàn bộ regression tests:

```powershell
& "C:\Users\Lenovo\anaconda3\envs\ro-ai-rag\python.exe" -m unittest discover -s tests -v
```

Benchmark dùng run ID mới để không ghi đè artifact:

```powershell
& "C:\Users\Lenovo\anaconda3\envs\ro-ai-rag\python.exe" evaluate.py --run-id phase3-check-001
```

Kết quả benchmark hiện có chỉ phản ánh corpus minh họa và ground truth đã lưu; không đại diện cho quy định chính thức hay mọi tài liệu học tập. Xem methodology tại `docs/research/`.

## An toàn Git và dữ liệu

- Kiểm tra `git status` trước khi stage thay đổi.
- Không stage `.env`, Qdrant storage, log, temporary storage hoặc tài liệu không được phép chia sẻ.
- Chỉ công bố repository/tài liệu khi đã kiểm tra quyền truy cập và thông tin cá nhân.
- Không dùng force push, reset, prune hoặc xóa collection để xử lý xung đột lịch sử.

## Tài liệu nghiên cứu

- [Kiến trúc](docs/architecture.md)
- [Hợp đồng Backend API cho React](docs/api-contract.md)
- [Embedding Evaluation V2](docs/research/embedding_evaluation_v2.md)
- [Retrieval baseline](docs/research/retrieval_evaluation_baseline.md)
- [So sánh công nghệ](docs/research/technology_comparison.md)
