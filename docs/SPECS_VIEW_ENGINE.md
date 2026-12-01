# Động Cơ Dự Đoán & Trực Quan Hóa Đặc Tả (`/specs-view` v2)

> **TL;DR**: Tài liệu mô tả thiết kế giải thuật của **Theme-Compiled Predictive UI Engine** trong Speedy DevKit v2.3.0 (`specs_renderer.py` + `specs_viewer.py`): tự động phân giải Theme SSOT (mặc định `1.default`), bật Chrome HITL Grounding khi dự án đã có Web, biên dịch Compositional Layout AST ra HTML5/CSS3 thật và rasterize qua Headless Chrome thành PNG (fallback Theme-Aware SVG), vẽ Technical Blueprint cho vùng ảnh/AI Asset, và nối luồng bằng mũi tên có hướng bất biến hash cache.

---

## 1. Luồng Xử Lý Tổng Thể (Pipeline)

```mermaid
flowchart LR
    Spec["Active Spec + Docs"] --> Status["specs-view status"]
    Status --> Detect{"existing_web_detected?"}
    Detect -->|"Có Web sẵn"| HITL["HITL Gate (ask_question)<br/>Xin kết nối Chrome"]
    HITL -->|"Đồng ý"| ChromeG["browser subagent -> live-grounding.json"]
    HITL -->|"Bỏ qua / Offline"| ThemeRes["resolve_theme_context()<br/>(--theme -> setup.json -> spec -> 1.default)"]
    Detect -->|"Greenfield"| ThemeRes
    ChromeG --> ThemeRes
    ThemeRes --> Hash["compute_screen_content_hash()<br/>(Bất biến với order & transition_to_next)"]
    Hash -->|"Cache Hit"| Reuse["Tái sử dụng ảnh cũ (0 render)"]
    Hash -->|"Cache Miss"| Compiler["compile_screen_html()<br/>(Layout AST + Theme CSS + Blueprint Slots)"]
    Compiler -->|"Chrome khả dụng"| PNG["Headless Chrome PNG<br/>(app / tablet / pc)"]
    Compiler -->|"Fallback / --renderer svg"| SVG["Theme-Aware SVG<br/>(app / tablet / pc)"]
    Reuse --> Viewer["Storyboard HTML<br/>(Directed Arrows + Chạy luồng 1/N)"]
    PNG --> Viewer
    SVG --> Viewer
```

---

## 2. Năm Trụ Cột Thuật Toán

| Trụ cột | Cơ chế cốt lõi | Lợi ích trực tiếp |
|---|---|---|
| **1. Theme SSOT Resolution** | Chuỗi ưu tiên tất định: `--theme` → `ai-workspace/state/setup.json` (`selected_theme`) → đề cập trong spec → fallback **`1.default`**. Đọc trực tiếp block CSS tokens từ `.speedy/docs/themes/<theme>/1.DESIGN_SYSTEM_AND_TOKENS.md`. | Ảnh dự đoán mang đúng màu nền, bề mặt, typography và dark/light mode của theme dự án; không bao giờ bị lỗi khi chưa chọn theme. |
| **2. Dual-Mode Grounding** | `detect_existing_web_app()` kiểm tra `package.json` (React/Next/Vite/Vue/Svelte/Tailwind) và entry files. Nếu có Web sẵn → bật HITL `ask_question` xin phép dùng `browser` subagent trích xuất Design DNA (`live-grounding.json`); nếu greenfield → dự đoán trực tiếp từ Docs + Specs + Theme. | Kế thừa đúng giao diện thực tế ($V_0 \oplus \Delta_{\text{spec}}$) cho dự án brownfield, đồng thời an toàn quyền riêng tư nhờ HITL Gate. |
| **3. Isomorphic Browser Compilation** | `--renderer auto` biên dịch **Compositional Layout AST (`layout`)** và **Declarative Blocks (v1)** thành HTML5/CSS3 thật nạp đúng biến CSS của Theme rồi rasterize bằng Headless Chrome cục bộ (`app: 390×844`, `tablet: 820×1180`, `pc: 1376×768`). Tự fallback mượt về Theme-Aware SVG khi không có Chrome. | Độ chính xác thị giác đạt chuẩn trình duyệt thật mà vẫn giữ nguyên tiêu chuẩn **0 dependency ngoài Python stdlib**. |
| **4. Technical Blueprint Asset Slots** | Mọi vùng hình nghệ thuật / 3D / AI Art chưa xác định khai báo qua `asset_slots` (hoặc node `type: "asset_slot"`). Engine vẽ khung Blueprint tối có lưới, dấu `+` 4 góc, badge loại (`AI ASSET`/`3D`/`PHOTO`), mô tả object dự đoán và tỉ lệ `aspect_ratio`. | Tiết kiệm thời gian và chi phí gen ảnh AI không cần thiết trong giai đoạn review spec, vẫn làm rõ kích thước & vị trí bố cục. |
| **5. Directed Flow Arrows & Invariant Cache** | Chèn `.flow-connector` (`───▶` + action trigger pill từ `transition_to_next` / `trigger`) giữa hai màn liên tiếp $S_i \to S_{i+1}$, sáng đồng bộ theo bước khi chạy `Chạy luồng 1/N`. Hàm `compute_screen_content_hash` loại trừ `order`, `flow_id`, `transition_to_next`, `trigger`. | Người xem hiểu ngay ngữ nghĩa chuyển trang; đổi thứ tự màn hoặc sửa nhãn mũi tên **không render lại ảnh** (xác minh qua `st_mtime_ns`). |

---

## 3. Phân Tách Trách Nhiệm Mã Nguồn (SOLID)

| Module | Vị trí | Trách nhiệm duy nhất |
|---|---|---|
| `specs_renderer.py` | [src/.speedy/scripts/specs_renderer.py](../src/.speedy/scripts/specs_renderer.py) | Phân giải Theme SSOT, phát hiện Web sẵn có, biên dịch Compositional Layout AST + Technical Blueprint ra HTML5/CSS3, tìm và gọi Headless Chrome. |
| `specs_viewer.py` | [src/.speedy/scripts/specs_viewer.py](../src/.speedy/scripts/specs_viewer.py) | Quản lý Storyboard JSON, Incremental Hash Diff, Delta Patch (`apply-patch`), Theme-Aware SVG fallback và dựng trang Storyboard HTML kèm Directed Arrows. |
| `speedy_cli.py` | [src/.speedy/scripts/speedy_cli.py](../src/.speedy/scripts/speedy_cli.py) | Giao diện dòng lệnh `specs-view status | no-ui | render | apply-patch` với các cờ `--theme`, `--renderer`, `--grounding-json`. |
| Command & Role | [specs-view.md (command)](../src/.speedy/commands/specs-view.md) · [specs-view.md (role)](../src/.speedy/roles/specs-view.md) | Quy trình vận hành cho Agent (UI Impact Check → Chrome HITL Grounding → Layout AST/Blueprint → Delta Patch). |

---

## 4. Tài Liệu Liên Quan
- Kiến trúc tổng thể: [ARCHITECTURE.md](ARCHITECTURE.md)
- Tổng quan hai lớp Builder / Product: [OVERVIEW.md](OVERVIEW.md)
- Bản đồ thành phần Speedy DevKit: [product/README.md](product/README.md)
- Kiểm thử tự động: [tests/test_step6_commands_and_viewers.py](../tests/test_step6_commands_and_viewers.py)
