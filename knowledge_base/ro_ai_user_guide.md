# Hướng dẫn sử dụng Rô AI

## Rô AI là gì?

Rô AI là trợ lý tra cứu tài liệu học tập có căn cứ. Hệ thống tìm các đoạn liên quan trong tài liệu trước khi trả lời và hiển thị citation cho nguồn đã truy xuất.

## Tài khoản

Đăng ký tài khoản cục bộ bằng email và mật khẩu, sau đó đăng nhập để nhận bearer session. Thư viện tài liệu và hội thoại được tách theo tài khoản.

## Rô AI hỗ trợ những định dạng tài liệu nào và dung lượng tối đa bao nhiêu?

Rô AI hỗ trợ tải lên tài liệu PDF có văn bản extractable, DOCX và TXT. Dung lượng tối đa được cấu hình là 100 MiB cho mỗi file; mỗi người dùng có tối đa 1.000 tài liệu active và 10 GiB file gốc retained, phụ thuộc dung lượng đĩa còn trống. Sau upload, hãy index tài liệu trước khi hỏi. Nội dung trùng lặp của cùng người dùng được nhận biết bằng SHA-256 và tái sử dụng thay vì embedding lại.

## Hỏi và citation

Chọn một hoặc nhiều tài liệu đã index rồi đặt câu hỏi, yêu cầu giải thích hoặc tóm tắt. Citation nêu file, excerpt và page/section khi metadata có sẵn. Câu trả lời chỉ bao phủ evidence đã truy xuất; nếu evidence không đủ, Rô AI sẽ thông báo rõ.

## Hội thoại và máy tính

Lịch sử hội thoại được lưu theo tài khoản. Rô AI hỗ trợ số học cơ bản với ngoặc, số thập phân và phần trăm, ví dụ `Tính (12 + 8) * 15%`. Calculator chỉ kiểm tra biểu thức được cung cấp; không tự chọn công thức hoặc bịa dữ liệu còn thiếu.

## Câu hỏi thường gặp

**PDF scan có dùng được không?** Chưa. PDF cần có text extractable vì OCR chưa được triển khai.

**Vì sao không có citation?** Có thể tài liệu chưa index, chưa được chọn, hoặc retrieval chưa tìm đủ evidence.

**Tại sao câu trả lời có thể thiếu?** Retrieval chỉ dùng các chunks liên quan, không đảm bảo bao phủ toàn bộ tài liệu.

## Giới hạn hiện tại

Rô AI chưa có OCR, frontend, hybrid retrieval hoặc reranking. Không gửi tài liệu riêng tư cho người khác và không xem system guide như thay thế cho tài liệu học tập của bạn.
