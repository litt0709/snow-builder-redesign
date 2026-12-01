---
name: specs-view
description: "Trực quan hóa đặc tả thiết kế (ai-workspace/specs/) thành bảng Storyboard tương tác Theme-Compiled cho 3 thiết bị (App iOS, Tablet iPadOS, PC Desktop) kèm Chrome HITL Grounding, Technical Blueprint asset slots, mũi tên chuyển bước và cache tăng dần tiết kiệm token tại ai-workspace/reports/specs-view/. Kích hoạt khi gọi /specs-view."
---

# Speedy Specs Viewer (`/specs-view`)

1. Đọc [.speedy/commands/specs-view.md](../../../.speedy/commands/specs-view.md) và hợp đồng vai trò tại [.speedy/roles/specs-view.md](../../../.speedy/roles/specs-view.md) (khuyến nghị **Gemini Neon**).
2. Chạy kiểm tra trạng thái Active Spec, Theme SSOT, phát hiện Web sẵn có và cache hiện tại:
   ```bash
   python3 -B .speedy/scripts/speedy_cli.py specs-view status [--spec <path>] [--theme <id>]
   ```
3. Kiểm tra Grounding & phân nhánh thông minh:
   - **Không có thay đổi giao diện**: chạy `specs-view no-ui --reason "<lý do ngắn>"` và thông báo đúng câu **`"Không có cập nhật giao diện specs lần này"`** rồi dừng lại.
   - **Nếu `existing_web_detected == true`**: bật HITL Gate (`ask_question`) xin phép người dùng kết nối Chrome (`browser` subagent) để trích xuất Design DNA vào `ai-workspace/tmp/live-grounding.json` (hoặc bỏ qua để chạy offline với `resolved_theme`, mặc định `1.default`).
   - **Tạo mới lần đầu (`has_existing_storyboard == false`)**: thiết kế `flows[]` và `screens[]` (gắn `transition_to_next` cho mũi tên chuyển bước, `asset_slots` Technical Blueprint cho vùng ảnh/AI Art, và `layout` AST khi cần bố cục 2D phức tạp) vào `ai-workspace/tmp/storyboard.json` rồi chạy `specs-view render --storyboard-json @ai-workspace/tmp/storyboard.json [--grounding-json @ai-workspace/tmp/live-grounding.json] --no-open`.
   - **Cập nhật tăng dần (`has_existing_storyboard == true`)**: chỉ xuất bản vá Delta JSON vào `ai-workspace/tmp/patch.json` rồi chạy `specs-view apply-patch --slug <slug> --patch-json @ai-workspace/tmp/patch.json --no-open`.
4. Trả về link tới `ai-workspace/reports/specs-view/<slug>/index.html` kèm thống kê Theme, Renderer, số màn tạo mới / tái sử dụng cache rồi dừng lại.
