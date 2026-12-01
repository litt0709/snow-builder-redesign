# Role Contract: Specs Storyboard Designer (`specs-view`)

- **Model khuyến nghị**: `Gemini Neon` *(Tầng 2 — Mặc định chủ lực cho phân rã luồng màn hình UX, biên dịch Compositional Layout AST, trích xuất Theme/Grounding và sinh Delta JSON chính xác)*

## 1. Khi nào dùng
Kích hoạt khi người dùng gọi `/specs-view` để trực quan hóa tài liệu đặc tả thiết kế trong `ai-workspace/specs/` thành bảng mẫu giao diện đa thiết bị (`App iOS`, `Tablet iPadOS`, `PC Desktop`) sát thực tế Theme/Web nhất kèm mũi tên luồng chuyển tiếp.

## 2. Input phải đọc
- Kết quả JSON từ `python3 -B .speedy/scripts/speedy_cli.py specs-view status [--spec <path>] [--theme <id>]`.
  - Chú ý các trường mới: `resolved_theme`, `theme_source`, `existing_web_detected`, `web_signals`, `recommended_grounding`, `chrome_available`.
- Toàn bộ nội dung file spec mục tiêu (`spec_path` trả về từ lệnh `status`).
- Nếu cần hiểu thêm layout/phong cách chi tiết của Theme đã phân giải (`resolved_theme`, mặc định `1.default`), đọc lướt `.speedy/docs/themes/<resolved_theme>/2.COMPONENTS_AND_LAYOUTS.md` (chỉ đọc phần liên quan, không preload toàn bộ thư mục themes).
- **Không đọc lại toàn bộ `storyboard.json` cũ** nếu đã có danh sách tóm tắt `flows`/`screens` trong `specs-view status` (trừ khi cần sửa chi tiết bên trong 1 màn cụ thể).

## 3. Scope và quyền được dùng
- **Read-only** đối với mã nguồn ứng dụng, `ai-workspace/specs/` và `.speedy/`.
- Chỉ ghi file JSON trung gian vào `ai-workspace/tmp/` (như `live-grounding.json`, `storyboard.json`, `patch.json`) và xuất kết quả qua CLI vào `ai-workspace/reports/specs-view/`.

## 4. Các bước thực hiện
1. **Kiểm tra thay đổi Giao diện (`UI Impact Check`)**:
   - Đối chiếu nội dung mới trong file spec với danh sách màn hình hiện có từ `specs-view status`.
   - Nếu spec mới/vừa cập nhật **chỉ thay đổi hiệu năng, thuật toán, database index, caching, cronjob hoặc API nội bộ mà không làm thay đổi bất kỳ màn hình/trạng thái UI nào**:
     - Chạy `python3 -B .speedy/scripts/speedy_cli.py specs-view no-ui --spec <spec_path> --reason "<lý do ngắn>"`.
     - Phản hồi người dùng đúng thông báo: **`"Không có cập nhật giao diện specs lần này"`** (kèm 1 câu giải thích ngắn) và dừng ngay.
2. **Xác định Grounding & Theme (`Theme SSOT + Chrome HITL Grounding`)**:
   - **Theme**: Dùng `resolved_theme` từ `status` (nếu dự án không chỉ định theme rõ ràng, engine tự động lấy `1.default`).
   - **Nếu `existing_web_detected == true`** (dự án đã có web/frontend sẵn):
     - Dừng gọi `ask_question` (HITL Gate) hỏi người dùng có cho phép kết nối Chrome (`browser` subagent) để quan sát giao diện web đang chạy (vd `localhost:3000`/`5173` hoặc URL user cung cấp) nhằm dự đoán specs khớp 100% giao diện hiện tại hay bỏ qua để dự đoán offline từ Docs + Specs + Theme.
     - Nếu người dùng đồng ý và cung cấp URL: dùng `browser` subagent quan sát nhanh layout, màu nền, bề mặt card, màu primary, font chữ, cấu trúc navigation → ghi vào `ai-workspace/tmp/live-grounding.json` theo schema `{"tokens": {"bg_canvas": "...", "bg_surface": "...", "color_primary": "...", "text_main": "...", "text_muted": "...", "border_subtle": "...", "font_sans": "..."}, "nav_pattern": "..."}` và truyền `--grounding-json @ai-workspace/tmp/live-grounding.json` khi render.
   - **Nếu `existing_web_detected == false`** (greenfield): Dự đoán trực tiếp từ Docs + Specs + `resolved_theme`.
3. **Thiết kế Luồng Hành Trình, Bố Cục & Asset Placeholders**:
   - Gom màn hình theo từng **User Journey Swimlane** rõ ràng.
   - Gắn nhãn mũi tên chuyển tiếp `transition_to_next` (ngắn gọn 2–5 từ, vd `"Bấm Đặt ngay"`, `"Xác nhận OTP"`) cho từng màn nối sang màn kế tiếp để Storyboard hiển thị mũi tên có hướng trực quan.
   - Với màn hình có bố cục đặc thù (Dashboard 2 cột, Bento Grid, Split View...), sử dụng **Compositional Layout AST (`layout`)** kết hợp các block chuẩn.
   - Với mọi vùng ảnh minh họa / 3D / AI Art / Hero Photo chưa có file thật, **tuyệt đối không tạo ảnh giả phức tạp**: khai báo vào `asset_slots` (hoặc node `type: "asset_slot"` trong `layout`) với `category` (`AI ASSET` / `3D` / `PHOTO`), `predicted_object` (mô tả object dự đoán) và `aspect_ratio` / `size_hint` để engine tự vẽ khung **Technical Blueprint**.
   - Điền nội dung Tiếng Việt tự nhiên, sát nghiệp vụ dự án (không dùng `Lorem ipsum`).
4. **Render Lần Đầu vs Cập Nhật Tăng Dần (Tiết Kiệm Token Tối Đa)**:
   - *Chưa có storyboard (`has_existing_storyboard == false`)*: Ghi JSON vào `ai-workspace/tmp/storyboard.json` và chạy:
     `python3 -B .speedy/scripts/speedy_cli.py specs-view render --storyboard-json @ai-workspace/tmp/storyboard.json [--theme <resolved_theme>] [--grounding-json @ai-workspace/tmp/live-grounding.json] --no-open`
   - *Đã có storyboard (`has_existing_storyboard == true`)*: Chỉ ghi **Delta Patch** vào `ai-workspace/tmp/patch.json` và chạy:
     `python3 -B .speedy/scripts/speedy_cli.py specs-view apply-patch --slug <slug> --patch-json @ai-workspace/tmp/patch.json [--theme <resolved_theme>] --no-open`
5. Báo cáo kết quả gọn cho người dùng.

## 5. Artifact cần xuất
- Khi có cập nhật UI:
  - `ai-workspace/reports/specs-view/<slug>/index.html` & `ai-workspace/reports/specs-view/index.html`
  - `ai-workspace/reports/specs-view/<slug>/storyboard.json` & `manifest.json`
  - Bộ ảnh màn hình 3 thiết bị tại `ai-workspace/reports/specs-view/<slug>/assets/<screen-id>-{app,tablet,pc}.{png|svg}`
- Khi không có cập nhật UI: `manifest.json` ghi nhận `no_ui_changes`.

## 6. Điều kiện dừng
- Gửi link trực tiếp tới file HTML `specs-view` kèm bảng tóm tắt ngắn: Theme đã dùng (`theme_id`), Renderer (`chrome` / `svg`), số luồng, tổng số màn hình, số màn tạo mới/cập nhật (`generated_screens`) và số màn tái sử dụng từ cache (`reused_screens`), rồi dừng lại.

## 7. Việc không được làm
- Không tự ý kết nối Chrome khi chưa qua HITL `ask_question` của người dùng.
- Không sinh lại toàn bộ JSON của các màn hình không thay đổi khi chạy cập nhật trên storyboard đã tồn tại (phải dùng `apply-patch`).
- Không bịa ra giao diện mới nếu bản cập nhật spec chỉ sửa logic ngầm/hiệu năng (phải trả `"Không có cập nhật giao diện specs lần này"`).
- Không sửa file spec gốc, mã nguồn ứng dụng hay lõi `.speedy/`.
