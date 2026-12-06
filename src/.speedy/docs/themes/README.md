# Speedy Web Themes Library (`.speedy/docs/themes/`)

Thư mục này chứa các bộ **Design System & Layout Template** dựng sẵn dành cho dự án Web (hỗ trợ đầy đủ **Light Mode** và **Dark Mode**). Khi chạy `/flow` lần đầu để dựng dự án Web, Speedy sẽ tự động quét các thư mục con tại đây và bật **HITL Gate (`ask_question`)** để người dùng chọn mẫu áp dụng.

## 1. Danh Sách Mẫu Hiện Có

| Thư mục | Tên mẫu | Phong cách | Ảnh xem trước | Hỗ trợ chế độ |
|---|---|---|---|---|
| `1.default/` | **Sky Clean & Soft Elevation** | Sáng thoáng Light-First (nền `#f1f5f9`, thẻ trắng viền rõ, Sky Blue `#0284c7`), Dark Mode Deep Navy + Sky Cyan (`#38bdf8`), Collapsible Sidebar `240px → 70px` | [preview-light.png](1.default/preview-light.png) · [preview-dark.png](1.default/preview-dark.png) | **Light-First + Dark Mode** |
| `2.editorial/` | **Warm Editorial Docs** | Web tài liệu tra cứu chuẩn Anthropic/Claude Docs × Notion (giấy kem ấm `#faf9f5` / `#f3f1ea`, Dark đá ấm `#181715`, Deep Teal `#0f766e`, tiêu đề Serif Tiếng Việt `Lora` + `Be Vietnam Pro`, bố cục 3 cột Diátaxis + TOC phải & Code Block sáng dịu mắt) | [preview-light.png](2.editorial/preview-light.png) · [preview-dark.png](2.editorial/preview-dark.png) | **Light-First + Warm Dark** |
| `3.midnight/` | **Midnight Control Deck** | Dark-first Zinc-Obsidian chuẩn Nookdeck (`#09090b` / `#0f0f12` / `#26262b`), nút đảo ngược tương phản `#fafafa`, Glanceable Clock/KPI, Ambient Tinted Tile, **Tactile Control Pads 1 chạm** & Live Services (`Geist` + `Be Vietnam Pro` + `JetBrains Mono`) | [preview-light.png](3.midnight/preview-light.png) · [preview-dark.png](3.midnight/preview-dark.png) | **Dark-First + Crisp Snow Light** |
| `4.apple/` | **Apple Minimalist & Storefront** | Tinh khiết chuẩn Apple.com (`#ffffff` / `#f5f5f7`, Apple Blue `#0071e3`, tiêu đề 2 tông màu, Sticky Split Configurator, thẻ chọn viền `2px` & nút Full-Pill; Dark OLED `#000000`) | [preview-light.png](4.apple/preview-light.png) · [preview-dark.png](4.apple/preview-dark.png) | **Light-First + Dark OLED** |
| `5.muos/` | **MustardOS (Tech Docs & Hub)** | Dark-first Charcoal (`#1f1f1f` / `#27262b` / `#302d36`), sắc nhấn Mustard Gold (`#c7af26` / `#e2bf0e`), Feature Card viền vàng `1.35px`, Sidebar Docs + Search & font Tiếng Việt `Be Vietnam Pro` + `JetBrains Mono` | [preview-light.png](5.muos/preview-light.png) · [preview-dark.png](5.muos/preview-dark.png) | **Dark-First + Light Mode** |
| `6.liquid/` | **Liquid Glass Studio** | Kính lỏng chuẩn iOS 26 / Vitrea (`backdrop-filter: blur() saturate()`, viền phản quang `conic-gradient` 300°, độ sâu khúc xạ `--depth`, Floating Dock, Liquid Lens `--lens`, Pastel Tiles & `.is-solid` fallback; `Be Vietnam Pro` + `JetBrains Mono`) | [preview-light.png](6.liquid/preview-light.png) · [preview-dark.png](6.liquid/preview-dark.png) | **Dark-First + Frosted Light** |
| `7.monexa/` | **Monexa Cornflower** | Tài chính & quản trị doanh nghiệp chuẩn Monexa (nền `#f3f5fa` + halo & dot grid, Floating Rail bo `26px` bán trong suốt, Cornflower `#4567f5` + Deep Teal `#0b8299`, **3-Card Fanned Deck**, Cashflow Forecast & Quick Transfer; `Be Vietnam Pro` + `JetBrains Mono`) | [preview-light.png](7.monexa/preview-light.png) · [preview-dark.png](7.monexa/preview-dark.png) | **Light-First + Dark Mode** |
| `8.talmo/` | **Talmo Studio Planner** | Đơn sắc kiến trúc Bắc Âu chuẩn Talmo (nền đá bê tông `#e5e5e2`, thẻ giấy mờ `#f2f2f2` bo `24px`, **Thẻ Mực Đen `#080808`** tương phản cao, Day Planner Timeline, Fee Burn & phân loại bộ môn 3 sắc độ xám; `Be Vietnam Pro` + `JetBrains Mono`) | [preview-light.png](8.talmo/preview-light.png) · [preview-dark.png](8.talmo/preview-dark.png) | **Light-First + Obsidian Dark** |
| `9.zephra/` | **Zephra Atmospheric** | Slate Glass khí quyển chuẩn Zephra (nền sương mù `--mist` `#dce4ea` / `#0a0e11`, ánh sáng Sky Blue `#1a6fd4` + Solar Gold `#e9a12a`, Hero Readout `62px`, Radar/Map Tokens, 4 Tinted Telemetry Tiles & thanh Range Min→Max; `Be Vietnam Pro` + `JetBrains Mono`) | [preview-light.png](9.zephra/preview-light.png) · [preview-dark.png](9.zephra/preview-dark.png) | **Light-First + Night Sky Dark** |
| `10.claude/` | **Heritage Emerald & Gold** | Thủ công mỹ nghệ & Gallery sang trọng chuẩn Văn Tiến (nền giấy kem ấm `#faf8f5` / `#f3efe8`, Deep Emerald `#183a2c` + Antique Gold `#b6833a`, tiêu đề Serif `Playfair Display` + italic vàng kim, 3 Trust Cards, Framed Showcase + Floating Contact Bar & 5 Category Tiles; `Be Vietnam Pro`) | [preview-light.png](10.claude/preview-light.png) · [preview-dark.png](10.claude/preview-dark.png) | **Light-First + Warm Espresso Dark** |
| `11.blue/` | **Royal Navy Marketplace** | Cổng rao vặt & sàn giao dịch mật độ cao chuẩn BDS247 (Header Navy `#0d326d`, Hero gradient `#0a2a60 → #1b4fa8`, CTA Crimson `#e03c31`, Multi-Faceted Search Box, 4 hạng VIP badges & 2-Column Portal Feed + Filter Sidebar; `Be Vietnam Pro` + `tabular-nums`) | [preview-light.png](11.blue/preview-light.png) · [preview-dark.png](11.blue/preview-dark.png) | **Light-First + Midnight Navy Dark** |
| `12.kharo/` | **Kharo Material Green SaaS** | Trang giới thiệu phần mềm & bảng quản trị SaaS chuẩn Kharo phối bảng màu **Material Green & Light Green** dịu mắt (nền `#f7faf7` / `#edf5ee`, Primary `#4caf50`, Dark `#388e3c`, Accent `#8bc34a`, Charcoal `#212121`, Product Console Showcase với Sidebar tối `#0b1623` & Extension Toggle Cards; `Be Vietnam Pro`) | [preview-light.png](12.kharo/preview-light.png) · [preview-dark.png](12.kharo/preview-dark.png) | **Light-First + Deep Forest Dark** |

---

## 2. Quy Tắc Bất Biến Về UI/UX, Typography, Spacing, Favicon & Tooltip (Áp Dụng Cho Mọi Theme)

Để giao diện dựng ra luôn thoáng, sắc nét, không bị dính chữ hay thiếu nhận diện thương hiệu, `Architect` và `Implementer` **BẮT BUỘC** tuân thủ 6 chốt chặn sau:

### 2.1. Strict 6-Level Type Scale (Cấm cỡ chữ lẻ như `10.5px`, `11.5px`, `13.5px`)
Chỉ sử dụng đúng **6 bậc cỡ chữ chuẩn** sau để đảm bảo nhịp điệu đồng đều trên toàn bộ ứng dụng:

| Bậc | Cỡ chữ | `line-height` | `font-weight` | `letter-spacing` | Phạm vi sử dụng |
|---|---|---|---|---|---|
| `xs` (Micro) | `12px` (`0.75rem`) | `1.4` | `500–600` | `0.02em` (hoặc `0.06em` nếu uppercase) | Badge, pretitle, timestamp *(cấm nhỏ hơn `12px` cho nội dung đọc)* |
| `sm` (Secondary) | `14px` (`0.875rem`) | `1.55` | `400–500` | `0` | Nhãn form, bảng dữ liệu, metadata, nút nhỏ, menu item |
| `base` (Body) | `15px–16px` (`0.9375rem–1rem`) | `1.6` | `400` | `0` | Văn bản đọc chính, mô tả, nội dung chính *(chống cảm giác chữ quá bé)* |
| `lg` (Card Title) | `18px` (`1.125rem`) | `1.35` | `600` | `-0.01em` | Tiêu đề Card, tiêu đề nhóm section, modal title |
| `xl` (Page Title) | `24px` (`1.5rem`) | `1.3` | `700` | `-0.015em` | Tiêu đề chính của trang (`h1`) |
| `2xl` (Hero / KPI) | `28px–32px` (`1.75rem–2rem`) | `1.2` | `700` | `-0.02em` | Hero banner, con số KPI nổi bật (`font-variant-numeric: tabular-nums`) |

- **Tối ưu Tiếng Việt có dấu**: Tuyệt đối giữ `letter-spacing: 0` cho mọi chữ `< 20px` (Body, Button, Input, Table, Label) và `line-height >= 1.5` để dấu thanh (`ệ`, `ộ`, `ử`) không bao giờ dính sát nhau.

### 2.2. Sàn Khoảng Thở Tối Thiểu (Spacing Floor — Chống Dính & Bí Bách)
- **Page Container**: `padding-inline: 24px` (mobile `16px`), khoảng cách giữa các section lớn **`>= 32px`** (`gap: 32px` / `space-y-8`).
- **Card & Panel**: Padding bên trong **`20px–24px`** (`p-5` / `p-6`); khoảng cách giữa các card **`16px–20px`** (`gap-4` / `gap-5`); khoảng cách tiêu đề ↔ mô tả phụ **`6px–8px`**.
- **Button & Input (Touch & Click Ergonomics)**: Chiều cao tối thiểu **`40px`** (`min-height: 40px`); padding nút **`10px 18px`**; padding ô input **`10px 14px`**; khoảng cách icon ↔ chữ **`8px`** (`gap: 8px`).
- **Data Table**: Padding từng ô tối thiểu **`12px 16px`**, chiều cao hàng tối thiểu **`48px`**.

### 2.3. Tailwind CSS v4 Cascade Guardrail (Tránh Mất Padding/Margin)
- Khi dùng **Tailwind CSS v4** (`@import "tailwindcss";`), **BẮT BUỘC** bọc toàn bộ reset (`html, body`) trong `@layer base { ... }` và bọc các class dùng chung (`.btn`, `.card`, `.input`) trong `@layer components { ... }`.
- **Cấm** viết CSS unlayered đặt `padding`/`margin` cố định lên component class (vì CSS unlayered ghi đè `@layer utilities` khiến `p-6`, `px-4`, `mb-6` của Tailwind bị vô hiệu hóa!).

### 2.4. Brand Logo & Website Favicon (Bắt Buộc Cho Mọi Dự Án Web)
Khi dựng mới hoặc cập nhật khung ứng dụng Web (app shell), **TUYỆT ĐỐI KHÔNG ĐƯỢC QUÊN** tạo đồng bộ cả **Brand Logo** (trên Navbar/Sidebar) và **Favicon** (biểu tượng tab trình duyệt).

- **4 Nguyên tắc thiết kế Icon / Favicon chuẩn**:
  1. **Dễ vẽ & Tối giản (Simple Geometry)**: Chỉ kết hợp tối đa **2–3 hình khối hình học cơ bản** (hình tròn, đường cong, thanh sóng, góc gấp...) trên khung vuông `viewBox="0 0 32 32"` hoặc `0 0 64 64` (SVG vector thuần, nét rõ `stroke-width >= 2`).
  2. **Dễ nhớ & Sắc nét ở `16×16px`**: Hình bóng (silhouette) phải nhận diện ngay trên tab trình duyệt siêu nhỏ; **cấm** nhồi chữ nhỏ, chi tiết phức tạp hoặc ảnh mờ.
  3. **Đẹp & Đồng bộ Theme (Dual-Contrast)**: Dùng nền badge bo góc tròn (`rx="8"` trên khung `32×32`) theo màu `--color-primary` kết hợp biểu tượng tương phản cao (trắng/sáng) ở giữa để nổi bật rõ trên **cả tab trình duyệt Light Mode lẫn Dark Mode**.
  4. **Có ý nghĩa gắn với nghiệp vụ Service**: Biểu tượng phải gợi nhớ trực tiếp công dụng cốt lõi của dịch vụ (ví dụ: *Audiobook* → sách mở + sóng âm; *Analytics* → cột tăng trưởng; *Chat* → bong bóng thoại; *Security* → khiên + dấu kiểm) và **đồng bộ 100%** với Brand Logo trên Navbar.
- **Deliverables kỹ thuật bắt buộc**:
  - Tạo file `public/favicon.svg` (hoặc `app/icon.svg` với Next.js App Router) chứa mã SVG vector sạch, tự đủ. Tạo thêm `apple-touch-icon` / PNG fallback nếu framework hỗ trợ.
  - Gắn đầy đủ thẻ trong `index.html` hoặc root layout (`<head>` / `metadata.icons`):
    - `<link rel="icon" type="image/svg+xml" href="/favicon.svg" />`
    - `<link rel="apple-touch-icon" href="/favicon.svg" />` *(hoặc `/apple-touch-icon.png`)*
    - `<meta name="theme-color" content="<màu --color-primary hoặc --color-bg>" />`

### 2.5. Tooltip Chuẩn (Gọn Nhẹ & Đúng Chỗ)
- **Bắt buộc gắn Tooltip cho**: mọi **nút chỉ có icon** (đổi Light/Dark, Copy, Edit/Delete trên bảng, nút thu gọn Sidebar, điều khiển Player), **mục menu khi Sidebar ở trạng thái thu gọn (`70px`)**, **văn bản bị cắt `...`** (`truncate` / `line-clamp`), và **thuật ngữ/KPI viết tắt** cần giải thích ngắn.
- **Không lạm dụng**: Không gắn tooltip cho nút đã có nhãn chữ rõ ràng, không giấu thông tin bắt buộc phải đọc trên Mobile (không có hover), và không nhồi nội dung dài (dùng Popover/Modal thay thế).
- **Cách triển khai & Style tương phản ngược (Inverted Contrast)**:
  - Tránh dùng `title="..."` mặc định của trình duyệt (trễ ~1s, không đồng bộ Dark Mode). Dùng Tooltip của UI kit đang cài (Radix/Shadcn/Bootstrap) hoặc 1 component `<Tooltip>` tái sử dụng gọn nhẹ kèm `aria-label`.
  - *Light Mode*: nền tối (`#0f172a` / `#1d1d1f`), chữ `#ffffff` · *Dark Mode*: nền nổi tương phản (`#f8fafc` chữ `#0f172a`, hoặc `#1e293b` viền sáng `1px`) · cỡ chữ `12px`, `padding: 6px 10px`, `border-radius: 6px`, `max-width: 240px`, hiện mượt `150–200ms`.

### 2.6. Checklist Tự Kiểm Tra UI Trước Khi Hoàn Tất Implementer
- [ ] Không còn cỡ chữ lẻ (`10.5px`, `13.5px`...) hoặc chữ `< 12px` cho nội dung đọc.
- [ ] Toàn bộ Button/Input có `min-height >= 40px`, Card có `padding >= 20px`, Section cách nhau `>= 32px`.
- [ ] Không có CSS unlayered đè lên Tailwind utilities; Light Mode & Dark Mode đều đủ độ tương phản.
- [ ] Đã tạo `favicon.svg` (tối giản 2–3 hình khối, rõ nét ở `16×16px`, mang ý nghĩa nghiệp vụ, đồng bộ Brand Logo & màu theme) và gắn `<link rel="icon">` + `<meta name="theme-color">` trong `index.html` / root layout.
- [ ] Mọi icon-only button, mục sidebar thu gọn và text bị cắt `...` đều có Tooltip gọn nhẹ (tương phản rõ ở cả Light & Dark Mode) kèm `aria-label`.

---

## 3. Quy Ước Mở Rộng Mẫu Mới
Để bổ sung thêm mẫu theme trong tương lai, tạo thư mục dạng `<stt>.<ten-theme>/` gồm:
- `1.DESIGN_SYSTEM_AND_TOKENS.md`: Bảng màu **Light Mode + Dark Mode** (CSS variables), Strict Type Scale, Elevation/Shadow, Radius & Spacing Tokens.
- `2.LAYOUT_AND_TEMPLATES.md`: Bố cục trang và các khối UI chuẩn tương thích cả Light & Dark Mode.
- `preview-light.png` & `preview-dark.png`: 2 ảnh minh họa giao diện mẫu ở Light Mode và Dark Mode.
