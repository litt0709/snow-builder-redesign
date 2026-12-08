# Bản Đồ Sản Phẩm Speedy DevKit (`src/`)

> **TL;DR**: Tài liệu ánh xạ toàn bộ kiến trúc, thành phần, **12 slash commands**, **10 vai trò**, **12 bộ Web Themes**, engine **`/specs-view` v2 (Theme-Compiled Predictive UI)** và cơ chế vận hành **Balanced AI-DD (Smart HITL)** của **Speedy DevKit** (`src/`) — gói sản phẩm độc lập 100% dành cho **Antigravity (App / CLI / IDE)**.

---

## 1. Phân Vùng Trách Nhiệm Trong `src/`

| Đường dẫn trong `src/` | Quyền sở hữu | Vai trò khi cài sang dự án ứng dụng |
|---|---|---|
| `AGENTS.md` | Kit-owned *(hỏi trước khi ghi đè nếu user đã sửa)* | Entry-point router, bảng Nguyên tắc cốt lõi (User Primacy, Simple Responses, SSOT, Balanced AI-DD, 11 Anti-Patterns), phân tầng Gemini và bảng **12 slash commands** |
| `.agents/rules/` | Kit-owned | Rule `always_on` siêu gọn (`00-core-invariants.md`) và 2 rule `glob` (`10-session-context.md`, `20-docs-boundary.md`) |
| `.agents/skills/` | Kit-owned | **12 slash commands ngắn gọn** (`/flow`, `/specs`, `/specs-view`, `/analyst`, `/docs`, `/docs-view`, `/audit-view`, `/refresh-rule`, `/refresh-style`, `/cleanup`, `/repomap`, `/update-speedy`) — nguồn duy nhất, không trùng lặp legacy workflows |
| `.speedy/VERSION`, `.speedy/manifest.json` | Kit-owned | Phiên bản SemVer (`2.4.2`) và danh mục SHA-256 (`161` files) kiểm soát xung đột cài đặt/cập nhật & dọn file obsolete |
| `.speedy/roles/` | Kit-owned | SSOT hợp đồng **10 vai trò** (`orchestrator`, `specs`, `specs-view`, `analyst`, `architect`, `implementer`, `reviewer`, `tester`, `docs-manager`, `writer`) |
| `.speedy/flows/` | Kit-owned | Kịch bản **5 chế độ** (`setup`, `feature`, `fix`, `simple`, `verify`) tối ưu cho `balanced` Smart HITL và `state complete` |
| `.speedy/commands/` | Kit-owned | Đặc tả chi tiết **12 lệnh người dùng** và 2 template chuẩn (`hitl-template.md`, `audit-lifecycle.md`) |
| `.speedy/rules/` | Kit-owned | Bộ luật lõi AI-DD (`1.principle.md` với 5 Subsystems + 11 Anti-Patterns → `2.framework.md` → `3.orchestration-flow.md` → `4.logs.md` → `5.testing.md`) |
| `.speedy/docs/themes/` | Kit-owned | Thư viện **12 bộ Web Design Systems** hỗ trợ Light & Dark Mode kèm ảnh preview (`1.default` .. `12.kharo`) |
| `.speedy/schemas/` & `.speedy/config/` | Kit-owned | JSON Schema hợp đồng, cấu hình `balanced` mặc định + phân tầng Gemini (`Hydrogen` / `Neon` / `Carbon`) và `source.json` |
| `.speedy/scripts/` | Kit-owned | Lõi Python 3.11+ stdlib CLI deterministic (`speedy_cli.py` với **Lazy Imports**, `--compact`, `state complete`, `specs_renderer.py`, `specs_viewer.py`, `installer_core.py`) |
| `ai-workspace/` | **User Runtime (Preserved 100%)** | Bộ nhớ vận hành dự án (`specs/`, `docs/`, `plans/`, `sessions/`, `state/`, `audit/`, `logs/`, `reports/`, `tmp/`, `.env.example`) — **không bao giờ bị xóa/ghi đè khi update** |

---

## 2. Thư Viện Web Themes Dựng Sẵn (`.speedy/docs/themes/`)

Khi chạy `/flow` lần đầu trên dự án Web, Speedy tự quét `.speedy/docs/themes/` và bật `ask_question` để người dùng chọn mẫu:

| Thư mục | Tên mẫu | Đặc trưng thiết kế | Chế độ màu |
|---|---|---|---|
| `1.default/` | **Sky Clean & Soft Elevation** | Sáng thoáng Light-First (Sky Blue `#0284c7`, nền `#f1f5f9`, thẻ trắng viền rõ, Collapsible Sidebar) + Dark Deep Navy Cyan | Light-First + Dark Mode |
| `2.editorial/` | **Warm Editorial Docs** | Web tài liệu tra cứu chuẩn Anthropic/Claude Docs (giấy kem ấm `#faf9f5`, Dark đá ấm `#181715`, Deep Teal `#0f766e`, tiêu đề Serif Tiếng Việt `Lora` + `Be Vietnam Pro`, bố cục 3 cột Diátaxis + TOC phải & Code Block sáng dịu mắt) | Light-First + Warm Dark |
| `3.midnight/` | **Midnight Control Deck** | Dark-first Zinc-Obsidian chuẩn Nookdeck (`#09090b` / `#0f0f12`), Glanceable Readout, Ambient Tinted Tile, Tactile Control Pads 1 chạm & Live Services (`Geist` + `Be Vietnam Pro`) | Dark-First + Crisp Snow Light |
| `4.apple/` | **Apple Minimalist & Storefront** | Tinh khiết chuẩn Apple.com (`#ffffff` / `#f5f5f7`, Apple Blue `#0071e3`, tiêu đề 2 tông màu, Sticky Split Configurator, thẻ chọn viền `2px` & nút Full-Pill) | Light-First + Dark OLED |
| `5.muos/` | **MustardOS (Tech Docs & Hub)** | Dark-first Charcoal (`#1f1f1f` / `#27262b`), sắc nhấn Mustard Gold (`#c7af26`), Feature Card viền vàng `1.35px`, Sidebar Docs & font Tiếng Việt `Be Vietnam Pro` + `JetBrains Mono` | Dark-First + Light Mode |
| `6.liquid/` | **Liquid Glass Studio** | Kính lỏng chuẩn iOS 26 / Vitrea (viền phản quang `conic-gradient` 300°, độ sâu `--depth`, Floating Dock, Liquid Lens `--lens`, Pastel Tiles & `.is-solid` fallback) | Dark-First + Frosted Light |
| `7.monexa/` | **Monexa Cornflower** | Tài chính & quản trị doanh nghiệp chuẩn Monexa (nền `#f3f5fa` + halo/dot grid, Floating Rail `26px`, Cornflower `#4567f5` + Deep Teal `#0b8299`, 3-Card Fanned Deck & Cashflow Forecast) | Light-First + Dark Mode |
| `8.talmo/` | **Talmo Studio Planner** | Đơn sắc kiến trúc Bắc Âu chuẩn Talmo (nền đá `#e5e5e2`, thẻ giấy `#f2f2f2`, Thẻ Mực Đen `#080808`, Day Planner Timeline & Fee Burn) | Light-First + Obsidian Dark |
| `9.zephra/` | **Zephra Atmospheric** | Slate Glass khí quyển chuẩn Zephra (sương mù `--mist`, Sky Blue `#1a6fd4` + Solar Gold `#e9a12a`, Radar/Map Tokens & 4 Tinted Telemetry Tiles) | Light-First + Night Sky Dark |
| `10.claude/` | **Heritage Emerald & Gold** | Thủ công mỹ nghệ & Gallery cao cấp chuẩn Văn Tiến (nền kem ấm `#faf8f5`, Deep Emerald `#183a2c` + Antique Gold `#b6833a`, `Playfair Display` + `Be Vietnam Pro`, Split Hero + 3 Trust Cards & Gallery Product Grid) | Light-First + Warm Espresso Dark |
| `11.blue/` | **Royal Navy Marketplace** | Cổng rao vặt & sàn giao dịch chuẩn BDS247 (Header Navy `#0d326d`, Hero gradient Royal Blue, CTA Crimson `#e03c31`, Multi-Faceted Search Box, 4 hạng VIP badges & 2-Col Portal Feed) | Light-First + Midnight Navy Dark |
| `12.kharo/` | **Kharo Material Green SaaS** | Product Landing & Console SaaS chuẩn Kharo phối **Material Green & Light Green** (`#4caf50` / `#388e3c` / `#8bc34a` / `#c8e6c9`, Charcoal `#212121`, Dark Console Showcase `#0b1623` & Extension Toggle Cards) | Light-First + Deep Forest Dark |

---

## 3. Cơ Chế Cài Đặt 1 Lệnh, Ignore 2 Lớp & Cập Nhật `/update-speedy`

- **Cài đặt 1 lệnh**: `curl -fsSL https://raw.githubusercontent.com/litt0709/snow-builder-redesign/main/scripts/install.sh | bash` (ưu tiên tag `speedy-vX.Y.Z`, fallback nhánh `main`).
- **Ignore 2 lớp an toàn cho cả Git lẫn Antigravity**:
  - `.gitignore`: chỉ ghi `/.speedy/` và `/ai-workspace/`.
  - `.git/info/exclude`: ghi `/.agents/` và `/AGENTS.md` để Git không push nhầm nhưng Antigravity vẫn quét đầy đủ slash commands.
- **Zero-Config `/update-speedy`**: Lưu nguồn vào `.speedy/config/source.local.json` (nằm ngoài `manifest.json`), hỗ trợ backup & rollback nguyên trạng 1 lệnh.
