<div align="center">
  <img src="assets/fie-hcmute-logo.png" alt="Logo khoa FIE HCMUTE" width="150">
  <h1>Rô AI - Trợ lý tra cứu tài liệu học tập</h1>
  <p>Ứng dụng hỏi đáp trên tài liệu cá nhân, có trích dẫn nguồn.</p>
</div>

1. Giới thiệu

Rô AI là ứng dụng hỗ trợ sinh viên và giảng viên tra cứu thông tin từ tài liệu học tập cá nhân. Người dùng có thể tải tài liệu lên, đặt câu hỏi bằng ngôn ngữ tự nhiên và nhận câu trả lời dựa trên nội dung tài liệu, kèm trích dẫn để kiểm tra lại nguồn thông tin.

Dự án ứng dụng Retrieval-Augmented Generation (RAG), kết hợp giữa truy xuất thông tin và mô hình ngôn ngữ lớn (LLM). Thay vì chỉ dựa vào kiến thức có sẵn của mô hình, Rô AI tìm kiếm những đoạn nội dung liên quan trong tài liệu trước khi tạo câu trả lời.

Nếu tài liệu không cung cấp đủ bằng chứng, hệ thống có thể thông báo thiếu thông tin hoặc từ chối trả lời phần không được hỗ trợ.

Mục tiêu của dự án:

Giúp người học tra cứu tài liệu nhanh chóng và thuận tiện.

Cung cấp câu trả lời có căn cứ từ tài liệu được tải lên.

Hỗ trợ tóm tắt, giải thích nội dung và tạo câu hỏi trắc nghiệm.

Hạn chế tình trạng trả lời sai lệch so với nguồn tài liệu.

Rô AI hiện được phát triển và kiểm thử trong môi trường đồ án, chưa được thiết kế hoặc kiểm chứng như một dịch vụ công khai dành cho nhiều người dùng.

2. Luồng hoạt động của hệ thống

Rô AI sử dụng quy trình RAG gồm hai luồng chính: xử lý tài liệu và truy xuất thông tin để trả lời câu hỏi.

2.1. Sơ đồ tổng quan

flowchart TD
    U[Người dùng tải tài liệu] --> A[FastAPI: xác thực và kiểm tra quyền]
    A --> S[Lưu file gốc và metadata]
    S --> I[Ingestion: trích xuất văn bản]
    I --> C[Chunking: chia tài liệu thành đoạn]
    C --> E[Embedding: tạo vector]
    E --> Q[(Qdrant Local)]
    C --> B[(BM25: chỉ mục từ khóa)]

    QU[Người dùng đặt câu hỏi] --> R[ChatService: kiểm tra phạm vi tài liệu]
    R --> D[Retrieval: Dense hoặc Hybrid]
    Q --> D
    B --> D
    D --> X[Context Builder: chọn bằng chứng]
    X --> G[Gemini: tạo câu trả lời]
    G --> V[Validation: kiểm tra citation và dữ kiện]
    V --> O[Trả lời kèm trích dẫn hoặc thông báo thiếu bằng chứng]

2.2. Các bước xử lý

Xác thực người dùng: Người dùng đăng ký hoặc đăng nhập. Backend lấy user_id từ phiên xác thực để quản lý quyền truy cập.

Tiếp nhận tài liệu: File được lưu trữ cùng metadata. Upload và lập chỉ mục là hai thao tác riêng biệt.

Xử lý tài liệu: Hệ thống trích xuất văn bản, chia thành các đoạn nhỏ (Chunking), tạo vector (Embedding) và xây dựng chỉ mục tìm kiếm.

Truy xuất thông tin: Khi người dùng đặt câu hỏi, hệ thống tìm kiếm trong những tài liệu được chọn và thuộc tài khoản hiện tại.

Xây dựng ngữ cảnh: Context Builder lựa chọn các đoạn liên quan, giữ metadata và ánh xạ citation với nguồn tương ứng.

Sinh câu trả lời: Gemini tạo nội dung dựa trên ngữ cảnh được cung cấp.

Kiểm tra và phản hồi: Validation kiểm tra ID trích dẫn và một số dữ kiện có thể xác định trước khi trả kết quả.

3. Kiến trúc hệ thống

Backend được tổ chức theo các module có trách nhiệm riêng biệt. ChatService đóng vai trò điều phối các thành phần trong quá trình xử lý câu hỏi.

3.1. Các thành phần Backend

Module

Chức năng

src/api/

Khai báo API bằng FastAPI, schema và dependency.

src/auth/

Quản lý tài khoản, phiên đăng nhập và xác thực.

src/chat/

Điều phối hội thoại, xử lý intent, tóm tắt, giải thích, quiz và tính toán.

src/ingestion/

Đọc và trích xuất nội dung từ tài liệu.

src/chunking/

Chia tài liệu thành các đoạn văn bản.

src/embeddings/

Tạo vector bằng SentenceTransformers.

src/indexing/

Điều phối quy trình lập chỉ mục tài liệu.

src/vectordb/

Lưu trữ và truy vấn vector bằng Qdrant.

src/retrieval/

Thực hiện Dense Search, BM25, Hybrid Search và truy xuất nâng cao.

src/prompts/

Xây dựng ngữ cảnh và prompt cho mô hình ngôn ngữ.

src/llm/

Tích hợp Gemini, xử lý citation và kiểm tra claim.

src/storage/

Quản lý SQLite, metadata và file gốc.

3.2. Frontend

Frontend được xây dựng bằng React và TypeScript, tổ chức theo từng nhóm chức năng nhằm dễ bảo trì và mở rộng.

Các nhóm chức năng chính:

auth: Đăng ký và đăng nhập.

chat: Giao diện hỏi đáp.

documents: Quản lý tài liệu.

conversations: Quản lý hội thoại.

citations: Hiển thị nguồn trích dẫn.

preferences: Quản lý tùy chọn người dùng.

mascot: Thành phần trợ lý Rô AI.

3.3. Cấu trúc thư mục

RO-AI-RAG-assistant/
│
├── src/
│   ├── api/
│   ├── auth/
│   ├── chat/
│   ├── ingestion/
│   ├── chunking/
│   ├── embeddings/
│   ├── indexing/
│   ├── vectordb/
│   ├── retrieval/
│   ├── prompts/
│   ├── llm/
│   ├── storage/
│   └── knowledge/
│
├── frontend/
│   └── src/
│       ├── app/
│       ├── layouts/
│       ├── pages/
│       ├── shared/
│       └── features/
│
├── tests/
├── knowledge_base/
├── docs/
├── assets/
│
├── config.yaml
├── environment.yml
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── evaluate.py
└── README.md

4. Chức năng hiện có

4.1. Quản lý tài khoản và tài liệu

Đăng ký, đăng nhập và đăng xuất.

Quản lý tài liệu và hội thoại theo tài khoản.

Tải lên các định dạng TXT, MD, DOCX và PDF có thể trích xuất văn bản.

Kiểm tra giới hạn file và phát hiện nội dung tài liệu trùng trong cùng tài khoản.

Lưu trữ file gốc và metadata.

Lập chỉ mục tài liệu theo yêu cầu.

4.2. Tìm kiếm và truy xuất thông tin

Dense Search: Tìm kiếm dựa trên độ tương đồng ngữ nghĩa của vector.

BM25: Tìm kiếm và xếp hạng theo từ khóa.

Hybrid Search: Kết hợp Dense Search và BM25 bằng Reciprocal Rank Fusion (RRF).

Hỗ trợ mở rộng truy vấn trong một số trường hợp.

Có cơ chế Dense Search dự phòng khi tài liệu chưa có chỉ mục BM25 đầy đủ.

4.3. Hỏi đáp và hỗ trợ học tập

Hỏi đáp dựa trên nội dung tài liệu đã chọn.

Trả lời kèm trích dẫn nguồn.

Tiếp tục hội thoại theo ngữ cảnh.

Giải thích nội dung tài liệu.

Tóm tắt tài liệu với giới hạn tài nguyên.

Tạo câu hỏi trắc nghiệm (Quiz).

Hỗ trợ tính toán số học an toàn và một số phép tính dựa trên dữ liệu trong tài liệu.

4.4. Giao diện người dùng

Hiển thị nội dung Markdown và citation.

Hỗ trợ hiển thị các công thức phổ biến.

Thể hiện trạng thái tạo câu trả lời.

Cho phép hủy thao tác đang thực hiện.

5. Công nghệ sử dụng

Công nghệ

Vai trò

Python 3.11

Ngôn ngữ phát triển Backend.

FastAPI

Xây dựng API và xử lý yêu cầu.

Pydantic

Kiểm tra và quản lý dữ liệu đầu vào, đầu ra.

React

Xây dựng giao diện người dùng.

TypeScript

Kiểm tra kiểu dữ liệu Frontend.

Vite

Công cụ phát triển và build Frontend.

SentenceTransformers

Tạo embedding cho văn bản.

MiniLM

Mô hình embedding mặc định.

BGE-M3

Mô hình embedding được hỗ trợ.

Qdrant

Lưu trữ và truy xuất vector.

SQLite

Lưu tài khoản, metadata, hội thoại và dữ liệu liên quan.

LangChain Text Splitters

Hỗ trợ chia văn bản thành các đoạn.

Gemini API

Sinh câu trả lời dựa trên ngữ cảnh truy xuất.

Docker Compose

Khởi chạy các thành phần ứng dụng.

Nginx

Chuyển tiếp request giữa Frontend và Backend.

6. Hướng dẫn chạy bằng Docker Compose

6.1. Yêu cầu môi trường

Cần chuẩn bị:

Windows 10/11.

Docker Desktop đang chạy ở chế độ Linux Containers.

Git.

Gemini API Key.

Hugging Face cache đã có mô hình embedding mặc định.

6.2. Clone dự án

Mở PowerShell và chạy:

git clone https://github.com/nhivan2405/RO-AI-RAG-assistant.git

cd RO-AI-RAG-assistant

6.3. Cấu hình môi trường

Tạo file .env từ file mẫu:

Copy-Item .env.example .env

Mở file .env:

notepad .env

Cập nhật các giá trị cần thiết:

GEMINI_API_KEY=YOUR_API_KEY_HERE
GEMINI_MODEL=YOUR_AVAILABLE_MODEL

Thay YOUR_API_KEY_HERE bằng Gemini API Key của bạn và chọn model Gemini được cấp quyền.

Lưu ý:

.env.example chỉ chứa cấu hình mẫu.

Không chia sẻ API Key và không đưa file .env lên GitHub.

Nếu chưa có API Key hợp lệ, ứng dụng vẫn có thể khởi động và kiểm tra health endpoint, nhưng chức năng tạo câu trả lời bằng Gemini không hoạt động.

6.4. Chuẩn bị Embedding Model

Backend Docker chạy ở chế độ offline đối với embedding và sử dụng model cache được mount từ máy chủ.

Thiết lập đường dẫn Hugging Face cache trong PowerShell:

$env:HF_CACHE_PATH = Join-Path $env:USERPROFILE ".cache\huggingface"

Kiểm tra thư mục model:

$modelPath = Join-Path $env:HF_CACHE_PATH "hub\models--sentence-transformers--paraphrase-multilingual-MiniLM-L12-v2"

Test-Path $modelPath

Nếu kết quả là False, cần chuẩn bị model cache trước khi chạy Docker. Container không tự tải model khi đang chạy ở chế độ offline.

Nếu model được lưu ở vị trí khác, hãy cập nhật HF_CACHE_PATH tương ứng.

6.5. Khởi chạy ứng dụng

Sau khi hoàn tất cấu hình:

docker compose up -d --build

Kiểm tra trạng thái container:

docker compose ps

Kiểm tra Backend:

Invoke-RestMethod http://127.0.0.1:8000/api/health

Kiểm tra Frontend:

(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:5173).StatusCode

6.6. Truy cập ứng dụng

Thành phần

Địa chỉ

Rô AI – Frontend

http://127.0.0.1:5173

Backend API

http://127.0.0.1:8000

Swagger API

http://127.0.0.1:8000/docs

Health Check

http://127.0.0.1:8000/api/health

6.7. Dừng ứng dụng

docker compose down

Lệnh trên dừng các container nhưng không chủ động xóa named volumes.

7. Hướng dẫn chạy môi trường phát triển Local

7.1. Yêu cầu

Python 3.11.

Conda.

Node.js và npm.

Gemini API Key.

7.2. Cài đặt Backend

Tại thư mục gốc dự án, tạo môi trường Conda:

conda env create -f environment.yml

Cài đặt dependencies:

conda run -n ro-ai-rag python -m pip install -r requirements.txt

Kiểm tra dependencies:

conda run -n ro-ai-rag python -m pip check

Tạo file cấu hình môi trường:

Copy-Item .env.example .env

Cập nhật Gemini API Key và model trong .env.

7.3. Khởi chạy Backend

Mở một cửa sổ PowerShell tại thư mục gốc dự án:

conda run -n ro-ai-rag python -m uvicorn src.api.app:create_app --factory --host 127.0.0.1 --port 8000

Backend sẽ hoạt động tại:

http://127.0.0.1:8000

7.4. Cài đặt và khởi chạy Frontend

Mở cửa sổ PowerShell khác:

Set-Location frontend

Tạo file cấu hình:

Copy-Item .env.example .env.local

Cài đặt dependencies:

npm ci

Khởi chạy ứng dụng:

npm run dev

Frontend mặc định sử dụng API tại:

http://127.0.0.1:8000

Địa chỉ API có thể được cấu hình thông qua biến VITE_API_BASE_URL trong frontend/.env.local.

Lưu ý bảo mật: Không đặt Gemini API Key trong các biến có tiền tố VITE_ vì những biến này được đưa vào môi trường trình duyệt.

8. Kiểm thử và đánh giá

8.1. Kiểm thử Backend

Dự án sử dụng unittest để kiểm thử Backend.

Chạy toàn bộ test:

conda run -n ro-ai-rag python -m unittest discover -s tests -v

8.2. Kiểm thử Frontend

Tại thư mục frontend/:

npm test

Kiểm tra TypeScript:

npm run typecheck

Build ứng dụng:

npm run build

8.3. Đánh giá Retrieval

Dự án có script evaluate.py để đánh giá chất lượng truy xuất trên bộ dữ liệu gồm tài liệu, câu hỏi và nhãn ground truth.

Các chỉ số hỗ trợ:

Recall@K

Precision@K

Mean Reciprocal Rank (MRR)

Normalized Discounted Cumulative Gain (nDCG@K)

Hit@K

Ví dụ chạy đánh giá:

conda run -n ro-ai-rag python evaluate.py --run-id local-check-001

Nên sử dụng một run-id mới để tránh ghi đè kết quả đánh giá trước đó.

Lưu ý: Benchmark Retrieval đánh giá khả năng tìm kiếm và truy xuất tài liệu, không trực tiếp đo độ chính xác của câu trả lời do Gemini tạo ra. Các integration test Qdrant Docker/Cloud chỉ chạy khi được cấu hình endpoint tương ứng; phần lớn regression test sử dụng fixture và mock.

9. Giới hạn và hướng phát triển

Một số giới hạn hiện tại của Rô AI:

PDF scan và hình ảnh chưa hỗ trợ OCR; PDF cần có lớp văn bản trích xuất được.

BM25 chưa xử lý đầy đủ đặc điểm từ ghép tiếng Việt.

Chưa triển khai Neural Reranking.

Kiểm tra citation ID được thực hiện nghiêm ngặt, nhưng kiểm tra ngữ nghĩa vẫn có giới hạn và chưa thay thế được đánh giá thủ công.

Chất lượng câu trả lời phụ thuộc vào model Gemini, kết nối mạng và quota API.

Bộ dữ liệu benchmark hiện còn nhỏ, chưa đủ để kết luận tổng quát về citation accuracy, groundedness, calculation accuracy và độ ổn định dài hạn.

Hệ thống hiện sử dụng Qdrant Local để lưu trữ và truy xuất vector.

Hướng phát triển tiếp theo:

Mở rộng bộ dữ liệu đánh giá và câu hỏi ground truth.

Cải thiện khả năng truy xuất thông tin, đặc biệt với các câu hỏi nhiều điều kiện.

Đánh giá sâu hơn độ chính xác và mức độ bám sát tài liệu của câu trả lời.

Nghiên cứu tích hợp OCR cho tài liệu scan.

Nghiên cứu Neural Reranking để cải thiện thứ hạng kết quả truy xuất.

Hoàn thiện khả năng triển khai với các môi trường lưu trữ vector khác.

10. Tài liệu liên quan

Các tài liệu kỹ thuật và kết quả nghiên cứu của dự án:

Tài liệu

Nội dung

Sơ đồ kiến trúc và luồng RAG

Mô tả kiến trúc và quy trình xử lý của hệ thống.

API Contract

Đặc tả giao tiếp API.

Task 11 – Comparative Evaluation

Báo cáo đánh giá thực nghiệm.

Embedding Evaluation V2

Đánh giá mô hình Embedding.

Retrieval Baseline Evaluation

Kết quả đánh giá Retrieval baseline.

Task 10 – Final Verification

Kết quả xác minh pipeline.

<div align="center">

Rô AI – Trợ lý học tập thông minh từ tài liệu cá nhân

Developed as an IT Project at HCMUTE.

</div>