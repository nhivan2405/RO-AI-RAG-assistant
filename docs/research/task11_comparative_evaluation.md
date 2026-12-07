# Task 11 — Đánh giá thực nghiệm so sánh

Ngày lập báo cáo: 2026-12-07. Báo cáo chỉ tổng hợp artifact đã có và kết quả live gần nhất được ghi nhận ngày 2026-12-06; không chạy lại benchmark hoặc gọi Gemini trong lần lập báo cáo này.

## Tóm tắt

Trên bộ corpus thử nghiệm nhỏ, BM25 + Reciprocal Rank Fusion (RRF) cải thiện các metric retrieval so với Dense. Advanced Retrieval cải thiện thêm Recall@5, Precision@5 và nDCG@5; MRR bằng Hybrid. Kết quả không đại diện cho tài liệu học tập nói chung: corpus chỉ có 18 chunk từ Handbook tổng hợp và `sample.txt`, với 11 câu có ground truth. Câu hỏi thiếu giá evidence về giá phòng đơn vẫn được chấp nhận ở retrieval. Không có phép đo answer-level đủ quy mô để kết luận Citation Accuracy, Groundedness hoặc Calculation Accuracy.

## 1. Thiết kế và tính nhất quán

| Thuộc tính | Giá trị đã xác minh |
|---|---|
| Nguồn | `data/KB-A_Lumen-Institute-Student-Handbook.md` và `data/sample.txt` |
| Corpus | 18 chunk: 10 Handbook, 8 sample |
| Dataset retrieval | `tests/task10/v1/retrieval_questions.json`: 11 câu ground truth, 1 câu ngoài phạm vi |
| Ground truth | 25 chunk/evidence anchor tổng cộng, gắn nhãn bằng chunk ID và excerpt từ nguồn |
| Chunking | Recursive, 700 ký tự, overlap 100 ký tự |
| Embedding | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, 384 chiều |
| Retrieval | Top-5; threshold 0.5; RRF `k=60`; BM25 `k1=1.2`, `b=0.75`; multi-hop tối đa 2 |
| Storage | Qdrant Local tạm trong thư mục riêng cho benchmark; BM25 snapshot tạo trong cùng thư mục tạm |
| Generation trong benchmark retrieval | Không gọi Gemini |

Dense parity ghi SHA-256 cho hai tài liệu nguồn tại `results/task10_dense_parity_20261205_001.json`. Các benchmark Hybrid và Advanced xác nhận chunk count và cấu hình frozen; dataset được nạp từ cùng file. So sánh metric bên dưới dùng một dataset/corpus/cấu hình và cùng Top-5. Out-of-scope không đưa vào Recall/Precision/MRR/nDCG; được báo riêng.

Metric là binary relevance. Recall tính trên các relevant chunk đã gán nhãn; Precision chia cho K=5; MRR dùng thứ hạng relevant đầu tiên; nDCG dùng gain nhị phân. Vì chỉ có một câu ngoài phạm vi, tỷ lệ chấp nhận của câu này là chẩn đoán, không phải ước lượng tỷ lệ false acceptance tổng quát.

## 2. Retrieval — Dense, Hybrid và Advanced

Các số liệu sau lấy từ `task10_hybrid_20261205_004`, `task10_advanced_20261206_003` và parity artifact. Các run Hybrid `001`–`004` ghi cùng metric; đây là lần chạy lặp trên cấu hình xác định, không phải mẫu độc lập để suy ra độ tin cậy thống kê.

| Chiến lược | Recall@5 | Precision@5 | MRR | nDCG@5 | Hit@5 |
|---|---:|---:|---:|---:|---:|
| Dense | 0.8636 | 0.3273 | 0.7530 | 0.7005 | 1.0000 |
| Dense + BM25/RRF | 0.9394 | 0.3636 | 0.9545 | 0.8859 | 1.0000 |
| Advanced (Hybrid + mở rộng query/rank theo evidence) | 0.9697 | 0.3818 | 0.9545 | 0.9314 | 1.0000 |

Biểu đồ metric (đơn vị %; mỗi series theo thứ tự Dense, Hybrid, Advanced):

```mermaid
xychart-beta
    x-axis [Dense, Hybrid, Advanced]
    y-axis "Điểm (%)" 0 --> 100
    bar [86.36, 93.94, 96.97]
    line [32.73, 36.36, 38.18]
    line [75.30, 95.45, 95.45]
    line [70.05, 88.59, 93.14]
```

Series lần lượt: Recall@5 (cột), Precision@5, MRR, nDCG@5 (đường). Bảng số là nguồn đối chiếu chính xác.

### Diễn giải

- Dense → Hybrid: Recall tăng 7.58 điểm %, Precision 3.64 điểm %, MRR 20.15 điểm % và nDCG 18.53 điểm %.
- Hybrid → Advanced: Recall tăng thêm 3.03 điểm %, Precision 1.82 điểm %, MRR không đổi và nDCG tăng 4.55 điểm %.
- Dense refactor parity: 12/12 truy vấn có cùng thứ tự, metadata/citation mapping và quyết định threshold; độ lệch score tối đa bằng 0. Filter probe user khác và document không chọn cũng cho kết quả giống nhau. Đây là parity trên corpus benchmark, không phải bảo đảm mọi backend/runtime.
- “Advanced” không phải neural reranker. Code mở rộng các vế truy vấn trong giới hạn rồi xếp hạng theo query-term coverage, score Dense/evidence và tie-break ổn định. Không có model reranking được benchmark.

## 3. Evidence Coverage và context

Tổng 25 anchor thuộc 11 câu có đáp án; coverage đếm anchor xuất hiện nguyên văn trong chunk/context, không đánh giá mức đủ nghĩa của câu trả lời.

| Chiến lược | Raw Top-5 | Sau threshold | Context |
|---|---:|---:|---:|
| Dense | 21/25 (84%) | 8/25 (32%) | 8/25 (32%) |
| Hybrid | 23/25 (92%) | 20/25 (80%) | 20/25 (80%) |
| Advanced | 24/25 (96%) | 24/25 (96%) | 24/25 (96%) |

Artifact context `task10_evidence_20261206_001` so sánh context builder cũ và bản có query-aware selection: 24/25 anchor ở cả hai, tức không có cải thiện coverage trên bộ này; thời gian đo riêng cho lượt context evaluation là 473.47 ms. Không được diễn giải con số đó là latency toàn ứng dụng.

```mermaid
xychart-beta
    x-axis [Dense, Hybrid, Advanced]
    y-axis "Anchor trong context (%)" 0 --> 100
    bar [32, 80, 96]
```

### Phát hiện lỗi

Câu `What is the monthly price of a single-student dormitory room?` không có câu trả lời/giá phòng đơn trong Handbook, nhưng Dense, Hybrid và Advanced đều `ACCEPTED` ở threshold 0.5. Top score lần lượt là 0.5542, 0.9919 và 0.7000; điểm Hybrid là RRF đã chuẩn hóa, không phải cosine/confidence. Evidence context chứa thông tin về các loại phòng khác không chứng minh được giá phòng đơn. Đây là lỗi answerability/abstention mà metric retrieval không thể giải quyết; score retrieval không phải bằng chứng câu hỏi trả lời được.

## 4. Answer Quality

| Chỉ số yêu cầu | Kết quả | Cơ sở và giới hạn |
|---|---|---|
| Citation Accuracy | Chưa đo được theo tỷ lệ | Regression tests kiểm tra citation ID/mapping bằng fixture và mock; không có answer-level gold set chấm claim-citation trên corpus. |
| Groundedness | Chưa đo được định lượng | Có claim validator và test phản ví dụ; heuristic không phải phép đo ngữ nghĩa độc lập. Không quy đổi pass rate unit tests thành groundedness. |
| Calculation Accuracy | Chưa có metric benchmark | Có kiểm thử deterministic/synthetic. Một truy vấn subnet live thành công 5/5 là smoke test nhỏ, không phải benchmark độ chính xác tổng quát. |
| Long-summary coverage | Chưa có corpus summary benchmark đại diện | Synthetic tests bao phủ resource limits. Live summary gần nhất thành công 2/3, với các lần thành công báo xử lý 6/6 đoạn; một request lỗi HTTP 429. |
| Abstention | Có counterexample đã xác nhận | Câu thiếu giá phòng đơn được retrieval chấp nhận 1/1 ở mỗi strategy; chưa có tập out-of-scope đủ rộng để tính precision/recall abstention. |

### Live Gemini reliability gần nhất

Kết quả lấy từ `docs/testing/task10-final-verification.md`, xác minh 2026-12-06; không phải lượt chạy mới của Task 11.

- Câu hỏi subnet lặp: 5/5 thành công, đáp án là 8 mạng con và có citation `[1]`.
- Tóm tắt phân cấp: 2/3 thành công, citation `[1]`–`[6]`, báo xử lý 6/6 đoạn. Request còn lại nhận HTTP 429 từ provider (`sdk_error`).
- Mẫu nhỏ, có quota/provider availability và chỉ một loại synthetic document; không suy ra reliability dài hạn. HTTP 429 là lỗi provider, không được tính thành lỗi retrieval/citation.

## 5. Performance và reliability

`task10_advanced_20261206_003.json` ghi mean retrieval latency 45.46 ms và max 107.19 ms trên 12 query calls ở môi trường local. Đây không gồm upload/indexing, Gemini, HTTP, frontend hoặc cold-start; artifact không ghi p50/p95, phần cứng hay latency baseline Dense/Hybrid. `task10_evidence_20261206_001.json` ghi riêng 473.47 ms cho phần context comparison. Vì phép đo và run khác nhau, không cộng hoặc so trực tiếp chúng.

Reliability evidence hiện có gồm parity 12/12, các run offline lặp lại metric giống nhau, mock/unit regression và live Gemini sample n=5/n=3. Chưa có tải đồng thời, soak test, latency tail, failure-rate production hoặc Cloud integration thành công. Qdrant Cloud integration chưa được xác minh live theo final verification ngày 2026-12-06.

## 6. Phân loại bằng chứng

| Loại | Được hỗ trợ | Không chứng minh |
|---|---|---|
| Automated tests | Hành vi module/API với mock và fixture, bao gồm ownership, citation ID, calculator và budget | Chất lượng answer ngữ nghĩa hoặc xác suất đúng trên dữ liệu thực |
| Offline benchmark | Retrieval ranking/coverage trên corpus và nhãn đã khóa, không dùng Gemini | Chất lượng sinh câu trả lời, tổng quát hóa sang tài liệu chưa có trong corpus |
| Live Gemini | Các request smoke test cụ thể, bao gồm 5/5 subnet, 2/3 summary và HTTP 429 | Độ tin cậy dài hạn, citation accuracy tổng thể hoặc benchmark answer quality có ý nghĩa thống kê |

## 7. Khả năng tái lập

Artifact gốc được giữ nguyên dưới `results/`; không ghi đè. Scripts và inputs:

- Dense baseline/evaluation: `evaluate.py`, `tests/task10/v1/retrieval_questions.json`.
- Dense implementation parity: `tests/task10/v1/verify_dense_parity.py`; run `task10_dense_parity_20261205_001`.
- Hybrid: `tests/task10/v1/benchmark_hybrid.py`; các run `task10_hybrid_20261205_001`–`004`.
- Advanced: `tests/task10/v1/benchmark_advanced.py`; run `task10_advanced_20261206_003`.
- Context/evidence: `tests/task10/v1/evaluate_evidence.py`; run `task10_evidence_20261206_001`.

Các benchmark xây Qdrant/BM25 trong `TemporaryDirectory`, dùng `local_files_only=True`, kiểm tra hash nguồn/cấu hình ở các bước frozen và từ chối ghi đè output đã có (hoặc dùng run ID cố định ở script Advanced/Evidence). Để tái chạy, phải chọn output/run ID mới; không dùng lại ID trên. Artifact Hybrid ghi `settings.strategy: dense` vì lưu giá trị config khi chạy, trong khi script benchmark tự dựng và gọi `HybridDocumentRetriever` tường minh cho nhánh Hybrid; mode thực thi được xác nhận bởi source script và các metric/per-query trong artifact, nhưng metadata này là điểm cần lưu ý khi parse tự động. Các run Hybrid `001`–`004` có cùng số liệu, nên chỉ dùng `004` làm run tham chiếu, không xem là bốn lần lặp độc lập.

## 8. Kết luận và giới hạn

Trong corpus thử nghiệm này, Hybrid và Advanced cải thiện thứ hạng/retrieval coverage so với Dense. Advanced đạt 24/25 anchor vào context nhưng vẫn bỏ thiếu một anchor; context-aware builder không tăng coverage so với context trước đó. Retrieval false acceptance với câu giá phòng đơn cho thấy không thể dùng score để kết luận answerability. Chưa có reranker học được, benchmark đa tài liệu giáo dục thực, gold answers đủ rộng, chấm citation/groundedness/calculation độc lập, summary corpus dài đại diện, hoặc live evaluation ổn định do provider 429. Task 11 có thể xem là hoàn tất cho các phép đo được hỗ trợ bởi artifact hiện có; các hạng mục chưa có cơ sở được đánh dấu “chưa đo”, không gán PASS.
