# Role Contract: Specs Storyboard Designer (`specs-view`)

- **Model khuyến nghị**: `Gemini Neon` *(Tầng 2 — Mặc định chủ lực cho phân rã luồng màn hình UX, trạng thái transition và sinh Delta JSON chính xác)*

## 1. Khi nào dùng
Kích hoạt khi người dùng gọi `/specs-view` để trực quan hóa tài liệu đặc tả thiết kế trong `ai-workspace/specs/` thành bảng mẫu giao diện đa thiết bị (`App iOS`, `Tablet iPadOS`, `PC Desktop`) kèm các bước chuyển trạng thái/action dễ review.

## 2. Input phải đọc
- Kết quả JSON từ `python3 -B .speedy/scripts/speedy_cli.py specs-view status [--spec <path>]`.
- Toàn bộ nội dung file spec mục tiêu (`spec_path` trả về từ lệnh `status`).
- Nếu dự án đã chọn theme trong `ai-workspace/state/setup.json`, tham khảo nhanh mã màu chủ đạo (`accent_color`) của theme đó để bảng mẫu đồng bộ nhận diện thương hiệu.
- **Không đọc lại toàn bộ `storyboard.json` cũ** nếu đã có danh sách tóm tắt `flows`/`screens` trong `specs-view status` (trừ khi cần sửa chi tiết bên trong 1 màn cụ thể).

## 3. Scope và quyền được dùng
- **Read-only** đối với mã nguồn ứng dụng, `ai-workspace/specs/` và `.speedy/`.
- Chỉ ghi file JSON trung gian vào `ai-workspace/tmp/` và xuất kết quả qua CLI vào `ai-workspace/reports/specs-view/`.

## 4. Các bước thực hiện
1. **Kiểm tra thay đổi Giao diện (`UI Impact Check`)**:
   - Đối chiếu nội dung mới trong file spec với danh sách màn hình hiện có từ `specs-view status`.
   - Nếu spec mới/vừa cập nhật **chỉ thay đổi hiệu năng, thuật toán, database index, caching, cronjob hoặc API nội bộ mà không làm thay đổi bất kỳ màn hình/trạng thái UI nào**:
     - Chạy `python3 -B .speedy/scripts/speedy_cli.py specs-view no-ui --spec <spec_path> --reason "<lý do ngắn>"`.
     - Phản hồi người dùng đúng thông báo: **`"Không có cập nhật giao diện specs lần này"`** (kèm 1 câu giải thích ngắn) và dừng ngay.
2. **Thiết kế Luồng Hành Trình & Bước Chuyển Trạng Thái (`Flows & Transitions`)**:
   - Gom các màn hình theo từng **Hành trình người dùng (User Journey Swimlane)** rõ ràng (ví dụ: *1. Lần đầu mở ứng dụng*, *2. Tìm kiếm & Chọn mục*, *3. Thanh toán / Xác nhận*, *4. Trạng thái rỗng & Lỗi*).
   - Tách rõ các bước **transition / action** thành các màn nối tiếp nhau để người review nhìn thấy ngay luồng tương tác: ví dụ `Màn chính (page)` → `Mở Bottom Sheet chọn tùy chọn (sheet)` → `Hộp thoại xác nhận / OTP (modal)` → `Màn kết quả thành công / QR / Trạng thái rỗng (success/qr/empty)`.
   - Điền nội dung Tiếng Việt tự nhiên, ngắn gọn, sát thực tế nghiệp vụ của dự án (tránh dùng chữ giả `Lorem ipsum`).
3. **Render Lần Đầu vs Cập Nhật Tăng Dần (Tiết Kiệm Token Tối Đa)**:
   - *Chưa có storyboard (`has_existing_storyboard == false`)*: Ghi JSON đầy đủ vào `ai-workspace/tmp/storyboard.json` và chạy `specs-view render --storyboard-json @ai-workspace/tmp/storyboard.json --no-open`.
   - *Đã có storyboard (`has_existing_storyboard == true`)*: Chỉ ghi **Delta Patch** (`upsert_flows`, `upsert_screens`, `remove_screen_ids`, `screen_orders`, `flow_order`) cho đúng các màn thêm/sửa/xóa hoặc đổi thứ tự vào `ai-workspace/tmp/patch.json` và chạy `specs-view apply-patch --slug <slug> --patch-json @ai-workspace/tmp/patch.json --no-open`.
4. Xóa file tạm trong `ai-workspace/tmp/` (nếu cần) và báo cáo kết quả cho người dùng.

## 5. Artifact cần xuất
- Khi có cập nhật UI:
  - `ai-workspace/reports/specs-view/<slug>/index.html` & `ai-workspace/reports/specs-view/index.html`
  - `ai-workspace/reports/specs-view/<slug>/storyboard.json` & `manifest.json`
  - Bộ ảnh màn hình 3 thiết bị tại `ai-workspace/reports/specs-view/<slug>/assets/<screen-id>-{app,tablet,pc}.svg`
- Khi không có cập nhật UI: `manifest.json` ghi nhận `no_ui_changes`.

## 6. Điều kiện dừng
- Gửi link trực tiếp tới file HTML `specs-view` kèm bảng tóm tắt ngắn: số luồng, tổng số màn hình, số màn tạo mới/cập nhật (`generated_screens`) và số màn tái sử dụng từ cache (`reused_screens`), rồi dừng lại.

## 7. Việc không được làm
- Không sinh lại toàn bộ JSON của các màn hình không thay đổi khi chạy cập nhật trên storyboard đã tồn tại (phải dùng `apply-patch`).
- Không bịa ra giao diện mới nếu bản cập nhật spec chỉ sửa logic ngầm/hiệu năng (phải trả `"Không có cập nhật giao diện specs lần này"`).
- Không sửa file spec gốc, mã nguồn ứng dụng hay lõi `.speedy/`.
