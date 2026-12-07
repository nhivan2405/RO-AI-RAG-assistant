# Báo cáo kiểm chứng phát hành cuối

Ngày kiểm tra: 07/12/2026

## 1. Mục tiêu

Kiểm tra trạng thái frontend, backend, API, Docker Compose và các regression suite trước phát hành. Không thay đổi logic ứng dụng, không tải tài liệu lên, không lập chỉ mục lại và không gọi Gemini.

## 2. Môi trường

- Workspace: repository root.
- Backend: Conda environment `ro-ai-rag`, Python 3.11.18.
- Frontend: npm scripts trong `frontend/package.json`; dependencies sẵn có.
- Backend/frontend hiện phản hồi tại `127.0.0.1:8000` và `127.0.0.1:5173`.
- `AI_USAGE.md` không tồn tại.

## 3. Kiểm tra giao diện

| Chức năng/phạm vi | Kết quả | Bằng chứng và giới hạn |
|---|---|---|
| Màn đăng nhập | Đạt kiểm tra hiển thị | Mở được `/login`; có email, mật khẩu, nút đăng nhập và liên kết đăng ký. |
| Màn đăng ký | Đạt kiểm tra hiển thị | Mở được `/register`; form và liên kết đăng nhập hiển thị. Không gửi form để tránh tạo tài khoản trong dữ liệu đang dùng. |
| Responsive | Đạt ở hai viewport đã xem | Không tràn ngang tại 1096×828 và 390×844; DOM không rộng hơn viewport. |
| Console | Không thấy lỗi/cảnh báo ở hai trang auth | Kiểm tra console của phiên browser hiện tại. |
| Giao diện sau đăng nhập và các thao tác tài liệu/chat | Chưa xác minh trực tiếp bằng browser | Không đăng nhập hoặc tạo dữ liệu thử trong storage đang chạy. Component và workflow có regression test bên dưới. |
| Trạng thái loading, hủy, citation, Markdown/toán, điều hướng nguồn, tùy chọn | Chưa kiểm tra thủ công end-to-end | Có các test frontend liên quan; không có cấu hình Playwright/E2E trong package hiện tại. |

## 4. Backend regression

Lệnh đã chạy:

```powershell
conda run -n ro-ai-rag python -m unittest discover -s tests -v
```

Kết quả thực tế: `Ran 298 tests`; `FAILED (errors=1, skipped=1)`. Tương ứng 296 test thành công, 1 lỗi, 1 skip.

- Lỗi: `test_indexes_searches_and_persists_in_isolated_collection` trong `tests/test_qdrant_cloud_integration.py`. Kết nối Cloud không qua bước readiness/kiểm tra tương thích và client ném `RuntimeError: Qdrant Cloud server is unavailable or incompatible`. Do xử lý lỗi có chủ đích che chi tiết SDK, chưa đủ bằng chứng để phân biệt endpoint không truy cập được hay version không tương thích.
- Skip: `test_indexes_searches_and_persists` trong `tests/test_qdrant_docker_integration.py`; thiếu `QDRANT_DOCKER_TEST_URL`.
- Các test auth, document API/indexing, chat, citation, retrieval, grounded calculation và summary chạy trong suite; kết quả tổng không đạt do lỗi Cloud nói trên.

## 5. Frontend

| Lệnh | Kết quả |
|---|---|
| `npm test` | Đạt: 20 test files, 56 tests. |
| `npm run typecheck` | Đạt: `tsc -b --pretty false`, exit code 0. |
| `npm run build` | Đạt: TypeScript build và Vite production build; 340 modules transformed. |

## 6. Docker và API smoke test

- `docker compose config --quiet`: đạt.
- `docker compose ps`: `backend` running/healthy; `frontend` running; `qdrant` running.
- `GET http://127.0.0.1:8000/api/health`: HTTP 200.
- `GET http://127.0.0.1:5173/`: HTTP 200.
- Qua proxy frontend, `GET http://127.0.0.1:5173/api/health`: HTTP 200.
- Qua proxy frontend, `GET http://127.0.0.1:5173/api/conversations` không có bearer token: HTTP 401, phù hợp với endpoint cần xác thực.
- Không thực hiện đăng ký/đăng nhập, upload, index, retrieval hoặc chat với Gemini trên dữ liệu runtime. Các luồng này được kiểm tra bằng test tự động/môi trường test, không phải kiểm thử live UI.

## 7. Lỗi và cách xử lý

Không xác nhận được lỗi giao diện qua kiểm tra browser; vì vậy không sửa code ứng dụng. Lỗi duy nhất của backend suite nằm ở integration với Qdrant Cloud bên ngoài. Không thay đổi cấu hình hay lặp lại benchmark để né lỗi này.

## 8. Giới hạn và mục chưa xác minh

- Qdrant Cloud integration chưa đạt; Docker integration test bị skip do thiếu URL test.
- Chưa thực hiện các thao tác UI cần tài khoản và ghi dữ liệu (đăng ký, upload, chat); chưa kiểm thử cancellation và các trạng thái nội bộ qua browser.
- Không chạy live Gemini.
- Đã kiểm tra ignore rules: `.env`, `frontend/.env.local`, `app_storage/`, `*.db` và `frontend/dist/` được loại khỏi Git. Không có file nào được stage trong lượt này.
- Working tree đã có nhiều thay đổi trước task này. Có 88 file tracked đang modified và 3 file untracked trước khi tạo báo cáo; gồm thay đổi frontend/backend cùng `chunking_output.txt`, tài liệu Task 11 và `frontend/.dockerignore`. Các thay đổi đó được giữ nguyên, không đưa vào commit.

## 9. Git

- Branch: `main`.
- HEAD khi kiểm tra: `a9414151d4adf2bb5451d2a81296d490fbf3b457`.
- Không tạo commit và không push vì backend regression suite chưa đạt; các thay đổi tồn tại từ trước cũng không thể gộp an toàn vào commit riêng của task xác minh.
- Remote: `origin` trỏ tới repository GitHub của dự án. Không có SHA mới hoặc push URL vì không phát hành commit.

## 10. Kết luận

Frontend tests, typecheck, build, kiểm tra auth screen ở hai kích thước, Docker Compose config và các API health/proxy smoke test đều đạt trong phạm vi đã chạy. Backend suite **chưa đạt** do Qdrant Cloud integration lỗi và một Docker integration test bị skip. Bản hiện tại chưa đủ điều kiện xác nhận phát hành cuối hoặc push; cần khắc phục/kiểm chứng môi trường Qdrant Cloud rồi chạy lại backend suite. Không thể kết luận production readiness từ các smoke test này.

## Bổ sung kiểm chứng ngày 07/12/2026

Phần này ghi kết quả của lượt kiểm tra mới và thay thế kết luận kiểm thử trong snapshot cũ phía trên. Nội dung snapshot cũ được giữ lại để bảo toàn lịch sử.

### Phạm vi và thay đổi

- Đã đối chiếu `config.yaml`, `.env.example`, `docker-compose.yml`, Dockerfile, API initialization, indexing, retrieval, `src/pipeline.py`, Qdrant client/vector store, tests và tài liệu kiến trúc.
- API ứng dụng tạo Qdrant Local trong `src/indexing/service.py` và `src/retrieval/document_retrieval.py`, dùng `app_storage/qdrant_storage`. Qdrant Server trong Compose là service test độc lập; `src/pipeline.py` là luồng `RagIndex` riêng có adapter Local/Docker/Cloud.
- Sửa `PersistentVectorStore` để đóng client khi kiểm tra collection thất bại; thêm regression test.
- Docker/Cloud integration tests giờ luôn dọn collection UUID của test và đóng client khi assertion hoặc cleanup thất bại. Cloud test chỉ nhận `QDRANT_CLOUD_TEST_URL` và `QDRANT_CLOUD_TEST_API_KEY`, không tự dùng credential Qdrant chung.
- Qdrant Server chỉ publish cổng trên `127.0.0.1`. Frontend Dockerfile dùng cùng origin `http://localhost:5173`, khớp build arg trong Compose; Nginx proxy `/api/` đến Backend.
- Viết lại README bằng tiếng Việt; kiểm tra 8 liên kết nội bộ, không có liên kết thiếu. `.env.example` chỉ chứa placeholder và ghi rõ biến dùng cho integration test.

### Backend và Qdrant

Interpreter: Conda environment `ro-ai-rag`, Python 3.11.18.

Full suite chạy với Docker integration thật và Cloud integration được cô lập bằng biến test riêng:

```powershell
$env:QDRANT_DOCKER_TEST_URL = "http://127.0.0.1:6335"
$env:QDRANT_CLOUD_TEST_URL = ""
$env:QDRANT_CLOUD_TEST_API_KEY = ""
conda run -n ro-ai-rag python -m unittest discover -s tests -v
```

Kết quả: `Ran 299 tests`; `OK (skipped=1)`. Có 298 test đạt và một Cloud integration test skip do không cấu hình credential test riêng. Test Docker được chạy trong suite.

Lệnh integration Docker riêng:

```powershell
$env:QDRANT_DOCKER_TEST_URL = "http://127.0.0.1:6335"
conda run -n ro-ai-rag python -m unittest tests.test_qdrant_docker_integration -v
```

Kết quả: `Ran 1 test`; `OK`. Đã kết nối Server, tạo collection UUID, upsert, truy vấn, kiểm tra filter `user_id`/`document_id`, mở lại collection, xác nhận từ chối sai dimension và dọn collection test. Qdrant Client `1.20.0` phát cảnh báo với Server `1.12.5` do độ lệch minor version; các thao tác trên vẫn thành công. Cảnh báo chưa được che hoặc tự ý đổi phiên bản.

Cloud integration đã được thử một lần trước khi tách riêng biến test và thất bại ở readiness với `ResponseHandlingException`; test không đi đến bước tạo collection. Công cụ duyệt quyền chặn việc gọi lại endpoint Cloud đã được nạp từ `.env`; vì vậy trạng thái Cloud là **chưa xác minh**, không phải PASS. Sau khi đổi sang biến `QDRANT_CLOUD_TEST_*`, suite mặc định skip Cloud nếu không cấu hình đích test riêng.

### Frontend và Docker

| Kiểm tra | Kết quả thực tế |
|---|---|
| `npm test` | Đạt: 20 test files, 56 tests |
| `npm run typecheck` | Đạt, exit code 0 |
| `npm run build` | Đạt, Vite chuyển đổi 340 modules |
| `docker compose build backend frontend` | Đạt |
| `docker compose config --quiet` | Đạt |
| Qdrant `/healthz` | HTTP 200 |
| Backend `/api/health` | HTTP 200 |
| Frontend `/` | HTTP 200 |
| Frontend `/api/health` qua Nginx | HTTP 200 |
| Frontend `/api/conversations` không token | HTTP 401, phù hợp endpoint cần xác thực |

Trong browser, trang đăng nhập hiển thị bình thường; điều hướng cùng origin đến `/api/health` trả JSON `status: ok`, `vector_backend: local`; browser console có 0 lỗi. Không gửi form đăng nhập/đăng ký, upload hoặc chat nên chưa kiểm chứng thao tác xác thực và dữ liệu end-to-end bằng tài khoản thật.

Đã build lại Backend và Frontend rồi tái tạo hai container; Backend healthy. Qdrant test được tái tạo riêng với các cổng loopback. SQLite, originals, BM25 và Qdrant Local vẫn nằm trên bind mount `app_storage`; named volume Qdrant Server được giữ nguyên. Không reindex hoặc gọi Gemini.

### Git, dữ liệu và giới hạn

- Branch `main`, HEAD `94099f0`; không stage, commit hoặc push.
- Các thay đổi có chủ đích: `.env.example`, `README.md`, `docker-compose.yml`, `frontend/Dockerfile`, `src/vectordb/vector_store.py`, `tests/test_qdrant_cloud_integration.py`, `tests/test_qdrant_cloud_test_config.py`, `tests/test_qdrant_docker_integration.py`, `tests/test_vector_store.py`.
- `chunking_output.txt` là untracked từ trước và được giữ nguyên. `.env`, `app_storage/`, Qdrant storage, logs, model cache và build outputs không được đưa vào thay đổi.
- `git diff --check` đạt. `AI_USAGE.md` không tồn tại.
- Còn giới hạn: Cloud chưa được xác minh; có cảnh báo lệch phiên bản Qdrant; browser chưa thực hiện workflow ghi dữ liệu/authenticated chat; không chạy live Gemini. Kết quả này không khẳng định production readiness.

## Cập nhật Qdrant Local và kiểm thử phát hành ngày 07/12/2026

Phần này thay thế các nhận định về phiên bản Qdrant và trạng thái kiểm thử trong snapshot cũ; các kết quả cũ được giữ để tham khảo lịch sử.

### Nguyên nhân và thay đổi

- Bản sao an toàn của `app_storage/qdrant_storage` mở được bằng `qdrant-client 1.20.0` với `rag_app_minilm_v1` có 355 điểm và `rag_system_knowledge_v1` có 6 điểm, đều 384 chiều. Mở cùng định dạng bằng client `1.12.1` phát sinh 13 lỗi Pydantic trong lúc đọc metadata collection. Đây là bằng chứng storage Local đã được ghi theo format client mới hơn, không phải lỗi khởi tạo `CreateCollection`.
- Pin `qdrant-client==1.20.0`; Docker Qdrant Server dùng `qdrant/qdrant:v1.20.3`. Cặp 1.20 được kiểm chứng qua Docker integration test. API vẫn dùng Qdrant Local, không chuyển backend.
- Qdrant Server dùng volume riêng `qdrant_docker_storage_v120`; volume cũ `ro-ai-rag-assistant_qdrant_docker_storage` vẫn tồn tại và không được gắn hoặc xóa. Qdrant Local, SQLite, originals và BM25 không bị di chuyển hay reindex.
- `PersistentVectorStore` đóng client khi mọi lỗi khởi tạo sau khi client được tạo, đồng thời giữ nguyên exception ban đầu. Chat API trả lỗi 503 tổng quát kèm request ID cho lỗi schema dependency, không gửi chi tiết Pydantic tới người dùng.

### Kết quả kiểm thử mới

Backend chạy trong Conda environment `ro-ai-rag` (Python 3.11.18). Lệnh đầy đủ đã chạy:

```powershell
$env:QDRANT_DOCKER_TEST_URL = "http://127.0.0.1:6335"
$env:QDRANT_LOCAL_COMPAT_SOURCE = "app_storage/qdrant_storage"
$env:QDRANT_CLOUD_TEST_URL = ""
$env:QDRANT_CLOUD_TEST_API_KEY = ""
conda run -n ro-ai-rag python -m unittest discover -s tests -v
```

Kết quả thực tế: `Ran 313 tests`; `OK (skipped=2)`. Hai Cloud test được skip vì không có endpoint/key test riêng. Chạy riêng Docker và Local-copy integration sau đó: `Ran 2 tests`; `OK`. Docker integration tạo collection test duy nhất, xác minh upsert, truy vấn, filter user/document, persistence, vector dimension và cleanup.

Frontend: `npm test` đạt 56 tests trên 20 files; `npm run typecheck` đạt; `npm run build` đạt. `docker compose config --quiet` đạt; `docker compose up -d --build` hoàn tất, Backend healthy. Frontend trả HTTP 200; `/api/health` qua proxy trả `status=ok` và `vector_backend=local`; Qdrant Server Docker là 1.20.3.

API chat đã được gọi với xác thực tổng hợp chỉ trong bản sao tạm của `app_storage`, dùng document đã index và generator mock (không gọi Gemini). Hybrid retrieval trả HTTP 200, 5 chunk và 1 citation thuộc đúng document đã chọn. Smoke này xác minh auth/scope/retrieval/citation mapping, không xác minh chất lượng Gemini. Một lần thử echo nguyên excerpt bị claim validator advisory từ chối với `confirmed_mismatch`; validator không bị nới lỏng.

### Bất biến dữ liệu và giới hạn

- Sau kiểm thử, Local Qdrant vẫn có 355 và 6 điểm ở hai collection, vector dimension 384; SQLite vẫn có 12 document row. Qdrant Server không còn collection test. Các giá trị Local khớp snapshot trước build.
- `git diff --check` đạt; `chunking_output.txt` được giữ nguyên. `.env`, dữ liệu người dùng, database, logs, cache và build output không được đưa vào commit.
- Cloud chưa được kiểm chứng do thiếu credential riêng; Gemini live chưa được gọi. Chat được kiểm tra bằng mock trên bản sao cô lập, không phải tài khoản UI thật. Vì vậy không tuyên bố Cloud, chất lượng sinh câu trả lời live hay production readiness đã được xác nhận.
