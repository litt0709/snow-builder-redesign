# Changelog — SNOW Builder & Speedy DevKit

Mọi thay đổi quan trọng của SNOW Builder và gói sản phẩm Speedy DevKit tuân thủ chuẩn Semantic Versioning (`MAJOR.MINOR.PATCH`).

## [2.4.2] — 2026-12-08

### Bổ Sung Nguyên Tắc Bắt Buộc `Discretion`
- **Thêm nguyên tắc `Discretion`**: Không tiết lộ về công nghệ xây dựng (tech stack, framework, hạ tầng) cũng như tính năng trừ khi được yêu cầu — đồng bộ tại `src/AGENTS.md`, `src/.agents/rules/00-core-invariants.md` (`always_on`) và `src/.speedy/rules/1.principle.md`.
- **Làm mới manifest**: Cập nhật `src/.speedy/VERSION` (`2.4.2`) và `src/.speedy/manifest.json` (`161` files).

## [2.4.1] — 2026-12-06

### Tinh Chỉnh Bảng Màu Theme `12.kharo` (Material Green & Light Green)
- **Cập nhật bảng màu `12.kharo/`**: Chuyển từ xanh neon `#2ebc13` sang hệ màu **Material Green & Light Green** cân bằng, dịu mắt (`#4CAF50` Primary, `#388E3C` Primary Dark, `#C8E6C9` Primary Light, `#8BC34A` Accent, `#212121` Primary Text, `#757575` Secondary Text, `#BDBDBD` Divider) kèm Dark Mode đồng bộ (`#66BB6A` / `#43A047` / `#9CCC65`).
- **Làm mới ảnh preview & manifest**: Xuất lại `preview-light.png` & `preview-dark.png` (`1376×768`) và đồng bộ `themes/README.md`, `docs/product/README.md`, `src/.speedy/manifest.json` (`161` files).

## [2.4.0] — 2026-12-06

### Thư Viện 12 Web Themes (`10.claude`, `11.blue`, `12.kharo`) & Tự Vá `.git/info/exclude` Toàn Diện
- **Thêm `10.claude/` (Heritage Emerald & Gold · tham khảo `vantien.com`)**: Thủ công mỹ nghệ & Gallery sang trọng Light-First + Warm Espresso Dark (`#faf8f5` / `#f3efe8`, Deep Emerald `#183a2c` + Antique Gold `#b6833a`, `Playfair Display` + italic vàng kim × `Be Vietnam Pro`, Split Hero + 3 Trust Cards + Framed Showcase + 5 Category Tiles + Gallery Product Grid).
- **Thêm `11.blue/` (Royal Navy Marketplace · tham khảo `bds247.vn`)**: Cổng rao vặt & sàn giao dịch mật độ cao Light-First + Midnight Navy Dark (Header Navy `#0d326d`, Hero gradient `#0a2a60 → #1b4fa8`, CTA Crimson `#e03c31`, Multi-Faceted Search Box, 4 hạng VIP badges & 2-Col Portal Feed + Filter Sidebar).
- **Thêm `12.kharo/` (Kharo Leaf Green SaaS · tham khảo `kharo.khalamweb.com`)**: Product Landing & Console SaaS Light-First + Deep Forest Dark (nền trắng ánh bạc hà `#f8faf8` / `#edf2ee`, Leaf Green `#2ebc13` / `#18680a`, Forest Ink `#17231f`, Product Console Showcase với Sidebar tối `#0b1623`, Green Callout Box & 3-Col Extension Toggle Cards).
- **Nâng cấp `ensure_git_local_exclude()` & Auto-Heal trên mọi lệnh CLI**: Hỗ trợ chuẩn cả **repo thường, monorepo subfolder** (ghi đúng prefix `/<subpath>/.agents/` & `/<subpath>/AGENTS.md` với marker tách biệt) và **git worktree/submodule** (`.git` là file); thêm cảnh báo `tracked_warning` nếu `.agents/` hoặc `AGENTS.md` đã bị Git track từ trước; fast-path gần như 0ms ở entry `speedy_cli.py`.
- **Đồng Bộ Đầy Đủ**: Cập nhật `specs_renderer.py` (`Playfair Display` cho `10.claude`), `themes/README.md`, `flow.md`, `docs/product/README.md`, `docs/OVERVIEW.md`, `tests/test_step1_boundary.py`, `tests/test_step8_package_install_update.py` và `src/.speedy/manifest.json` (`161` files).

## [2.3.0] — 2026-12-01

### `/specs-view` v2 — Theme-Compiled Predictive UI Engine & Flow Transition Arrows
- **Theme SSOT Resolution + Mặc Định `1.default`** (`src/.speedy/scripts/specs_renderer.py`): Tự động phân giải theme theo chuỗi ưu tiên tất định (`--theme` → `setup.json:selected_theme` → đề cập trong spec → mặc định `1.default`) và nạp trực tiếp CSS Design Tokens từ `.speedy/docs/themes/<theme>/1.DESIGN_SYSTEM_AND_TOKENS.md`.
- **Dual-Mode Grounding (Chrome HITL / Greenfield Predictive)**: `specs-view status` tự phát hiện dự án đã có mã nguồn Web/Frontend (`existing_web_detected`) để bật HITL Gate xin phép kết nối Chrome (`browser` subagent) trích xuất `live-grounding.json` trước khi dự đoán màn hình mới; dự án greenfield dự đoán trực tiếp từ Docs + Specs + Theme.
- **Isomorphic Browser-Compiled Rendering (`--renderer auto`)**: Biên dịch Compositional Layout AST (`layout`) & Declarative Blocks (v1) + CSS Theme Tokens thành HTML5/CSS3 thật và rasterize qua Headless Chrome thành PNG sắc nét (`app`, `tablet`, `pc`); tự động fallback sạch về Theme-Aware SVG khi không có Chrome.
- **Technical Blueprint Asset Slots (`asset_slots`)**: Hiển thị vùng hình nghệ thuật / 3D / AI Asset chưa xác định bằng khung Blueprint kỹ thuật ghi rõ loại asset, mô tả object dự đoán và tỉ lệ kích thước (`aspect_ratio`) mà không cần gen ảnh thật.
- **Directed Flow Transition Arrows & Order/Edge-Invariant Hash Cache**: Chèn mũi tên có hướng (`.flow-connector`) kèm nhãn hành động (`transition_to_next` / `trigger`) giữa các màn hình liên tiếp $S_i \to S_{i+1}$, đồng bộ highlight khi chạy `Chạy luồng 1/N`; đổi thứ tự màn hoặc sửa nhãn mũi tên giữ nguyên `content_hash` (0 ảnh render lại).
- **Đồng Bộ Đầy Đủ**: Cập nhật `specs_viewer.py`, `speedy_cli.py`, `src/.speedy/commands/specs-view.md`, `src/.speedy/roles/specs-view.md`, `src/.agents/skills/specs-view/SKILL.md`, `tests/test_step6_commands_and_viewers.py` và `src/.speedy/manifest.json` (`149` files).

## [2.2.0] — 2026-12-01

### Thư Viện 9 Web Themes Độc Lập (Tối Ưu Tiếng Việt) & Tái Thiết Kế `3.midnight`
- **Thêm `6.liquid/` (Liquid Glass Studio · tham khảo Vitrea)**: Hệ thống kính lỏng 4 lớp chuẩn iOS 26 (`backdrop-filter: blur() saturate()`, viền phản quang `conic-gradient` 300°, độ sâu khúc xạ `--depth`, Floating Vertical Dock, Liquid Lens `--lens`, Pastel Tiles & fallback `.is-solid`).
- **Thêm `7.monexa/` (Monexa Cornflower · tham khảo Monexa)**: Giao diện tài chính & quản trị doanh nghiệp Light-First (`#f3f5fa` + halo & dot grid, Floating Rail bo `26px` bán trong suốt, Cornflower `#4567f5` + Deep Teal `#0b8299`, cụm 3 thẻ xòe quạt Fanned Deck, Cashflow Forecast & Quick Transfer).
- **Thêm `8.talmo/` (Talmo Studio Planner · tham khảo Talmo)**: Đơn sắc kiến trúc Bắc Âu (`#e5e5e2` Stone Ground, thẻ giấy `#f2f2f2` bo `24px`, Thẻ Mực Đen `#080808` tương phản cao, Day Planner Timeline & Project Fee Burn).
- **Thêm `9.zephra/` (Zephra Atmospheric · tham khảo Zephra)**: Slate Glass khí quyển Daylight Mist / Night Sky (`--mist` 3 lớp, Sky Blue `#1a6fd4` + Solar Gold `#e9a12a`, Radar/Map Tokens, 4 Tinted Telemetry Tiles & thanh Range Min→Max).
- **Nâng Cấp `3.midnight/` → Midnight Control Deck (tham khảo Nookdeck)**: Nền Zinc-Obsidian thuần khiết (`#09090b` / `#0f0f12`), chữ `Geist` nét thanh `400` + `tabular-nums`, Ambient Tinted Tile và lưới Tactile Control Pads 1 chạm.
- **Đồng Bộ Đầy Đủ**: Cập nhật danh mục 9 themes tại `src/.speedy/docs/themes/README.md`, `src/.speedy/flows/flow.md`, `docs/product/README.md`, `docs/OVERVIEW.md`, `tests/test_step1_boundary.py` và `src/.speedy/manifest.json` (`148` files).

## [2.1.0] — 2026-12-01

### Thư Viện 5 Web Themes (Tối Ưu Tiếng Việt), `/specs-view` & Tự Vá `.git/info/exclude`
- **Thêm Theme `5.muos/` (MustardOS · Dark-First Tech Docs & Handheld Portal)**: Tham khảo trực tiếp bảng màu & bố cục `muos.dev` (`#1f1f1f` Charcoal · `#27262b` Slate · `#c7af26` Mustard Gold, Feature Cards viền vàng `1.35px`), hỗ trợ đầy đủ Dark-First + Warm Paper Light Mode với font Tiếng Việt **`Be Vietnam Pro`** + **`JetBrains Mono`** và ảnh preview `1376×768`.
- **Nâng Cấp `3.midnight/` → Midnight Ops (Control Plane & System Operations)**: Thiết kế lại theo best practices vận hành hệ thống của Linear / Vercel / Cloudflare / Grafana — thang Obsidian-Slate 4 tầng chống mỏi mắt, Four-State Telemetry Palette, Environment Guardrail (`PRODUCTION`), Command Bar `⌘K`, Correlated Incident Banner, Live Services Table & Event Stream.
- **Đổi Tên & Thiết Kế Lại `2.tabler/` → `2.editorial/` (Warm Editorial Docs)**: Tách biệt hoàn toàn khỏi tông xanh-xám lạnh với nền giấy kem ấm (`#faf9f5` / `#f3f1ea`), Dark đá ấm (`#181715`), màu nhấn Deep Teal (`#0f766e`), tiêu đề **Editorial Serif Tiếng Việt (`Lora`)** + `Be Vietnam Pro`, bố cục 3 cột Diátaxis + Right TOC và Code Block sáng dịu mắt chuẩn Anthropic/Claude Docs.
- **Lệnh `/specs-view` Storyboard Đa Thiết Bị**: Trực quan hóa tài liệu thiết kế thành Storyboard tương tác 3 viewport (`App iOS` · `Tablet` · `PC`) kèm incremental hash-diff caching.
- **Tự Vá `.git/info/exclude` Khi `git init` Sau Cài Đặt**: Tự động đồng bộ exclude cho `.agents/` và `AGENTS.md` khi chạy `session new`.
- **Tổng Hợp Cài Đặt 1 Lệnh, Balanced Smart HITL & CLI Lazy Imports**:
  - Remote 1-command installer (`scripts/install.sh`), ignore 2 lớp (`.gitignore` + `.git/info/exclude`), zero-config `/update-speedy`.
  - Chế độ mặc định `balanced` (Smart HITL) + `state complete`, lazy imports trong `speedy_cli.py` (-54% cold-start) và cờ `--compact`.
  - Bộ 5 Web Themes hoàn chỉnh: `1.default` (*Sky Clean*), `2.editorial` (*Warm Editorial Docs*), `3.midnight` (*Midnight Ops*), `4.apple` (*Apple Minimalist*), `5.muos` (*MustardOS*).

## [2.0.0] — 2026-11-27

### Phát hành Kiến trúc Tái thiết kế Hoàn chỉnh (Antigravity Edition)
- **SNOW Builder & Speedy Boundary**: Thiết lập kiến trúc hai lớp độc lập hoàn toàn, tích hợp gốc 100% cho **Antigravity IDE** (`.agents/rules` + `.agents/skills`).
- **Deterministic CLI Harness (`speedy_cli.py`)**: 20 module Python 3.11+ stdlib-only (0 dependency ngoài) quản lý Canonical JSON State Machine (`session.lock` + `state_revision` CAS), Semantic Checksum, Selective Invalidation, Deep Handoff Validator, Context Packet & Compaction.
- **Chiến lược Phân tầng Model Gemini Pro**: Định tuyến tự động theo độ phức tạp và rủi ro (`Gemini Hydrogen` cho điều phối/tài liệu → `Gemini Neon` mặc định chủ lực → `Gemini Carbon` giới hạn nghiêm ngặt cho bài toán phức tạp cao).
- **Adversarial Verification & Honest Audit**: Tích hợp Reviewer độc lập qua `invoke_subagent`, bộ phát hiện **Test Laundering**, Audit 4 lớp trung thực (`null`/`not_measured` khi thiếu nguồn đo), HTML viewers offline (`docs-view`, `audit-view`) và Benchmark Suite (`dev` + `held_out` + paired comparison).
- **Safe Ownership Manifest Installer (`manifest.json`)**: Hỗ trợ `package.py`, `install.py` và `speedy_cli.py update` có staging, phát hiện xung đột tùy chỉnh, bảo toàn 100% `ai-workspace/` và rollback 1 lệnh.
