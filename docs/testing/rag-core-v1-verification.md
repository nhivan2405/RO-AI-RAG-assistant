# RAG Core V1 Verification

Ngày kiểm tra: 2026-11-16. Môi trường: Windows PowerShell, Conda `ro-ai-rag`, Python 3.11.18.

## Root causes and service status

- Docker CLI 29.5.3 và Compose 5.1.4 có mặt, nhưng Docker Desktop Linux engine pipe `//./pipe/dockerDesktopLinuxEngine` không tồn tại.
- Service `com.docker.service` ở trạng thái `Stopped`; Windows từ chối `Start-Service` với lỗi không mở được service.
- Không có container Qdrant hoạt động, vì vậy `http://localhost:6335/healthz` từ chối kết nối và Docker integration test báo `WinError 10061`.
- Compose hợp lệ: Qdrant `v1.12.5` map HTTP `6335:6333`, gRPC `6336:6334`, và dùng named volume `ro-ai-rag-assistant_qdrant_docker_storage`.
- Không đổi port, container, volume, collection, Local storage, Cloud configuration hoặc application code.

## Dependencies verified

- `pytest` 9.2.0, `qdrant-client` 1.20.0, `pypdf` 6.21.4, `python-docx` 1.2.0 và `sentence-transformers` 5.7.0.

## Files changed

- `docs/testing/rag-core-v1-verification.md`.

Không có code hoặc test nào cần sửa: lỗi tái hiện được là Docker daemon không sẵn sàng, không phải lỗi RAG Core.

## Commands and results

```powershell
& C:\Users\Lenovo\anaconda3\envs\ro-ai-rag\python.exe -m pytest tests/test_qdrant_connection.py tests/test_vector_store.py tests/test_config.py -q
# 21 passed in 3.56s

$env:QDRANT_DOCKER_TEST_URL = 'http://localhost:6335'
& C:\Users\Lenovo\anaconda3\envs\ro-ai-rag\python.exe -m pytest tests/test_qdrant_docker_integration.py -q
# 1 failed, 1 warning in 8.22s: RuntimeError: Qdrant Docker server is unavailable

& C:\Users\Lenovo\anaconda3\envs\ro-ai-rag\python.exe -m pytest -q
# 82 passed, 1 skipped, 4 subtests passed in 27.16s
```

`docker compose config` passed. Full-suite skip là Docker live test vì `QDRANT_DOCKER_TEST_URL` không được đặt; đây là skip được thiết kế, không che failure đã tái hiện khi endpoint được bật.

## Remaining blocker and academic evidence

- Blocker: Docker Desktop/engine cần được chủ máy khởi động hoặc sửa quyền service; sau đó chạy `docker compose up -d`, chờ `http://localhost:6335/healthz`, đặt `QDRANT_DOCKER_TEST_URL=http://localhost:6335`, rồi chạy Docker integration test lại.
- Bằng chứng phù hợp báo cáo Phase 3: 82 test tự động PASS, gồm ingestion TXT/DOCX/PDF, chunking, embedding mock/compatibility, Qdrant Local, Dense Retrieval, pipeline, Context Builder, Gemini mock, logging và Qdrant connection tests. Kết quả này không chứng minh live Gemini hay Docker server end-to-end.

## Baseline verification update: 2026-12-01

- Baseline Git commit đã xác nhận: `61cbb6fd6b887c3735933c72c46efaaddcbe1a64`; local `main` và `origin/main` cùng commit tại thời điểm kiểm tra.
- Full suite được discovery tự động: `1 failed, 81 passed, 1 skipped, 3 warnings, 4 subtests passed in 24.78s`.
- Failure thuộc Qdrant Cloud integration: test nạp `.env` và fallback sang application Cloud configuration, nhưng kết nối bị Windows chặn với `WinError 10013` trước khi test tạo collection cô lập.
- Regression trong process cô lập, vô hiệu hóa Cloud test configuration mà không sửa `.env`: `81 passed, 2 skipped, 1 warning, 4 subtests passed in 20.65s`.
- Docker CLI và Compose có mặt, nhưng Docker Engine không khả dụng; `QDRANT_DOCKER_TEST_URL` không được cấu hình nên Docker integration bị skip.
- Warning pytest cache là lỗi quyền ghi `.pytest_cache`, không phải lỗi RAG Core. Docker và Cloud live integration vẫn chưa được xác minh end-to-end.
