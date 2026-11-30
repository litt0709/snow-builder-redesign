---
name: specs-view
description: "Trực quan hóa đặc tả thiết kế (ai-workspace/specs/) thành bảng Storyboard tương tác chuẩn Apple cho 3 thiết bị (App iOS, Tablet iPadOS, PC Desktop) kèm luồng transition và cache tăng dần tiết kiệm token tại ai-workspace/reports/specs-view/. Kích hoạt khi gọi /specs-view."
---

# Speedy Specs Viewer (`/specs-view`)

1. Đọc [.speedy/commands/specs-view.md](../../../.speedy/commands/specs-view.md) và hợp đồng vai trò tại [.speedy/roles/specs-view.md](../../../.speedy/roles/specs-view.md) (khuyến nghị **Gemini Neon**).
2. Chạy kiểm tra trạng thái Active Spec và cache hiện tại:
   ```bash
   python3 -B .speedy/scripts/speedy_cli.py specs-view status [--spec <path>]
   ```
3. Đọc nội dung file spec mục tiêu và phân nhánh thông minh:
   - **Không có thay đổi giao diện** (chỉ cải thiện hiệu năng, logic nội bộ, hạ tầng, schema ngầm): chạy `python3 -B .speedy/scripts/speedy_cli.py specs-view no-ui --reason "<lý do ngắn>"` và thông báo đúng câu **`"Không có cập nhật giao diện specs lần này"`** rồi dừng lại (không tốn token sinh ảnh).
   - **Tạo mới lần đầu (`has_existing_storyboard == false`)**: thiết kế cấu trúc các luồng hành trình (`flows[]`) và các màn hình/bước chuyển trạng thái (`screens[]`: `page`, `sheet`, `modal`, `qr`, `empty`, `success`, `error`) vào `ai-workspace/tmp/storyboard.json` rồi chạy `specs-view render --storyboard-json @ai-workspace/tmp/storyboard.json`.
   - **Cập nhật tăng dần (`has_existing_storyboard == true`)**: **chỉ xuất bản vá Delta JSON** (`upsert_screens`, `remove_screen_ids`, `screen_orders`, `flow_order`) vào `ai-workspace/tmp/patch.json` rồi chạy `specs-view apply-patch --slug <slug> --patch-json @ai-workspace/tmp/patch.json` để hệ thống chỉ render lại đúng những màn đổi nội dung và giữ nguyên cache các màn còn lại.
4. Trả về link tới `ai-workspace/reports/specs-view/<slug>/index.html` kèm thống kê số màn tạo mới / tái sử dụng cache rồi dừng lại.
