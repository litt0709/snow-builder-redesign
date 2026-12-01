# `/specs-view` — Trực Quan Hóa Đặc Tả Thiết Kế (Theme-Compiled Predictive UI Storyboard)

## Mô tả
Kích hoạt vai trò **Specs Storyboard Designer** (`Gemini Neon`) để chuyển hóa tài liệu đặc tả trong `ai-workspace/specs/` thành bảng **Interactive Prototype Storyboard** chuẩn 3 thiết bị (**App iOS**, **Tablet iPadOS**, **PC Desktop**), tích hợp:
1. **Theme SSOT Resolution**: Tự động đọc đúng CSS Design Tokens từ `.speedy/docs/themes/<theme>/1.DESIGN_SYSTEM_AND_TOKENS.md` (`--theme` → `setup.json` → đề cập trong spec → mặc định `1.default`).
2. **Dual-Mode Grounding (Chrome HITL / Greenfield Predictive)**:
   - Nếu dự án đã có mã nguồn Web (`existing_web_detected == true`), bật **HITL Gate** xin phép người dùng kết nối Chrome (`browser` subagent) để trích xuất Design DNA thực tế vào `ai-workspace/tmp/live-grounding.json` trước khi dự đoán màn hình mới.
   - Nếu là dự án mới (greenfield), dự đoán trực tiếp từ Docs + Specs + Theme SSOT.
3. **Isomorphic Browser-Compiled Rendering (`--renderer auto`)**: Biên dịch Compositional Layout AST (`layout`) / Declarative Blocks + CSS Tokens thành HTML5/CSS3 thật và rasterize qua Headless Chrome thành PNG sắc nét (tự fallback về Theme-Aware SVG nếu không có Chrome).
4. **Technical Blueprint Asset Slots (`asset_slots`)**: Mọi vùng ảnh minh họa / 3D / AI Art chưa xác định được hiển thị dạng khung Blueprint kỹ thuật ghi rõ loại asset, mô tả object dự đoán và tỉ lệ/kích thước — không cần gen ảnh AI thật.
5. **Directed Flow Transition Arrows**: Mũi tên có hướng (`───▶`) kèm nhãn hành động (`transition_to_next` / `trigger`) nối liền giữa các màn hình liên tiếp trong mỗi luồng và sáng đồng bộ khi chạy `Chạy luồng 1/N`.
6. **Order- & Edge-Invariant Hash Cache (`manifest.json`)**: Đổi thứ tự màn (`order`) hoặc sửa nhãn mũi tên chuyển bước không làm đổi `content_hash` (0 ảnh bị render lại).

## Lệnh thực thi
```bash
# 1. Kiểm tra Active Spec, Theme SSOT, phát hiện Web sẵn có & cache hiện tại
python3 -B .speedy/scripts/speedy_cli.py specs-view status [--spec ai-workspace/specs/01-v1-app.md] [--theme 1.default]

# 2a. Khi spec mới chỉ sửa hiệu năng / logic ngầm (không đổi giao diện)
python3 -B .speedy/scripts/speedy_cli.py specs-view no-ui [--spec <path>] --reason "Chỉ tối ưu cache backend"

# 2b. Render lần đầu (tự phân giải Theme -> mặc định 1.default, ưu tiên Chrome PNG -> fallback Theme SVG)
python3 -B .speedy/scripts/speedy_cli.py specs-view render --storyboard-json @ai-workspace/tmp/storyboard.json [--theme <id>] [--renderer auto|chrome|svg] [--grounding-json @ai-workspace/tmp/live-grounding.json] --no-open

# 2c. Cập nhật tăng dần tiết kiệm token (chỉ gửi màn thêm/sửa/xóa & thứ tự mới)
python3 -B .speedy/scripts/speedy_cli.py specs-view apply-patch --slug <slug> --patch-json @ai-workspace/tmp/patch.json [--theme <id>] [--renderer auto|chrome|svg] --no-open
```

## Cấu trúc JSON Storyboard & Delta Patch

### 1. Màn hình (`screen` object)
- `id`: định danh duy nhất (vd `"chon-mon-sheet"`), `order`: thứ tự trong luồng, `title`: tên bước, `caption`: ghi chú chuyển tiếp.
- `transition_to_next` *(khuyến nghị)* / `trigger`: nhãn hành động hiển thị trên mũi tên nối sang màn kế tiếp (vd `"Bấm Đặt ngay"`, `"Chọn size L"`). Không ảnh hưởng `content_hash`.
- `screen_type`: `"page"` | `"sheet"` | `"modal"` | `"qr"` | `"empty"` | `"success"` | `"error"`.
- **Compositional Layout AST (`layout`, tùy chọn nâng cao cho dự đoán bố cục 2D chuẩn xác)**:
  - Hỗ trợ cây node: `row`, `col`, `grid` (`cols`, `gap`), `card` (`title`, `subtitle`), `text`, `badge`, `button`, `kpi`, `list`, `form`, `banner`, `asset_slot`, `spacer`.
- **Technical Blueprint `asset_slots`** *(mảng vùng ảnh/art/3D chưa xác định)*:
  - Mỗi phần tử: `{"label": "Hero 3D Visual", "category": "AI ASSET" | "3D" | "PHOTO" | "ILLUSTRATION", "predicted_object": "Mô tả vật thể dự đoán...", "aspect_ratio": "16:9", "size_hint": "480x270"}`.
- **Declarative UI blocks (v1 tương thích ngược)**: `nav` (`{title, subtitle, back, right_action}`), `search`, `banner`, `chips`, `kpis`, `items`, `fields`, `qr_box`, `status_hero`, `sheet` / `modal`, `cta`, `tabs`, `active_tab`, `custom_images`.

### 2. Bản vá Delta (`patch.json` cho `apply-patch`)
- `upsert_flows`, `upsert_screens` (kèm `"flow_id"`), `remove_screen_ids`, `remove_flow_ids`.
- `screen_orders`: `{"<flow_id>": ["screen-1", "screen-new", "screen-2"]}` (**0 ảnh bị render lại**).
- `flow_order`: `["flow-1", "flow-2"]`.

## Input & Output
- **Input**: Active Spec từ `ai-workspace/specs/INDEX.md` (hoặc `--spec <path>`), Theme SSOT từ `.speedy/docs/themes/` (fallback `1.default`), và tùy chọn `live-grounding.json` từ Chrome HITL.
- **Output**:
  - Nếu không đổi UI: **`"Không có cập nhật giao diện specs lần này"`** (`status: "no_ui_changes"`).
  - Nếu có UI: `ai-workspace/reports/specs-view/<slug>/index.html` (+ `ai-workspace/reports/specs-view/index.html`), `storyboard.json`, `manifest.json` và thư mục ảnh `assets/<screen-id>-{app,tablet,pc}.{png|svg}`.

## Scope & Gate
- **Scope**: Read-only đối với mã nguồn ứng dụng, `ai-workspace/specs/` và `.speedy/`. Chỉ ghi file tạm vào `ai-workspace/tmp/` và xuất kết quả vào `ai-workspace/reports/specs-view/`.
- **HITL Gate**: Khi `existing_web_detected == true`, hỏi người dùng qua `ask_question` trước khi kết nối Chrome (`browser` subagent).
- **Audit**: Thuần trực quan hóa đặc tả nên miễn trừ mở phiên code flow.
