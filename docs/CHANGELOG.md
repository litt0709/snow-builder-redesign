# Changelog — SNOW Builder & Speedy DevKit

Mọi thay đổi quan trọng của SNOW Builder và gói sản phẩm Speedy DevKit tuân thủ chuẩn Semantic Versioning (`MAJOR.MINOR.PATCH`).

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
