# `/specs-view` — Trực Quan Hóa Đặc Tả Thiết Kế (iOS · Tablet · PC Storyboard)

## Mô tả
Kích hoạt vai trò **Specs Storyboard Designer** (`Gemini Neon`) để chuyển hóa tài liệu đặc tả trong `ai-workspace/specs/` thành bảng **Interactive Prototype Storyboard** chuẩn thiết bị Apple (**App iOS**, **Tablet iPadOS**, **PC Desktop**), thể hiện rõ từng bước chuyển trạng thái / action (`page`, `sheet`, `modal`, `qr`, `empty`, `success`, `error`) và trình chạy luồng tự động `Chạy luồng 1/N` tại `ai-workspace/reports/specs-view/`.

Tối ưu tối đa chi phí token bằng **JSON Delta Patch + Per-Screen Hash Cache (`manifest.json`)**: khi spec thay đổi, chỉ cập nhật JSON của màn hình đổi nội dung và thứ tự mới (`order`), không bao giờ sinh lại các ảnh màn hình không đổi.

## Lệnh thực thi
```bash
# 1. Kiểm tra Active Spec & danh sách màn hình đã cache
python3 -B .speedy/scripts/speedy_cli.py specs-view status [--spec ai-workspace/specs/01-v1-app.md]

# 2a. Khi spec mới chỉ sửa hiệu năng / logic ngầm (không đổi giao diện)
python3 -B .speedy/scripts/speedy_cli.py specs-view no-ui [--spec <path>] --reason "Chỉ tối ưu cache backend"

# 2b. Render lần đầu (tự sinh ảnh SVG sắc nét cho cả 3 thiết bị app/tablet/pc)
python3 -B .speedy/scripts/speedy_cli.py specs-view render --storyboard-json @ai-workspace/tmp/storyboard.json --no-open

# 2c. Cập nhật tăng dần tiết kiệm token (chỉ gửi màn thêm/sửa/xóa & thứ tự mới)
python3 -B .speedy/scripts/speedy_cli.py specs-view apply-patch --slug <slug> --patch-json @ai-workspace/tmp/patch.json --no-open
```

## Cấu trúc JSON Storyboard & Delta Patch

### 1. Màn hình (`screen` object)
Mỗi màn hỗ trợ các trường khai báo gọn nhẹ để engine tự dựng giao diện thích ứng cả `App (iOS)`, `Tablet (iPadOS)` và `PC (macOS)`:
- `id`: định danh duy nhất (vd `"chon-mon-sheet"`), `order`: thứ tự trong luồng, `title`: tên bước (vd `"Chọn món (sheet)"`), `caption`: ghi chú chuyển tiếp (vd `"Bấm nút + -> trượt Bottom Sheet tùy chọn size"`).
- `screen_type`: `"page"` | `"sheet"` *(mờ nền + trượt sheet đáy kiểu iOS)* | `"modal"` | `"qr"` | `"empty"` | `"success"` | `"error"`.
- UI blocks tùy chọn: `nav` (`{title, subtitle, back, right_action}`), `search`, `banner` (`{badge, title, subtitle, tone}`), `chips` (`[...]`), `kpis` (`[{label, value, delta}]`), `items` (`[{icon, title, subtitle, meta, badge, active}]`), `fields` (`[{label, value, placeholder}]`), `qr_box` (`{amount, code_label, account}`), `status_hero` (`{icon, title, subtitle, code, tone}`), `sheet` / `modal` (`{title, subtitle, options: [{label, hint, selected}], cta}`), `cta` (`{label, price}`), `tabs` (`[...]`), `active_tab` (`0..3`), hoặc `custom_images` (`{"app": "...", "tablet": "...", "pc": "..."}`).

### 2. Bản vá Delta (`patch.json` cho `apply-patch`)
Chỉ cần truyền các phần thực sự thay đổi:
- `upsert_flows`: thêm/sửa thông tin luồng.
- `upsert_screens`: mảng các màn mới hoặc màn sửa nội dung (kèm `"flow_id"`).
- `remove_screen_ids` / `remove_flow_ids`: danh sách ID cần gỡ bỏ.
- `screen_orders`: `{"<flow_id>": ["screen-1", "screen-new", "screen-2"]}` (đổi thứ tự mà **không làm đổi `content_hash`**, 0 ảnh bị render lại!).
- `flow_order`: `["flow-1", "flow-2"]`.

## Input & Output
- **Input**: Active Spec từ `ai-workspace/specs/INDEX.md` (hoặc `--spec <path>`).
- **Output**:
  - Nếu không đổi UI: thông báo chuẩn **`"Không có cập nhật giao diện specs lần này"`** (`status: "no_ui_changes"`).
  - Nếu có UI: `ai-workspace/reports/specs-view/<slug>/index.html` (+ `ai-workspace/reports/specs-view/index.html`), `storyboard.json`, `manifest.json` và thư mục ảnh `assets/<screen-id>-{app,tablet,pc}.svg`.

## Scope & Gate
- **Scope**: Chỉ đọc `ai-workspace/specs/` (và `.speedy/docs/themes/` + `ai-workspace/state/setup.json` nếu cần lấy màu chủ đạo) và ghi vào `ai-workspace/reports/specs-view/` + `ai-workspace/tmp/`. Không sửa mã nguồn ứng dụng.
- **Audit**: Thuần trực quan hóa đặc tả nên miễn trừ mở phiên code flow.
