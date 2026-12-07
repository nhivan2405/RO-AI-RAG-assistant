<div align="center">
  <img src="assets/fie-hcmute-logo.png" alt="Logo khoa FIE HCMUTE" width="145">
  <h1>Rô AI - Trợ lý tra cứu tài liệu học tập</h1>
  <p>Ứng dụng hỏi đáp trên tài liệu do người dùng tải lên, có trích dẫn nguồn.</p>
</div>

## 1. Giới thiệu dự án

Rô AI hỗ trợ sinh viên và giảng viên tìm thông tin trong tài liệu học tập, quy định và hướng dẫn. Hệ thống tìm các đoạn liên quan trong tài liệu trước khi tạo câu trả lời. Cách làm này gọi là **RAG** (Retrieval-Augmented Generation, sinh câu trả lời có bổ sung ngữ cảnh truy xuất).

Ứng dụng hiện hỗ trợ TXT, PDF có lớp văn bản, DOCX và Markdown. PDF scan chưa được OCR. Mỗi tài khoản có vùng tài liệu và hội thoại riêng.

## 2. Chức năng hiện có

- Đăng ký, đăng nhập, đăng xuất và quản lý hội thoại theo tài khoản.
- Tải lên, lưu file gốc, kiểm tra trùng nội dung và lập chỉ mục theo yêu cầu.
- Hỏi đáp trên tài liệu được chọn; câu trả lời có trích dẫn đến các đoạn nguồn.
- Tìm kiếm Dense bằng embedding; tìm kiếm từ khóa BM25; kết hợp Dense và BM25 bằng RRF khi được cấu hình. Tài liệu chưa có snapshot BM25 đầy đủ có thể dùng Dense dự phòng.
- Hỗ trợ một số câu hỏi tiếp nối, nhiều ý, phép tính an toàn, giải thích, tóm tắt có giới hạn tài nguyên và tạo quiz.
- Giao diện React hiển thị Markdown, mã, công thức phổ biến, nguồn trích dẫn, trạng thái chờ và hủy yêu cầu.

Neural reranking, OCR tài liệu scan và triển khai Qdrant Cloud cho API ứng dụng chưa được xác nhận là chức năng hoàn chỉnh.

## 3. Kiến trúc và luồng xử lý

```mermaid
flowchart LR
    U[Người dùng] --> F[React + TypeScript]
    F -->|HTTP API| A[FastAPI]
    A --> S[SQLite: tài khoản, tài liệu, hội thoại]
    A --> O[File gốc]
    A --> I[Ingestion]
    I --> C[Chunking]
    C --> E[Embedding: MiniLM]
    E --> Q[Qdrant Local]
    E --> B[BM25: SQLite riêng]
    Q --> R[Dense / Hybrid RRF]
    B --> R
    R --> X[Context Builder + citation]
    X --> G[Gemini]
    G --> V[Kiểm tra citation và câu trả lời]
    V --> S
    V --> F
```

1. **Ingestion** đọc TXT, PDF có văn bản, DOCX hoặc Markdown và trích xuất nội dung hỗ trợ.
2. **Chunking** chia tài liệu thành các đoạn, giữ metadata nguồn và vị trí có sẵn.
3. **Embedding** chuyển đoạn văn thành vector bằng SentenceTransformers; model mặc định là multilingual MiniLM.
4. **Vector Database** là Qdrant, nơi lưu vector và payload của các đoạn tài liệu.
5. **Retrieval** lấy các đoạn theo phạm vi tài khoản/tài liệu. Dense tìm tương đồng vector; BM25 tìm từ khóa; Hybrid gộp thứ hạng bằng Reciprocal Rank Fusion (RRF).
6. **Context Builder** chọn bằng chứng trong giới hạn cấu hình và gắn citation ID vào từng excerpt.
7. **LLM** gửi câu hỏi cùng bằng chứng tới Gemini. **Validation** kiểm tra citation, phép tính được hỗ trợ và trạng thái thiếu bằng chứng trước khi lưu câu trả lời.

API ứng dụng hiện khởi tạo Qdrant Local tại `app_storage/qdrant_storage/`. Dịch vụ `qdrant` trong Docker Compose là Qdrant Server riêng để chạy integration test hoặc kiểm tra thủ công; Backend không tự kết nối tới dịch vụ này. Không có cơ chế tự chuyển dữ liệu giữa Local và Server. `src/pipeline.py` hỗ trợ backend Local, Docker hoặc Cloud cho luồng `RagIndex` riêng; đây không phải lựa chọn backend của API lập chỉ mục tài liệu người dùng.

## 4. Công nghệ

| Công nghệ | Vai trò trong dự án |
|---|---|
| Python 3.11, FastAPI, Pydantic | Backend và HTTP API |
| React, TypeScript, Vite | Giao diện người dùng |
| SQLite | Tài khoản, phiên đăng nhập, metadata tài liệu, hội thoại và tin nhắn |
| Qdrant | Vector store Local cho API; Client `1.20.0` và Server Docker `1.20.3` dùng cho integration test |
| SentenceTransformers | Embedding; MiniLM là cấu hình mặc định, BGE-M3 có trong danh sách đánh giá |
| LangChain Text Splitters | Hỗ trợ chia văn bản |
| Gemini API | Tạo câu trả lời dựa trên ngữ cảnh |
| Docker Compose, Nginx | Chạy các container và proxy API từ giao diện |

## 5. Cấu trúc thư mục

```text
src/
  api/ auth/ chat/                 # API, xác thực và điều phối hội thoại
  ingestion/ chunking/ embeddings/ # Đọc tài liệu, chia đoạn, tạo vector
  indexing/ retrieval/ vectordb/   # Lập chỉ mục và truy xuất
  prompts/ llm/                    # Ngữ cảnh, Gemini và kiểm tra câu trả lời
  storage/ knowledge/              # Lưu trữ ứng dụng và nội dung hướng dẫn
frontend/src/                      # Giao diện React theo feature
tests/                              # Unit, regression và integration tests
data/                               # Tài liệu và câu hỏi đánh giá có trong repo
knowledge_base/                     # Nội dung hướng dẫn hệ thống
docs/                               # Kiến trúc, nghiên cứu, kiểm thử và báo cáo
scripts/                            # Script kiểm chứng theo tác vụ
config.yaml                         # Cấu hình không chứa bí mật
docker-compose.yml                 # Backend, Frontend và Qdrant Server test
evaluate.py                         # Đánh giá retrieval/embedding
```

## 6. Yêu cầu môi trường

- Windows 10/11, PowerShell và Git.
- Python 3.11 cùng Conda; môi trường dự án có tên `ro-ai-rag`.
- Node.js 22 và npm cho frontend local.
- Docker Desktop dùng Linux containers cho Compose.
- Gemini API key để tạo câu trả lời. Có thể chạy health check mà không có key, nhưng Gemini không hoạt động.
- Model MiniLM đã có trong Hugging Face cache nếu chạy Backend Docker ở chế độ offline.

## 7. Cài đặt và chạy Local

Mở PowerShell:

```powershell
git clone https://github.com/nhivan2405/RO-AI-RAG-assistant.git
Set-Location RO-AI-RAG-assistant
conda env create -f environment.yml
conda run -n ro-ai-rag python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

Trong `.env`, thay `GEMINI_API_KEY` bằng key của bạn và chọn model Gemini khả dụng. `.env.example` chỉ chứa placeholder. Không đặt Gemini key trong biến `VITE_*` vì các biến đó được nhúng vào mã Frontend.

Khởi chạy Backend trong cửa sổ PowerShell thứ nhất:

```powershell
conda run -n ro-ai-rag python -m uvicorn src.api.app:create_app --factory --host 127.0.0.1 --port 8000
```

Khởi chạy Frontend trong cửa sổ thứ hai:

```powershell
Set-Location frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

Frontend local mặc định gọi API tại `http://127.0.0.1:8000`. Đổi `VITE_API_BASE_URL` trong `frontend/.env.local` nếu Backend chạy ở địa chỉ khác. Mở `http://127.0.0.1:5173`.

## 8. Chạy bằng Docker Compose

Tạo `.env` như phần trên. Backend container dùng cache model đã có trên máy chủ; thiết lập đường dẫn trước khi chạy:

```powershell
$env:HF_CACHE_PATH = Join-Path $env:USERPROFILE ".cache\huggingface"
$modelPath = Join-Path $env:HF_CACHE_PATH "hub\models--sentence-transformers--paraphrase-multilingual-MiniLM-L12-v2"
Test-Path $modelPath
docker compose up -d --build
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/api/health
(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:5173).StatusCode
Invoke-RestMethod http://127.0.0.1:5173/api/health
```

`Test-Path` cần trả về `True`. Compose bắt buộc `HF_CACHE_PATH` trỏ đến cache model có sẵn và mount chỉ đọc; container chạy offline, không tải model khi khởi động. Frontend gọi origin `http://localhost:5173`; Nginx chuyển tiếp các đường dẫn `/api/...` tới Backend bên trong mạng Docker. Nếu đổi cổng Frontend, cập nhật `VITE_API_BASE_URL` trong phần `build.args` của Compose rồi build lại Frontend.

| Thành phần | Địa chỉ |
|---|---|
| Giao diện | `http://127.0.0.1:5173` |
| Backend API | `http://127.0.0.1:8000` |
| Swagger | `http://127.0.0.1:8000/docs` |
| Health qua Nginx | `http://127.0.0.1:5173/api/health` |
| Qdrant Server test | `http://127.0.0.1:6335` |

`app_storage/` được bind mount để giữ SQLite, file gốc, BM25 và Qdrant Local của API. Qdrant Server test dùng named volume `qdrant_docker_storage_v120`; volume `qdrant_docker_storage` từ cấu hình cũ không bị mount hoặc xóa. `docker compose down` dừng container và giữ các volume. Không dùng `docker compose down -v` nếu cần giữ volume Qdrant. Compose không tự chuyển dữ liệu Local sang Server.

### Cấu hình Qdrant riêng

API ứng dụng tiếp tục dùng Qdrant Local theo cấu hình trong `src/indexing/service.py` và `src/retrieval/document_retrieval.py`. `vectordb.backend` trong `config.yaml` được dùng bởi luồng `RagIndex` tại `src/pipeline.py`, không bật Qdrant Server cho API. Qdrant Server trong Compose dành cho integration test tách biệt. Với Cloud, chỉ cung cấp HTTPS endpoint và API key trong biến môi trường; không đưa thông tin xác thực lên Git.

### Xử lý sự cố Docker

- Backend chưa healthy: xem `docker compose logs backend`; kiểm tra `.env`, model cache và quyền đọc thư mục cache.
- Frontend lỗi API: xác nhận `docker compose ps`, health Backend và `/api/health` qua cổng Frontend.
- Cổng đã được sử dụng: kiểm tra các cổng `8000`, `5173` và `6335` trong Compose.
- Qdrant test không sẵn sàng: xác nhận container `qdrant` đang chạy và cổng `6335` mở.

## 9. Kiểm thử

Backend regression suite:

```powershell
conda run -n ro-ai-rag python -m unittest discover -s tests -v
```

Frontend:

```powershell
Set-Location frontend
npm test
npm run typecheck
npm run build
```

Chạy integration test với Qdrant Server Docker. Test dùng collection UUID riêng và xóa collection đó khi kết thúc:

```powershell
$env:QDRANT_DOCKER_TEST_URL = "http://127.0.0.1:6335"
conda run -n ro-ai-rag python -m unittest tests.test_qdrant_docker_integration -v
Remove-Item Env:\QDRANT_DOCKER_TEST_URL
```

Qdrant Cloud integration test chỉ chạy khi có endpoint HTTPS được đánh dấu `test`, `staging` hoặc `sandbox` trong hostname và key riêng qua `QDRANT_CLOUD_TEST_URL` cùng `QDRANT_CLOUD_TEST_API_KEY`. Endpoint có nhãn `prod`, `production` hoặc `live`, trùng với biến Qdrant ứng dụng, hay sai định dạng sẽ bị từ chối. Test chỉ tạo và dọn collection có prefix `ro_ai_cloud_test_`; nếu cấu hình không an toàn, test được skip. Không dùng endpoint hoặc key production.

## 10. Đánh giá Retrieval

`evaluate.py` đánh giá embedding/retrieval trên dữ liệu và câu hỏi được chỉ định. Evaluator hỗ trợ Recall@K, Precision@K, MRR, nDCG@K và Hit@K. Mỗi lượt tự sinh `--run-id` duy nhất nếu không truyền mã; kết quả lưu mã này cùng cấu hình để có thể truy nguyên. Khi cần tái lập có chủ đích, truyền cùng run ID và cùng dữ liệu/cấu hình vào một storage/output mới; evaluator không ghi đè artifact cũ.

Ví dụ chỉ đánh giá MiniLM:

```powershell
conda run -n ro-ai-rag python evaluate.py --models sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
```

Nếu không truyền `--run-id`, evaluator tự tạo mã duy nhất và lưu mã đó cùng cấu hình trong kết quả. Để chạy lại có chủ đích, truyền `--run-id` riêng chưa tồn tại; evaluator không ghi đè kết quả cũ.

Benchmark retrieval đo việc tìm đúng đoạn theo ground truth, không đo trực tiếp chất lượng Gemini, citation accuracy hoặc độ chính xác câu trả lời. Kết quả trên bộ demo nhỏ không đại diện cho mọi tài liệu.

## 11. Giới hạn hiện tại

- PDF phải có văn bản trích xuất được; OCR cho bản scan chưa có.
- Chất lượng BM25 với tiếng Việt phụ thuộc cách tách từ và có thể giảm với từ ghép.
- Kiểm tra citation ID có tính xác định; kiểm tra mức độ đúng nghĩa của từng mệnh đề vẫn có giới hạn.
- Gemini phụ thuộc kết nối, quota và khả năng sẵn sàng của nhà cung cấp.
- API ứng dụng dùng Qdrant Local; adapter và integration test Docker/Cloud không đồng nghĩa dữ liệu ứng dụng đã được chuyển sang các backend đó.
- Bộ đánh giá hiện có còn hạn chế về quy mô và độ bao phủ.

## 12. Tài liệu dự án

- [Sơ đồ và luồng kiến trúc](docs/architecture.md)
- [Đặc tả API](docs/api-contract.md)
- [So sánh công nghệ](docs/research/technology_comparison.md)
- [Đánh giá embedding](docs/research/embedding_evaluation_v2.md)
- [Đánh giá retrieval baseline](docs/research/retrieval_evaluation_baseline.md)
- [Đánh giá so sánh Task 11](docs/research/task11_comparative_evaluation.md)
- [Kiểm chứng phát hành cuối](docs/testing/final-release-verification.md)
- [Kiểm chứng pipeline Task 10](docs/testing/task10-final-verification.md)

## 13. Hướng phát triển

Mở rộng tập đánh giá bằng tài liệu và câu hỏi có nhãn; cải thiện truy xuất với câu hỏi nhiều điều kiện; đánh giá độ chính xác phép tính, citation và tóm tắt trên dữ liệu đa dạng; nghiên cứu OCR và neural reranking. Các hướng này chỉ được xem là hoàn thành sau khi triển khai và kiểm chứng riêng.

<div align="center">
  <p>Đồ án IT Project - HCMUTE</p>
</div>
