# Kế hoạch — Bổ Sung 3 Bộ Web Themes (`10.claude`, `11.blue`, `12.kharo`)

- **Session ID**: `2026-12-06-add-themes-claude-blue-kharo-683bf5`
- **Ngày**: `2026-12-06`
- **Mục tiêu**: Xây dựng 3 bộ Web Design System độc lập trong `src/.speedy/docs/themes/` dựa trên khảo sát trực tiếp bằng Headless Chrome từ 3 trang mẫu thật:
  1. `10.claude/` — **Heritage Emerald & Gold** (tham khảo `https://vantien.com/`)
  2. `11.blue/` — **Royal Navy Marketplace** (tham khảo `https://bds247.vn/`)
  3. `12.kharo/` — **Kharo Leaf Green SaaS** (tham khảo `https://kharo.khalamweb.com/`)

## Tiêu chí nghiệm thu (AC)
- `AC-001`: Mỗi thư mục `10.claude/`, `11.blue/`, `12.kharo/` có đủ 4 file chuẩn: `1.DESIGN_SYSTEM_AND_TOKENS.md`, `2.LAYOUT_AND_TEMPLATES.md`, `preview-light.png`, `preview-dark.png`.
- `AC-002`: Mỗi theme hỗ trợ đầy đủ **Light Mode** và **Dark Mode**, tuân thủ Strict 6-Level Type Scale, Spacing Floor, Tailwind v4 `@layer`, Brand Logo + Favicon và Tooltip chuẩn trong `src/.speedy/docs/themes/README.md`.
- `AC-003`: Token màu sắc, font chữ, bố cục và component đặc trưng tái hiện trung thực Design DNA trích xuất từ 3 trang mẫu (`vantien.com`, `bds247.vn`, `kharo.khalamweb.com`).
- `AC-004`: Đồng bộ danh mục 12 themes tại `src/.speedy/docs/themes/README.md`, `src/.speedy/flows/flow.md`, `docs/product/README.md`, `docs/OVERVIEW.md`, `tests/test_step1_boundary.py` và `src/.speedy/manifest.json`.
- `AC-005`: `specs_renderer.py` tự động nhận diện cả 3 theme mới (`list_available_themes` trả 12 themes) và toàn bộ bộ test `unittest discover -s tests` PASS 100%.
