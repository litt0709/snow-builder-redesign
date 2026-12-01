"""
specs_viewer.py — Trực quan hóa đặc tả thiết kế (`specs/`) thành bảng Storyboard tương tác chuẩn Apple
(App iOS · Tablet iPadOS · PC macOS) kèm cơ chế Incremental Hash Diff tiết kiệm tối đa chi phí token.

Đặc điểm cốt lõi:
- Nếu spec chỉ cải thiện hiệu năng/logic không đổi giao diện -> trả `no_ui_changes` với thông báo
  "Không có cập nhật giao diện specs lần này", không sinh lại ảnh thừa.
- Lưu cấu trúc tại `reports/specs-view/<slug>/storyboard.json` và băm từng màn tại `manifest.json`
  (`content_hash` tách rời khỏi `order`): khi spec đổi, chỉ render lại ảnh của các màn có JSON thay đổi,
  giữ nguyên file ảnh của các màn không đổi và chỉ cập nhật lại thứ tự hiển thị.
- Hỗ trợ 3 giao diện (`app`, `tablet`, `pc`), các kiểu transition (`page`, `sheet`, `modal`, `empty`, `success`, `error`, `qr`),
  ô `Chạy luồng 1/N` tự động và Lightbox xem chi tiết từng bước; dùng chung CSS DNA với `docs-view` & `audit-view`.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import textwrap
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from contracts import ErrorCode, SpeedyError, WorkspaceLayout, resolve_within_scope, sanitize_slug
from specs_renderer import (
    DEFAULT_THEME_ID,
    compile_screen_html,
    detect_existing_web_app,
    find_chrome_binary,
    render_html_to_png,
    resolve_theme_context,
)
from storage import atomic_write_bytes, atomic_write_json, file_sha256, read_json_safe, utc_now_iso

NO_UI_MESSAGE = "Không có cập nhật giao diện specs lần này"
VIEWPORTS = ("app", "tablet", "pc")

_ACTIVE_SPEC_RE = re.compile(r"Active\s+Spec[^:\n]*:\s*`?([^\s`|\n()\[\]]+\.md)`?", re.IGNORECASE)
_VERSION_RE = re.compile(r"(?:\*\*)?(?:Phase\s*/\s*Version|Version)(?:\*\*)?\s*:\s*`?([^`\n]+)`?", re.IGNORECASE)
_H1_RE = re.compile(r"^#\s+(.+?)\s*#*\s*$", re.MULTILINE)

_UI_KEYWORDS_RE = re.compile(
    r"\b(ui|ux|giao\s+di[ệe]n|m[àa]n\s+h[ìi]nh|screen|page|trang|modal|sheet|drawer|dialog|button|n[úu]t|"
    r"form|input|table|b[ảa]ng|card|sidebar|navbar|tab|theme|layout|responsive|mobile|tablet|desktop|"
    r"transition|chuy[ểe]n\s+trang|lu[ồo]ng\s+m[àa]n|banner|toast|tooltip|icon|logo|player|dashboard)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class SpecsViewResult:
    status: str  # "created" | "updated" | "unchanged" | "no_ui_changes"
    message: str
    slug: str
    html_path: Optional[Path]
    root_html_path: Optional[Path]
    storyboard_path: Optional[Path]
    manifest_path: Path
    generated_screens: List[str]
    reused_screens: List[str]
    removed_screens: List[str]
    flows_count: int
    screens_count: int
    theme_id: str = DEFAULT_THEME_ID
    renderer_used: str = "svg"


_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _safe(val: Any) -> str:
    if val is None:
        return ""
    cleaned = _XML_CTRL_RE.sub("", str(val))
    return html.escape(cleaned, quote=True)


def _safe_int(val: Any, default: int = 0) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _trunc(text: Any, max_chars: int) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(s) <= max_chars:
        return s
    return s[: max(1, max_chars - 1)].rstrip() + "…"


def _wrap_lines(text: Any, width: int, max_lines: int = 2) -> List[str]:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if not s:
        return []
    wrapped = textwrap.wrap(s, width=max(8, width))
    if len(wrapped) <= max_lines:
        return wrapped
    kept = wrapped[:max_lines]
    kept[-1] = _trunc(kept[-1], width)
    return kept


def discover_target_spec(layout: WorkspaceLayout, spec_path: Optional[str] = None) -> Dict[str, Any]:
    """Xác định file spec mục tiêu (từ tham số `--spec` hoặc `Active Spec` trong `specs/INDEX.md`)."""
    specs_dir = layout.runtime_root / "specs"
    resolved: Optional[Path] = None

    if spec_path:
        resolved = resolve_within_scope(layout.root, spec_path)
        if not resolved.is_file():
            raise SpeedyError(ErrorCode.NOT_FOUND, f"File spec không tồn tại: {spec_path}", path=spec_path)
    elif specs_dir.is_dir():
        idx_file = specs_dir / "INDEX.md"
        if idx_file.is_file():
            m = _ACTIVE_SPEC_RE.search(idx_file.read_text(encoding="utf-8", errors="replace"))
            if m:
                cand = resolve_within_scope(specs_dir, m.group(1).strip())
                if cand.is_file():
                    resolved = cand
        if resolved is None:
            md_files = sorted(
                (p for p in specs_dir.glob("*.md") if p.name != "INDEX.md" and not p.name.startswith(".")),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if md_files:
                resolved = md_files[0]

    if resolved is None:
        raise SpeedyError(
            ErrorCode.NOT_FOUND,
            f"Chưa có tài liệu đặc tả nào trong {specs_dir.relative_to(layout.root).as_posix()}. Hãy chạy /specs trước.",
        )

    raw_text = resolved.read_text(encoding="utf-8", errors="replace")
    h1_m = _H1_RE.search(raw_text)
    ver_m = _VERSION_RE.search(raw_text[:1200])
    title = re.sub(r"[`*_]", "", h1_m.group(1)).strip() if h1_m else resolved.stem
    version = ver_m.group(1).strip() if ver_m else "v1.0"
    ui_hits = len(_UI_KEYWORDS_RE.findall(raw_text))

    return {
        "spec_abs": resolved,
        "spec_rel": resolved.relative_to(layout.root).as_posix(),
        "slug": sanitize_slug(resolved.stem),
        "title": title,
        "version": version,
        "checksum": file_sha256(resolved)[:16],
        "ui_keyword_hits": ui_hits,
        "ui_signal_hint": "likely_ui" if ui_hits >= 3 else "likely_backend_only",
    }


def compute_screen_content_hash(
    screen: Dict[str, Any],
    accent_color: str = "#ea580c",
    *,
    theme_hash: str = "",
    grounding_hash: str = "",
    renderer_mode: str = "svg",
) -> str:
    """
    Tính SHA-256 chỉ trên nội dung hiển thị của màn hình (KHÔNG tính `order`, `flow_id`,
    `transition_to_next`, `trigger`):
    - Nếu màn hình chỉ đổi thứ tự hoặc sửa nhãn mũi tên chuyển bước, hash giữ nguyên 100% -> không phải sinh lại ảnh!
    """
    visual_keys = (
        "title",
        "screen_type",
        "theme_mode",
        "nav",
        "search",
        "banner",
        "chips",
        "items",
        "fields",
        "kpis",
        "qr_box",
        "status_hero",
        "asset_slots",
        "layout",
        "sheet",
        "modal",
        "cta",
        "tabs",
        "active_tab",
        "custom_images",
    )
    canonical = {k: screen.get(k) for k in visual_keys if screen.get(k) not in (None, "", [], {})}
    if str(screen.get("screen_type") or "").lower() in {"sheet", "modal"} and not screen.get("sheet") and not screen.get("modal"):
        if screen.get("caption"):
            canonical["_fallback_overlay_caption"] = screen.get("caption")
    canonical["_accent"] = accent_color
    canonical["_renderer"] = f"speedy-storyboard-v2-{renderer_mode}"
    if theme_hash:
        canonical["_theme_hash"] = theme_hash
    if grounding_hash and grounding_hash != "none":
        canonical["_grounding_hash"] = grounding_hash
    encoded = json.dumps(canonical, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:16]


def get_specs_view_status(
    layout: WorkspaceLayout,
    *,
    spec_path: Optional[str] = None,
    slug: Optional[str] = None,
    theme: Optional[str] = None,
) -> Dict[str, Any]:
    """Xuất bản tóm tắt siêu gọn hiện trạng Storyboard + Theme SSOT + Web Detection để LLM chỉ gửi bản vá delta."""
    spec_info = discover_target_spec(layout, spec_path)
    target_slug = sanitize_slug(slug or spec_info["slug"])
    out_dir = layout.reports_dir / "specs-view" / target_slug
    manifest_file = out_dir / "manifest.json"
    storyboard_file = out_dir / "storyboard.json"

    manifest = read_json_safe(manifest_file) if manifest_file.is_file() else {}
    storyboard = read_json_safe(storyboard_file) if storyboard_file.is_file() else {}

    spec_text = spec_info["spec_abs"].read_text(encoding="utf-8", errors="replace")[:8000]
    theme_ctx = resolve_theme_context(
        layout,
        explicit_theme=theme or storyboard.get("theme"),
        spec_text=spec_text,
    )
    web_info = detect_existing_web_app(layout)

    compact_flows: List[Dict[str, Any]] = []
    for fl in storyboard.get("flows") or []:
        if not isinstance(fl, dict):
            continue
        compact_screens = [
            {
                "id": sc.get("id"),
                "order": sc.get("order"),
                "title": sc.get("title"),
                "screen_type": sc.get("screen_type", "page"),
                "content_hash": (manifest.get("screens") or {}).get(str(sc.get("id")), {}).get("content_hash"),
            }
            for sc in (fl.get("screens") or [])
            if isinstance(sc, dict)
        ]
        compact_flows.append(
            {
                "id": fl.get("id"),
                "order": fl.get("order"),
                "title": fl.get("title"),
                "subtitle": fl.get("subtitle"),
                "screens": compact_screens,
            }
        )

    prev_spec_hash = manifest.get("spec_checksum")
    return {
        "spec_path": spec_info["spec_rel"],
        "slug": target_slug,
        "spec_title": spec_info["title"],
        "spec_version": spec_info["version"],
        "spec_checksum": spec_info["checksum"],
        "previous_spec_checksum": prev_spec_hash,
        "spec_changed_since_last_view": prev_spec_hash != spec_info["checksum"],
        "ui_signal_hint": spec_info["ui_signal_hint"],
        "ui_keyword_hits": spec_info["ui_keyword_hits"],
        "resolved_theme": theme_ctx["theme_id"],
        "theme_source": theme_ctx["theme_source"],
        "available_themes": theme_ctx["available_themes"],
        "existing_web_detected": web_info["existing_web_detected"],
        "web_signals": web_info["web_signals"],
        "recommended_grounding": web_info["recommended_grounding"],
        "chrome_available": bool(find_chrome_binary()),
        "has_existing_storyboard": bool(compact_flows),
        "storyboard_path": storyboard_file.relative_to(layout.root).as_posix() if storyboard_file.is_file() else None,
        "manifest_path": manifest_file.relative_to(layout.root).as_posix() if manifest_file.is_file() else None,
        "flows": compact_flows,
    }


def record_no_ui_specs_view(
    layout: WorkspaceLayout,
    *,
    spec_path: Optional[str] = None,
    slug: Optional[str] = None,
    reason: Optional[str] = None,
) -> SpecsViewResult:
    """Ghi nhận spec cập nhật chỉ liên quan logic/hiệu năng, không có thay đổi giao diện."""
    spec_info = discover_target_spec(layout, spec_path)
    target_slug = sanitize_slug(slug or spec_info["slug"])
    out_dir = layout.reports_dir / "specs-view" / target_slug
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_file = out_dir / "manifest.json"
    storyboard_file = out_dir / "storyboard.json"
    html_file = out_dir / "index.html"
    root_html = layout.reports_dir / "specs-view" / "index.html"

    manifest = read_json_safe(manifest_file) if manifest_file.is_file() else {"schema_version": 1, "screens": {}}
    manifest.update(
        {
            "slug": target_slug,
            "spec_path": spec_info["spec_rel"],
            "spec_version": spec_info["version"],
            "spec_checksum": spec_info["checksum"],
            "last_status": "no_ui_changes",
            "last_message": NO_UI_MESSAGE,
            "no_ui_reason": str(reason or "Cập nhật tập trung vào logic/hiệu năng, không thay đổi UI.").strip(),
            "updated_at": utc_now_iso(),
        }
    )
    atomic_write_json(manifest_file, manifest)

    existing_screens = list((manifest.get("screens") or {}).keys())
    return SpecsViewResult(
        status="no_ui_changes",
        message=NO_UI_MESSAGE,
        slug=target_slug,
        html_path=html_file if html_file.is_file() else None,
        root_html_path=root_html if root_html.is_file() else None,
        storyboard_path=storyboard_file if storyboard_file.is_file() else None,
        manifest_path=manifest_file,
        generated_screens=[],
        reused_screens=existing_screens,
        removed_screens=[],
        flows_count=int(manifest.get("flows_count") or 0),
        screens_count=len(existing_screens),
    )


# ---------------------------------------------------------------------------
# SVG Screen Mockup Generator (3 Viewports: App iOS · Tablet iPadOS · PC Web)
# ---------------------------------------------------------------------------


def _svg_qr_matrix(x: int, y: int, size: int, seed_text: str) -> str:
    """Vẽ mã QR sắc nét deterministic từ seed để minh họa màn thanh toán/mã vé."""
    digest = hashlib.sha256(seed_text.encode("utf-8")).digest()
    grid = 15
    cell = size / grid
    rects = [f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="8" fill="#ffffff" stroke="#e2e8f0"/>']

    def _is_finder(r: int, c: int) -> Optional[bool]:
        for fr, fc in ((0, 0), (0, grid - 5), (grid - 5, 0)):
            if fr <= r < fr + 5 and fc <= c < fc + 5:
                dr, dc = r - fr, c - fc
                if dr in (0, 4) or dc in (0, 4) or (1 <= dr <= 3 and 1 <= dc <= 3):
                    return True
                return False
        return None

    for r in range(grid):
        for c in range(grid):
            fval = _is_finder(r, c)
            if fval is True:
                on = True
            elif fval is False:
                on = False
            else:
                idx = (r * grid + c) % len(digest)
                on = bool((digest[idx] >> ((r + c) % 8)) & 1)
            if on:
                rx = x + c * cell + 1.0
                ry = y + r * cell + 1.0
                rw = max(1.5, cell - 1.6)
                rects.append(f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rw:.1f}" rx="1" fill="#111827"/>')
    return "".join(rects)


def _render_content_blocks_svg(
    screen: Dict[str, Any],
    *,
    x0: int,
    y0: int,
    w: int,
    h_bottom: int,
    cols: int,
    accent: str,
) -> str:
    """Dựng nội dung bên trong màn hình theo bố cục thích ứng (1 cột trên App, 2 cột trên Tablet/PC)."""
    parts: List[str] = []
    cy = y0

    # 1. Search bar
    if screen.get("search") and cy + 34 < h_bottom:
        stxt = _safe(_trunc(screen["search"], 36 if cols == 1 else 56))
        parts.append(
            f'<rect x="{x0}" y="{cy}" width="{w}" height="32" rx="10" fill="#f1f5f9" stroke="#e2e8f0"/>'
            f'<text x="{x0 + 12}" y="{cy + 20}" font-size="11" fill="#64748b">🔍 {stxt}</text>'
        )
        cy += 40

    # 2. Promo / Hero Banner
    banner = screen.get("banner")
    if isinstance(banner, dict) and cy + 68 < h_bottom:
        tone = str(banner.get("tone") or "dark").lower()
        bg = "#18181b" if tone == "dark" else (accent if tone == "accent" else "#0284c7")
        bh = 74 if banner.get("subtitle") else 58
        parts.append(f'<rect x="{x0}" y="{cy}" width="{w}" height="{bh}" rx="14" fill="{_safe(bg)}"/>')
        if banner.get("badge"):
            badge_txt = _safe(_trunc(banner["badge"], 22))
            parts.append(
                f'<rect x="{x0 + 12}" y="{cy + 10}" width="{min(w - 24, len(badge_txt) * 6 + 18)}" height="16" rx="8" fill="rgba(255,255,255,0.18)"/>'
                f'<text x="{x0 + 20}" y="{cy + 21}" font-size="9" font-weight="700" fill="#ffffff">{badge_txt}</text>'
            )
            ty = cy + 40
        else:
            ty = cy + 26
        parts.append(
            f'<text x="{x0 + 12}" y="{ty}" font-size="13" font-weight="700" fill="#ffffff">{_safe(_trunc(banner.get("title", ""), 34 if cols == 1 else 54))}</text>'
        )
        if banner.get("subtitle"):
            parts.append(
                f'<text x="{x0 + 12}" y="{ty + 17}" font-size="10" fill="#e2e8f0">{_safe(_trunc(banner.get("subtitle"), 42 if cols == 1 else 68))}</text>'
            )
        cy += bh + 10

    # 3. Category Chips
    chips = screen.get("chips")
    if isinstance(chips, list) and chips and cy + 28 < h_bottom:
        cx = x0
        for idx, ch in enumerate(chips[: (4 if cols == 1 else 6)]):
            label = _trunc(ch, 12)
            cw = max(48, len(label) * 6 + 20)
            if cx + cw > x0 + w:
                break
            is_on = idx == 0
            cbg = accent if is_on else "#f1f5f9"
            cfg = "#ffffff" if is_on else "#334155"
            parts.append(
                f'<rect x="{cx}" y="{cy}" width="{cw}" height="24" rx="12" fill="{_safe(cbg)}"/>'
                f'<text x="{cx + cw / 2:.1f}" y="{cy + 16}" text-anchor="middle" font-size="10" font-weight="600" fill="{cfg}">{_safe(label)}</text>'
            )
            cx += cw + 6
        cy += 32

    # 4. KPI Stat Cards
    kpis = screen.get("kpis")
    if isinstance(kpis, list) and kpis and cy + 56 < h_bottom:
        k_slice = kpis[: (2 if cols == 1 else 3)]
        n_k = len(k_slice)
        gap = 8
        kw = int((w - gap * (n_k - 1)) / n_k)
        for idx, kp in enumerate(k_slice):
            if not isinstance(kp, dict):
                continue
            kx = x0 + idx * (kw + gap)
            parts.append(
                f'<rect x="{kx}" y="{cy}" width="{kw}" height="54" rx="10" fill="#ffffff" stroke="#e2e8f0"/>'
                f'<text x="{kx + 10}" y="{cy + 18}" font-size="9" font-weight="600" fill="#64748b">{_safe(_trunc(kp.get("label"), 18))}</text>'
                f'<text x="{kx + 10}" y="{cy + 38}" font-size="14" font-weight="800" fill="#0f172a">{_safe(_trunc(kp.get("value"), 14))}</text>'
            )
            if kp.get("delta"):
                parts.append(
                    f'<text x="{kx + kw - 8}" y="{cy + 18}" text-anchor="end" font-size="9" font-weight="700" fill="#059669">{_safe(_trunc(kp.get("delta"), 10))}</text>'
                )
        cy += 62

    # 5. Status Hero (Empty / Success / Error)
    shero = screen.get("status_hero")
    if isinstance(shero, dict) and cy + 120 < h_bottom:
        tone = str(shero.get("tone") or screen.get("screen_type") or "info").lower()
        ring_col = "#10b981" if tone == "success" else ("#ef4444" if tone == "error" else "#94a3b8")
        bg_tint = "#ecfdf5" if tone == "success" else ("#fef2f2" if tone == "error" else "#f1f5f9")
        icon_ch = shero.get("icon") or ("✓" if tone == "success" else ("!" if tone == "error" else "○"))
        mid_x = x0 + w / 2
        hy = cy + 18
        parts.append(
            f'<circle cx="{mid_x:.1f}" cy="{hy + 22}" r="22" fill="{bg_tint}" stroke="{ring_col}" stroke-width="1.5"/>'
            f'<text x="{mid_x:.1f}" y="{hy + 28}" text-anchor="middle" font-size="18" font-weight="800" fill="{ring_col}">{_safe(icon_ch)}</text>'
            f'<text x="{mid_x:.1f}" y="{hy + 64}" text-anchor="middle" font-size="14" font-weight="800" fill="#0f172a">{_safe(_trunc(shero.get("title"), 32))}</text>'
        )
        sub_lines = _wrap_lines(shero.get("subtitle", ""), 36 if cols == 1 else 52, max_lines=2)
        for li, sl in enumerate(sub_lines):
            parts.append(
                f'<text x="{mid_x:.1f}" y="{hy + 82 + li * 14}" text-anchor="middle" font-size="10" fill="#64748b">{_safe(sl)}</text>'
            )
        if shero.get("code"):
            parts.append(
                f'<rect x="{mid_x - 70:.1f}" y="{hy + 114}" width="140" height="34" rx="10" fill="#f8fafc" stroke="#e2e8f0"/>'
                f'<text x="{mid_x:.1f}" y="{hy + 136}" text-anchor="middle" font-size="16" font-weight="800" letter-spacing="2" fill="#0f172a">{_safe(_trunc(shero.get("code"), 14))}</text>'
            )
            cy += 168
        else:
            cy += 122

    # 5b. Technical Blueprint Asset Slots (vùng hình nghệ thuật / AI Asset / 3D chưa xác định)
    asset_slots = screen.get("asset_slots")
    if isinstance(asset_slots, list) and asset_slots and cy + 72 < h_bottom:
        slot = asset_slots[0] if isinstance(asset_slots[0], dict) else None
        if slot:
            sh = 78 if cols == 1 else 86
            cat = str(slot.get("category") or "AI ASSET").upper()
            obj_txt = str(slot.get("predicted_object") or slot.get("label") or "Visual Asset Placeholder")
            ratio_txt = str(slot.get("aspect_ratio") or slot.get("size_hint") or "16:9")
            parts.append(
                f'<rect x="{x0}" y="{cy}" width="{w}" height="{sh}" rx="12" fill="#0d1117" stroke="#334155" stroke-dasharray="5 3"/>'
                f'<line x1="{x0 + 12}" y1="{cy + 12}" x2="{x0 + 20}" y2="{cy + 12}" stroke="#475569"/>'
                f'<line x1="{x0 + 16}" y1="{cy + 8}" x2="{x0 + 16}" y2="{cy + 16}" stroke="#475569"/>'
                f'<line x1="{x0 + w - 20}" y1="{cy + 12}" x2="{x0 + w - 12}" y2="{cy + 12}" stroke="#475569"/>'
                f'<line x1="{x0 + w - 16}" y1="{cy + 8}" x2="{x0 + w - 16}" y2="{cy + 16}" stroke="#475569"/>'
                f'<rect x="{x0 + 12}" y="{cy + 20}" width="{min(w - 24, max(56, len(cat) * 6 + 16))}" height="16" rx="8" fill="#1e293b" stroke="#475569"/>'
                f'<text x="{x0 + 20}" y="{cy + 31}" font-size="8.5" font-weight="700" fill="#93c5fd">{_safe(_trunc(cat, 16))}</text>'
                f'<text x="{x0 + w - 12}" y="{cy + 31}" text-anchor="end" font-size="8.5" font-weight="700" fill="#94a3b8">{_safe(_trunc(ratio_txt, 14))}</text>'
                f'<text x="{x0 + w / 2:.1f}" y="{cy + 56}" text-anchor="middle" font-size="10.5" font-weight="600" fill="#e2e8f0">{_safe(_trunc(obj_txt, 34 if cols == 1 else 52))}</text>'
            )
            cy += sh + 10

    # 6. QR Payment Box
    qr = screen.get("qr_box")
    if isinstance(qr, dict) and cy + 165 < h_bottom:
        mid_x = x0 + w / 2
        if qr.get("amount"):
            parts.append(
                f'<text x="{mid_x:.1f}" y="{cy + 20}" text-anchor="middle" font-size="19" font-weight="800" fill="#0f172a">{_safe(_trunc(qr.get("amount"), 18))}</text>'
            )
            cy += 28
        qsize = 116
        parts.append(_svg_qr_matrix(int(mid_x - qsize / 2), cy, qsize, str(qr.get("code_label") or qr.get("amount") or "QR")))
        cy += qsize + 12
        if qr.get("account"):
            parts.append(
                f'<rect x="{x0}" y="{cy}" width="{w}" height="38" rx="10" fill="#f8fafc" stroke="#e2e8f0"/>'
                f'<text x="{mid_x:.1f}" y="{cy + 16}" text-anchor="middle" font-size="9" fill="#64748b">{_safe(_trunc(qr.get("code_label", "THÔNG TIN CHUYỂN KHOẢN"), 34))}</text>'
                f'<text x="{mid_x:.1f}" y="{cy + 30}" text-anchor="middle" font-size="11" font-weight="700" fill="#0f172a">{_safe(_trunc(qr.get("account"), 36))}</text>'
            )
            cy += 46

    # 7. Form Fields
    fields = screen.get("fields")
    if isinstance(fields, list) and fields:
        for fld in fields[:4]:
            if not isinstance(fld, dict) or cy + 48 > h_bottom:
                break
            lbl = _safe(_trunc(fld.get("label"), 32))
            val = fld.get("value")
            txt = _safe(_trunc(val if val else fld.get("placeholder", "Nhập thông tin..."), 36 if cols == 1 else 54))
            fg = "#0f172a" if val else "#94a3b8"
            parts.append(
                f'<text x="{x0 + 2}" y="{cy + 11}" font-size="10" font-weight="600" fill="#475569">{lbl}</text>'
                f'<rect x="{x0}" y="{cy + 16}" width="{w}" height="30" rx="8" fill="#ffffff" stroke="#cbd5e1"/>'
                f'<text x="{x0 + 10}" y="{cy + 35}" font-size="11" fill="{fg}">{txt}</text>'
            )
            cy += 52

    # 8. List / Menu / Card Items (1 cột trên App, 2 cột trên Tablet/PC)
    items = screen.get("items")
    if isinstance(items, list) and items and cy + 48 < h_bottom:
        gap = 8
        eff_cols = 2 if (cols >= 2 and len(items) >= 2) else 1
        card_w = int((w - gap * (eff_cols - 1)) / eff_cols)
        card_h = 54
        max_rows = max(1, (h_bottom - cy) // (card_h + gap))
        visible_items = items[: max_rows * eff_cols]

        for idx, it in enumerate(visible_items):
            if not isinstance(it, dict):
                continue
            r_idx, c_idx = divmod(idx, eff_cols)
            ix = x0 + c_idx * (card_w + gap)
            iy = cy + r_idx * (card_h + gap)
            is_act = bool(it.get("active"))
            stroke = accent if is_act else "#e2e8f0"
            sw = "1.8" if is_act else "1"
            parts.append(
                f'<rect x="{ix}" y="{iy}" width="{card_w}" height="{card_h}" rx="12" fill="#ffffff" stroke="{_safe(stroke)}" stroke-width="{sw}"/>'
                f'<rect x="{ix + 8}" y="{iy + 9}" width="36" height="36" rx="9" fill="#f1f5f9"/>'
                f'<text x="{ix + 26}" y="{iy + 31}" text-anchor="middle" font-size="13" font-weight="700" fill="{_safe(accent)}">{_safe(_trunc(it.get("icon") or (str(it.get("title") or "•")[:1].upper()), 2))}</text>'
            )
            t_max = 22 if eff_cols == 1 else 18
            parts.append(
                f'<text x="{ix + 52}" y="{iy + 23}" font-size="11" font-weight="700" fill="#0f172a">{_safe(_trunc(it.get("title"), t_max))}</text>'
            )
            if it.get("subtitle"):
                parts.append(
                    f'<text x="{ix + 52}" y="{iy + 39}" font-size="9.5" fill="#64748b">{_safe(_trunc(it.get("subtitle"), t_max + 6))}</text>'
                )
            if it.get("meta"):
                parts.append(
                    f'<text x="{ix + card_w - 10}" y="{iy + 24}" text-anchor="end" font-size="10" font-weight="700" fill="{_safe(accent)}">{_safe(_trunc(it.get("meta"), 12))}</text>'
                )
            elif it.get("badge"):
                parts.append(
                    f'<rect x="{ix + card_w - 48}" y="{iy + 17}" width="38" height="18" rx="9" fill="#f1f5f9"/>'
                    f'<text x="{ix + card_w - 29}" y="{iy + 29}" text-anchor="middle" font-size="9" font-weight="700" fill="#334155">{_safe(_trunc(it.get("badge"), 7))}</text>'
                )

    return "".join(parts)


def _render_sheet_or_modal_overlay_svg(
    screen: Dict[str, Any],
    *,
    frame_x: int,
    frame_y: int,
    frame_w: int,
    frame_h: int,
    frame_rx: int,
    viewport: str,
    accent: str,
) -> str:
    """Vẽ lớp mờ nền + Bottom Sheet (iOS) hoặc Popover Modal cho các bước transition action."""
    sheet = screen.get("sheet") if isinstance(screen.get("sheet"), dict) else None
    modal = screen.get("modal") if isinstance(screen.get("modal"), dict) else None
    stype = str(screen.get("screen_type") or "page").lower()
    if not sheet and not modal and stype in {"sheet", "modal"}:
        overlay_src = {"title": screen.get("title", "Tùy chọn"), "subtitle": screen.get("caption", ""), "options": []}
        if stype == "sheet":
            sheet = overlay_src
        else:
            modal = overlay_src

    target = sheet or modal
    if not target:
        return ""

    opts = [o for o in (target.get("options") or []) if isinstance(o, (dict, str))][:4]
    cta_txt = target.get("cta") or "Tiếp tục"
    dim = f'<rect x="{frame_x}" y="{frame_y}" width="{frame_w}" height="{frame_h}" rx="{frame_rx}" fill="rgba(15,23,42,0.48)"/>'

    if sheet and viewport == "app":
        sh_h = min(frame_h - 90, 128 + len(opts) * 42 + (36 if target.get("subtitle") else 0))
        sy = frame_y + frame_h - sh_h
        out = [
            dim,
            f'<rect x="{frame_x}" y="{sy}" width="{frame_w}" height="{sh_h}" rx="24" fill="#ffffff"/>',
            f'<rect x="{frame_x + frame_w / 2 - 18:.1f}" y="{sy + 8}" width="36" height="4" rx="2" fill="#cbd5e1"/>',
            f'<text x="{frame_x + 18}" y="{sy + 34}" font-size="14" font-weight="800" fill="#0f172a">{_safe(_trunc(target.get("title"), 30))}</text>',
        ]
        oy = sy + 46
        if target.get("subtitle"):
            out.append(
                f'<text x="{frame_x + 18}" y="{oy + 8}" font-size="10" fill="#64748b">{_safe(_trunc(target.get("subtitle"), 42))}</text>'
            )
            oy += 22
        for idx, opt in enumerate(opts):
            olbl = opt.get("label", "") if isinstance(opt, dict) else str(opt)
            osub = opt.get("hint", "") if isinstance(opt, dict) else ""
            sel = bool(opt.get("selected")) if isinstance(opt, dict) else (idx == 0)
            st_col = accent if sel else "#e2e8f0"
            out.append(
                f'<rect x="{frame_x + 16}" y="{oy}" width="{frame_w - 32}" height="36" rx="10" fill="#f8fafc" stroke="{_safe(st_col)}" stroke-width="{"1.6" if sel else "1"}"/>'
                f'<text x="{frame_x + 28}" y="{oy + 22}" font-size="11" font-weight="600" fill="#0f172a">{_safe(_trunc(olbl, 28))}</text>'
            )
            if osub:
                out.append(
                    f'<text x="{frame_x + frame_w - 28}" y="{oy + 22}" text-anchor="end" font-size="9.5" fill="#64748b">{_safe(_trunc(osub, 14))}</text>'
                )
            oy += 42
        out.append(
            f'<rect x="{frame_x + 16}" y="{frame_y + frame_h - 54}" width="{frame_w - 32}" height="36" rx="12" fill="{_safe(accent)}"/>'
            f'<text x="{frame_x + frame_w / 2:.1f}" y="{frame_y + frame_h - 32}" text-anchor="middle" font-size="11.5" font-weight="700" fill="#ffffff">{_safe(_trunc(cta_txt, 28))}</text>'
        )
        return "".join(out)

    # Centered Modal / Tablet-PC Sheet Popover
    mw = min(frame_w - 40, 300)
    mh = 122 + len(opts) * 36 + (20 if target.get("subtitle") else 0)
    mx = frame_x + (frame_w - mw) / 2
    my = frame_y + (frame_h - mh) / 2
    out = [
        dim,
        f'<rect x="{mx:.1f}" y="{my:.1f}" width="{mw}" height="{mh}" rx="18" fill="#ffffff" stroke="#e2e8f0"/>',
        f'<text x="{mx + 18:.1f}" y="{my + 28:.1f}" font-size="13.5" font-weight="800" fill="#0f172a">{_safe(_trunc(target.get("title"), 32))}</text>',
    ]
    oy = my + 40
    if target.get("subtitle"):
        out.append(
            f'<text x="{mx + 18:.1f}" y="{oy + 8:.1f}" font-size="10" fill="#64748b">{_safe(_trunc(target.get("subtitle"), 40))}</text>'
        )
        oy += 20
    for idx, opt in enumerate(opts):
        olbl = opt.get("label", "") if isinstance(opt, dict) else str(opt)
        sel = bool(opt.get("selected")) if isinstance(opt, dict) else (idx == 0)
        out.append(
            f'<rect x="{mx + 16:.1f}" y="{oy:.1f}" width="{mw - 32}" height="30" rx="8" fill="#f8fafc" stroke="{_safe(accent if sel else "#e2e8f0")}"/>'
            f'<text x="{mx + 26:.1f}" y="{oy + 19:.1f}" font-size="10.5" font-weight="600" fill="#0f172a">{_safe(_trunc(olbl, 30))}</text>'
        )
        oy += 36
    out.append(
        f'<rect x="{mx + 16:.1f}" y="{my + mh - 44:.1f}" width="{mw - 32}" height="32" rx="10" fill="{_safe(accent)}"/>'
        f'<text x="{mx + mw / 2:.1f}" y="{my + mh - 24:.1f}" text-anchor="middle" font-size="11" font-weight="700" fill="#ffffff">{_safe(_trunc(cta_txt, 28))}</text>'
    )
    return "".join(out)


def render_screen_svg(
    screen: Dict[str, Any],
    viewport: str,
    accent: str = "#ea580c",
    *,
    theme_tokens: Optional[Dict[str, str]] = None,
) -> str:
    """Sinh ảnh SVG độc lập, sắc nét chuẩn thiết bị Apple cho từng viewport (`app`, `tablet`, `pc`)."""
    vp = viewport if viewport in VIEWPORTS else "app"
    tok = theme_tokens or {}
    bg_canvas = tok.get("bg_canvas") or "#f8fafc"
    bg_surface = tok.get("bg_surface") or "#ffffff"
    text_main = tok.get("text_main") or "#0f172a"
    text_muted = tok.get("text_muted") or "#64748b"
    border_subtle = tok.get("border_subtle") or "#e2e8f0"
    if not str(bg_canvas).startswith("#"):
        bg_canvas = "#f8fafc"
    if not str(bg_surface).startswith("#"):
        bg_surface = "#ffffff"
    if not str(text_main).startswith("#"):
        text_main = "#0f172a"
    if not str(text_muted).startswith("#"):
        text_muted = "#64748b"
    if not str(border_subtle).startswith("#"):
        border_subtle = "#e2e8f0"
    nav = screen.get("nav") if isinstance(screen.get("nav"), dict) else {}
    nav_title = nav.get("title") or screen.get("title") or "Màn hình"
    nav_sub = nav.get("subtitle") or ""
    has_back = bool(nav.get("back"))
    right_act = nav.get("right_action") or ""
    cta = screen.get("cta") if isinstance(screen.get("cta"), dict) else None
    tabs = screen.get("tabs") if isinstance(screen.get("tabs"), list) else []
    active_tab = _safe_int(screen.get("active_tab"), 0)

    font_Attr = 'font-family="-apple-system,BlinkMacSystemFont,\'SF Pro Display\',\'Segoe UI\',sans-serif"'

    if vp == "app":
        W, H = 300, 620
        fx, fy, fw, fh, frx = 8, 8, 284, 604, 42
        ix, iy, iw, ih, irx = 16, 16, 268, 588, 34
        out = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" {font_Attr}>',
            # Khung titan iPhone iOS
            f'<rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" rx="{frx}" fill="#18181b" stroke="#3f3f46" stroke-width="2"/>',
            f'<rect x="{ix}" y="{iy}" width="{iw}" height="{ih}" rx="{irx}" fill="{_safe(bg_canvas)}"/>',
            # Status bar 9:41 + Dynamic Island
            f'<text x="{ix + 24}" y="{iy + 23}" font-size="11" font-weight="700" fill="{_safe(text_main)}">9:41</text>',
            f'<rect x="{ix + iw / 2 - 42:.1f}" y="{iy + 8}" width="84" height="22" rx="11" fill="#09090b"/>',
            f'<rect x="{ix + iw - 42}" y="{iy + 14}" width="20" height="10" rx="3" fill="none" stroke="{_safe(text_main)}" stroke-width="1.2"/>',
            f'<rect x="{ix + iw - 40}" y="{iy + 16}" width="14" height="6" rx="1.5" fill="{_safe(text_main)}"/>',
            # Nav bar
            f'<rect x="{ix}" y="{iy + 34}" width="{iw}" height="42" fill="{_safe(bg_surface)}"/>',
            f'<line x1="{ix}" y1="{iy + 76}" x2="{ix + iw}" y2="{iy + 76}" stroke="{_safe(border_subtle)}"/>',
        ]
        if has_back:
            out.append(f'<text x="{ix + 14}" y="{iy + 60}" font-size="12" font-weight="600" fill="{_safe(text_main)}">‹ Quay lại</text>')
            out.append(f'<text x="{ix + iw / 2:.1f}" y="{iy + 60}" text-anchor="middle" font-size="13" font-weight="800" fill="{_safe(text_main)}">{_safe(_trunc(nav_title, 20))}</text>')
        else:
            out.append(f'<text x="{ix + 16}" y="{iy + (54 if nav_sub else 60)}" font-size="15" font-weight="800" fill="{_safe(text_main)}">{_safe(_trunc(nav_title, 24))}</text>')
            if nav_sub:
                out.append(f'<text x="{ix + 16}" y="{iy + 69}" font-size="9.5" fill="{_safe(text_muted)}">{_safe(_trunc(nav_sub, 34))}</text>')
        if right_act:
            out.append(f'<text x="{ix + iw - 14}" y="{iy + 60}" text-anchor="end" font-size="10.5" font-weight="700" fill="{_safe(accent)}">{_safe(_trunc(right_act, 12))}</text>')

        bottom_reserved = 22 + (44 if tabs else 0) + (46 if cta else 0)
        out.append(
            _render_content_blocks_svg(
                screen,
                x0=ix + 14,
                y0=iy + 88,
                w=iw - 28,
                h_bottom=iy + ih - bottom_reserved,
                cols=1,
                accent=accent,
            )
        )

        # Bottom CTA bar
        if cta:
            cy_cta = iy + ih - (64 if tabs else 22) - 40
            out.append(
                f'<rect x="{ix + 14}" y="{cy_cta}" width="{iw - 28}" height="38" rx="12" fill="{_safe(accent)}"/>'
                f'<text x="{ix + (26 if cta.get("price") else iw / 2):.1f}" y="{cy_cta + 24}" {"" if cta.get("price") else "text-anchor=\"middle\""} font-size="12" font-weight="700" fill="#ffffff">{_safe(_trunc(cta.get("label", "Tiếp tục"), 24))}</text>'
            )
            if cta.get("price"):
                out.append(
                    f'<text x="{ix + iw - 26}" y="{cy_cta + 24}" text-anchor="end" font-size="12" font-weight="800" fill="#ffffff">{_safe(_trunc(cta.get("price"), 14))}</text>'
                )

        # Bottom iOS Tab Bar
        if tabs:
            ty = iy + ih - 54
            out.append(
                f'<rect x="{ix}" y="{ty}" width="{iw}" height="54" rx="0" fill="#ffffff"/>'
                f'<line x1="{ix}" y1="{ty}" x2="{ix + iw}" y2="{ty}" stroke="#e2e8f0"/>'
            )
            n_t = min(4, len(tabs))
            tw = iw / max(1, n_t)
            for ti, tname in enumerate(tabs[:4]):
                tcx = ix + ti * tw + tw / 2
                tcol = accent if ti == active_tab else "#94a3b8"
                out.append(
                    f'<circle cx="{tcx:.1f}" cy="{ty + 16}" r="5" fill="{_safe(tcol)}"/>'
                    f'<text x="{tcx:.1f}" y="{ty + 33}" text-anchor="middle" font-size="9" font-weight="{"700" if ti == active_tab else "500"}" fill="{_safe(tcol)}">{_safe(_trunc(tname, 10))}</text>'
                )

        out.append(
            _render_sheet_or_modal_overlay_svg(
                screen, frame_x=ix, frame_y=iy, frame_w=iw, frame_h=ih, frame_rx=irx, viewport="app", accent=accent
            )
        )
        # Home indicator
        out.append(f'<rect x="{ix + iw / 2 - 48:.1f}" y="{iy + ih - 9}" width="96" height="4" rx="2" fill="#94a3b8"/>')
        out.append("</svg>")
        return "".join(out)

    if vp == "tablet":
        W, H = 520, 390
        fx, fy, fw, fh, frx = 8, 8, 504, 374, 28
        ix, iy, iw, ih, irx = 18, 18, 484, 354, 20
        rail_w = 112 if tabs else 0
        out = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" {font_Attr}>',
            f'<rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" rx="{frx}" fill="#18181b" stroke="#3f3f46" stroke-width="2"/>',
            f'<rect x="{ix}" y="{iy}" width="{iw}" height="{ih}" rx="{irx}" fill="{_safe(bg_canvas)}"/>',
            # iPadOS status bar
            f'<text x="{ix + 16}" y="{iy + 18}" font-size="10" font-weight="700" fill="{_safe(text_main)}">9:41  iPad</text>',
            f'<rect x="{ix + iw - 34}" y="{iy + 10}" width="18" height="8" rx="2" fill="{_safe(text_main)}"/>',
        ]
        if rail_w:
            out.append(
                f'<rect x="{ix}" y="{iy + 26}" width="{rail_w}" height="{ih - 26}" fill="{_safe(bg_surface)}"/>'
                f'<line x1="{ix + rail_w}" y1="{iy + 26}" x2="{ix + rail_w}" y2="{iy + ih}" stroke="{_safe(border_subtle)}"/>'
            )
            for ti, tname in enumerate(tabs[:5]):
                ry = iy + 42 + ti * 34
                is_on = ti == active_tab
                if is_on:
                    out.append(f'<rect x="{ix + 8}" y="{ry - 14}" width="{rail_w - 16}" height="26" rx="8" fill="#f1f5f9"/>')
                out.append(
                    f'<text x="{ix + 18}" y="{ry + 3}" font-size="10.5" font-weight="{"700" if is_on else "500"}" fill="{_safe(accent if is_on else "#475569")}">{_safe(_trunc(tname, 13))}</text>'
                )

        cx0 = ix + rail_w + 16
        cw0 = iw - rail_w - 32
        out.append(
            f'<text x="{cx0}" y="{iy + 48}" font-size="15" font-weight="800" fill="#0f172a">{_safe(_trunc(nav_title, 36))}</text>'
        )
        if right_act or (cta and cta.get("label")):
            btn_lbl = cta.get("label") if cta else right_act
            out.append(
                f'<rect x="{cx0 + cw0 - 116}" y="{iy + 32}" width="116" height="26" rx="8" fill="{_safe(accent)}"/>'
                f'<text x="{cx0 + cw0 - 58}" y="{iy + 49}" text-anchor="middle" font-size="10.5" font-weight="700" fill="#ffffff">{_safe(_trunc(btn_lbl, 16))}</text>'
            )
        out.append(
            _render_content_blocks_svg(
                screen, x0=cx0, y0=iy + 64, w=cw0, h_bottom=iy + ih - 18, cols=2, accent=accent
            )
        )
        out.append(
            _render_sheet_or_modal_overlay_svg(
                screen, frame_x=ix, frame_y=iy, frame_w=iw, frame_h=ih, frame_rx=irx, viewport="tablet", accent=accent
            )
        )
        out.append(f'<rect x="{ix + iw / 2 - 44:.1f}" y="{iy + ih - 7}" width="88" height="3.5" rx="2" fill="#94a3b8"/>')
        out.append("</svg>")
        return "".join(out)

    # PC / macOS Safari Desktop Window
    W, H = 600, 390
    fx, fy, fw, fh, frx = 6, 6, 588, 378, 16
    side_w = 132 if tabs else 0
    slug_url = sanitize_slug(str(nav_title))
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" {font_Attr}>',
        f'<rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" rx="{frx}" fill="{_safe(bg_canvas)}" stroke="{_safe(border_subtle)}" stroke-width="1.5"/>',
        # macOS Window Chrome
        f'<rect x="{fx}" y="{fy}" width="{fw}" height="34" rx="{frx}" fill="{_safe(bg_surface)}"/>',
        f'<line x1="{fx}" y1="{fy + 34}" x2="{fx + fw}" y2="{fy + 34}" stroke="{_safe(border_subtle)}"/>',
        f'<circle cx="{fx + 18}" cy="{fy + 17}" r="5" fill="#ff5f57"/>',
        f'<circle cx="{fx + 34}" cy="{fy + 17}" r="5" fill="#febc2e"/>',
        f'<circle cx="{fx + 50}" cy="{fy + 17}" r="5" fill="#28c840"/>',
        f'<rect x="{fx + fw / 2 - 120:.1f}" y="{fy + 7}" width="240" height="20" rx="6" fill="#f1f5f9"/>',
        f'<text x="{fx + fw / 2:.1f}" y="{fy + 20}" text-anchor="middle" font-size="9.5" fill="#64748b">🔒 app.local/{_safe(slug_url)}</text>',
    ]
    body_y = fy + 35
    body_h = fh - 35
    if side_w:
        out.append(
            f'<rect x="{fx + 1}" y="{body_y}" width="{side_w}" height="{body_h - 2}" fill="#ffffff"/>'
            f'<line x1="{fx + side_w}" y1="{body_y}" x2="{fx + side_w}" y2="{fx + fh}" stroke="#e2e8f0"/>'
        )
        for ti, tname in enumerate(tabs[:6]):
            ry = body_y + 26 + ti * 32
            is_on = ti == active_tab
            if is_on:
                out.append(f'<rect x="{fx + 10}" y="{ry - 14}" width="{side_w - 20}" height="26" rx="7" fill="#f1f5f9"/>')
            out.append(
                f'<text x="{fx + 20}" y="{ry + 3}" font-size="10.5" font-weight="{"700" if is_on else "500"}" fill="{_safe(accent if is_on else "#475569")}">{_safe(_trunc(tname, 15))}</text>'
            )

    cx0 = fx + side_w + 20
    cw0 = fw - side_w - 40
    out.append(
        f'<text x="{cx0}" y="{body_y + 28}" font-size="16" font-weight="800" fill="#0f172a">{_safe(_trunc(nav_title, 42))}</text>'
    )
    if nav_sub:
        out.append(
            f'<text x="{cx0}" y="{body_y + 43}" font-size="10" fill="#64748b">{_safe(_trunc(nav_sub, 56))}</text>'
        )
    if cta or right_act:
        btn_lbl = cta.get("label") if cta else right_act
        out.append(
            f'<rect x="{cx0 + cw0 - 130}" y="{body_y + 12}" width="130" height="30" rx="8" fill="{_safe(accent)}"/>'
            f'<text x="{cx0 + cw0 - 65}" y="{body_y + 31}" text-anchor="middle" font-size="11" font-weight="700" fill="#ffffff">{_safe(_trunc(btn_lbl, 18))}</text>'
        )

    out.append(
        _render_content_blocks_svg(
            screen, x0=cx0, y0=body_y + 54, w=cw0, h_bottom=fx + fh - 16, cols=2, accent=accent
        )
    )
    out.append(
        _render_sheet_or_modal_overlay_svg(
            screen, frame_x=fx, frame_y=body_y, frame_w=fw, frame_h=body_h, frame_rx=12, viewport="pc", accent=accent
        )
    )
    out.append("</svg>")
    return "".join(out)


# ---------------------------------------------------------------------------
# Incremental Storyboard Normalization, Diffing, Patching & HTML Rendering
# ---------------------------------------------------------------------------


def _normalize_storyboard(raw: Dict[str, Any], default_slug: str, spec_info: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise SpeedyError(ErrorCode.INVALID_INPUT, "Storyboard JSON phải là một JSON object.")

    slug = sanitize_slug(str(raw.get("slug") or (spec_info or {}).get("slug") or default_slug))
    title = str(raw.get("title") or (spec_info or {}).get("title") or slug).strip()
    subtitle = str(raw.get("subtitle") or "Bản mẫu giao diện & luồng chuyển màn hình").strip()
    accent = str(raw.get("accent_color") or "#ea580c").strip()
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
        accent = "#ea580c"
    default_vp = str(raw.get("default_viewport") or "app").lower()
    if default_vp not in VIEWPORTS:
        default_vp = "app"

    flows_in = raw.get("flows")
    if not isinstance(flows_in, list):
        flows_in = []

    norm_flows: List[Dict[str, Any]] = []
    seen_screen_ids: set[str] = set()

    for f_idx, fl in enumerate(flows_in):
        if not isinstance(fl, dict):
            continue
        fid = sanitize_slug(str(fl.get("id") or f"flow-{f_idx + 1}"))
        forder = _safe_int(fl.get("order"), f_idx + 1)
        screens_in = fl.get("screens") if isinstance(fl.get("screens"), list) else []
        norm_screens: List[Dict[str, Any]] = []

        for s_idx, sc in enumerate(screens_in):
            if not isinstance(sc, dict):
                continue
            base_sid = sanitize_slug(str(sc.get("id") or f"{fid}-s{s_idx + 1}"))
            sid = base_sid
            dup_n = 2
            while sid in seen_screen_ids:
                sid = f"{base_sid}-{dup_n}"
                dup_n += 1
            seen_screen_ids.add(sid)

            sc_copy = dict(sc)
            sc_copy["id"] = sid
            sc_copy["order"] = _safe_int(sc.get("order"), s_idx + 1)
            sc_copy["title"] = str(sc.get("title") or f"Màn {s_idx + 1}").strip()
            sc_copy["screen_type"] = str(sc.get("screen_type") or "page").lower()
            norm_screens.append(sc_copy)

        norm_screens.sort(key=lambda item: (_safe_int(item.get("order"), 0), item["id"]))
        for new_idx, sc_item in enumerate(norm_screens, start=1):
            sc_item["order"] = new_idx

        if norm_screens:
            norm_flows.append(
                {
                    "id": fid,
                    "order": forder,
                    "title": str(fl.get("title") or f"Luồng {f_idx + 1}").strip(),
                    "subtitle": str(fl.get("subtitle") or "").strip(),
                    "screens": norm_screens,
                }
            )

    norm_flows.sort(key=lambda item: (_safe_int(item.get("order"), 0), item["id"]))
    for new_fidx, fl_item in enumerate(norm_flows, start=1):
        fl_item["order"] = new_fidx

    return {
        "schema_version": 2,
        "slug": slug,
        "spec_path": str(raw.get("spec_path") or (spec_info or {}).get("spec_rel") or ""),
        "spec_version": str(raw.get("spec_version") or (spec_info or {}).get("version") or "v1.0"),
        "theme": str(raw.get("theme") or "").strip() or None,
        "title": title,
        "subtitle": subtitle,
        "accent_color": accent,
        "default_viewport": default_vp,
        "has_ui_changes": bool(raw.get("has_ui_changes", True)),
        "no_ui_reason": raw.get("no_ui_reason"),
        "flows": norm_flows,
    }


def _resolve_transition_label(cur_screen: Dict[str, Any], next_screen: Dict[str, Any]) -> str:
    """Rút trích nhãn hành động chuyển tiếp giữa màn `S_i -> S_{i+1}` (ưu tiên `transition_to_next` -> `trigger` -> clause đầu của `caption`)."""
    for raw in (cur_screen.get("transition_to_next"), next_screen.get("trigger")):
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    cap = str(next_screen.get("caption") or next_screen.get("transition") or "").strip()
    if cap:
        for sep in ("->", "→", "=>"):
            if sep in cap:
                head = cap.split(sep, 1)[0].strip()
                if head:
                    return head
    return ""


def _build_storyboard_html(
    storyboard: Dict[str, Any],
    screen_assets: Dict[str, Dict[str, str]],
    *,
    asset_prefix: str = "",
    theme_id: str = DEFAULT_THEME_ID,
    renderer_used: str = "svg",
) -> str:
    title = _safe(storyboard.get("title") or "Specs View")
    subtitle = _safe(storyboard.get("subtitle") or "")
    spec_path = _safe(storyboard.get("spec_path") or "")
    spec_ver = _safe(storyboard.get("spec_version") or "v1.0")
    accent = _safe(storyboard.get("accent_color") or "#ea580c")
    default_vp = storyboard.get("default_viewport") if storyboard.get("default_viewport") in VIEWPORTS else "app"
    flows = storyboard.get("flows") or []
    total_screens = sum(len(f.get("screens") or []) for f in flows)
    renderer_label = "Chrome PNG" if renderer_used == "chrome" else "Theme SVG"

    flow_pills: List[str] = []
    flow_sections: List[str] = []
    js_flows_data: Dict[str, List[Dict[str, Any]]] = {}

    for fl in flows:
        fid = str(fl["id"])
        ftitle = _safe(fl.get("title"))
        screens = fl.get("screens") or []
        sc_count = len(screens)
        fsub = _safe(fl.get("subtitle") or "")
        meta_txt = f"{sc_count} màn" + (f" · {fsub}" if fsub else "")
        flow_pills.append(f'<a class="pill flow-jump" href="#flow-{_safe(fid)}">{ftitle} ({sc_count})</a>')

        js_screens: List[Dict[str, Any]] = []
        cards_html: List[str] = []

        for s_idx, sc in enumerate(screens):
            sid = str(sc["id"])
            s_order = int(sc["order"])
            s_title = str(sc.get("title") or "")
            s_type = str(sc.get("screen_type") or "page")
            s_caption = str(sc.get("caption") or sc.get("transition") or "")
            assets_map = screen_assets.get(sid, {})
            prefixed_map = {vp: f"{asset_prefix}{rel}" for vp, rel in assets_map.items()}

            js_screens.append(
                {
                    "id": sid,
                    "order": s_order,
                    "title": s_title,
                    "screen_type": s_type,
                    "caption": s_caption,
                    "assets": prefixed_map,
                }
            )

            imgs_html = "".join(
                f'<img class="vp-img vp-{vp}{"" if vp == default_vp else " hidden"}" src="{_safe(prefixed_map.get(vp, ""))}" alt="{_safe(s_title)} ({vp})" loading="lazy">'
                for vp in VIEWPORTS
            )
            type_badge = (
                f'<span class="stype-badge stype-{_safe(s_type)}">{_safe(s_type)}</span>'
                if s_type != "page"
                else ""
            )
            cap_html = f'<small class="screen-caption">{_safe(s_caption)}</small>' if s_caption else ""
            cards_html.append(
                f'<article class="screen-card" data-flow-id="{_safe(fid)}" data-screen-idx="{s_order - 1}" tabindex="0">'
                f'<div class="device-stage">{imgs_html}</div>'
                f'<div class="screen-label">'
                f'<strong>{s_order}. {_safe(s_title)}</strong> {type_badge}'
                f"{cap_html}"
                f"</div>"
                f"</article>"
            )

            if s_idx + 1 < sc_count:
                next_sc = screens[s_idx + 1]
                trans_full = _resolve_transition_label(sc, next_sc)
                trans_short = _trunc(trans_full, 22) if trans_full else ""
                pill_html = (
                    f'<span class="flow-trigger-pill">{_safe(trans_short)}</span>'
                    if trans_short
                    else ""
                )
                arrow_title = trans_full or f"Chuyển sang bước {s_order + 1}: {next_sc.get('title', '')}"
                cards_html.append(
                    f'<div class="flow-connector" data-flow-id="{_safe(fid)}" data-from-idx="{s_idx}" data-to-idx="{s_idx + 1}" title="{_safe(arrow_title)}" aria-label="{_safe(arrow_title)}">'
                    f'<div class="flow-arrow-line">'
                    f'<span class="flow-arrow-shaft"></span>'
                    f'<svg class="flow-arrow-head" viewBox="0 0 12 12" width="12" height="12" aria-hidden="true"><path d="M2 2 L10 6 L2 10 Z" fill="currentColor"/></svg>'
                    f"</div>"
                    f"{pill_html}"
                    f"</div>"
                )

        js_flows_data[fid] = js_screens

        # Khung Chạy luồng 1/N ở đầu mỗi hàng (giống bảng mẫu Lửng)
        first_sc = js_screens[0]
        player_imgs = "".join(
            f'<img class="player-img vp-{vp}{"" if vp == default_vp else " hidden"}" data-vp="{vp}" src="{_safe(first_sc["assets"].get(vp, ""))}" alt="Flow preview">'
            for vp in VIEWPORTS
        )
        segs = "".join(
            f'<button type="button" class="prog-seg{" on" if i == 0 else ""}" data-step="{i}" aria-label="Bước {i + 1}"></button>'
            for i in range(sc_count)
        )
        player_card = (
            f'<div class="player-card" data-player-flow="{_safe(fid)}">'
            f'<div class="device-stage player-stage">{player_imgs}</div>'
            f'<div class="player-controls">'
            f'<div class="player-top">'
            f'<span class="player-status">Chạy luồng · <b class="player-step-num">1</b>/{sc_count}</span>'
            f'<button type="button" class="player-btn" data-toggle-play="{_safe(fid)}" title="Chạy / Tạm dừng luồng">▶</button>'
            f"</div>"
            f'<div class="prog-bar">{segs}</div>'
            f'<small class="player-step-title">1. {_safe(first_sc["title"])}</small>'
            f"</div>"
            f"</div>"
        )

        flow_sections.append(
            f'<section class="flow-lane" id="flow-{_safe(fid)}" data-search="{_safe((fl.get("title", "") + " " + " ".join(s.get("title", "") for s in screens)).lower())}">'
            f'<div class="flow-head">'
            f'<div><h2>{ftitle}</h2><p class="flow-meta">{meta_txt}</p></div>'
            f'<div class="lane-nav">'
            f'<button type="button" class="scroll-btn" data-scroll-dir="-1" data-target="track-{_safe(fid)}" aria-label="Cuộn trái">←</button>'
            f'<button type="button" class="scroll-btn" data-scroll-dir="1" data-target="track-{_safe(fid)}" aria-label="Cuộn phải">→</button>'
            f"</div>"
            f"</div>"
            f'<div class="screen-track" id="track-{_safe(fid)}">'
            f"{player_card}"
            f'{"".join(cards_html)}'
            f"</div>"
            f"</section>"
        )

    flows_json_safe = (
        json.dumps(js_flows_data, ensure_ascii=False)
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
    )

    return f"""<!doctype html>
<html lang="vi" data-viewport="{_safe(default_vp)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Speedy Specs View — {title}</title>
<style>
:root {{ --bg:#fcfcfd; --fg:#17181c; --muted:#6f7683; --line:#e8e9ee; --accent:#06c755; --accent-ink:#058a44; --brand:{accent}; --code-bg:#f1f2f6; --surface:#ffffff; --warn:#b7791f; --cost:#3b82f6; }}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{ --bg:#0f1013; --fg:#e9eaee; --muted:#989fac; --line:#24262d; --accent-ink:#41d98a; --code-bg:#1b1d24; --surface:#14161b; --warn:#f6ad55; --cost:#60a5fa; }} }}
:root[data-theme="dark"] {{ --bg:#0f1013; --fg:#e9eaee; --muted:#989fac; --line:#24262d; --accent-ink:#41d98a; --code-bg:#1b1d24; --surface:#14161b; --warn:#f6ad55; --cost:#60a5fa; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--fg); font-size:14px; line-height:1.6; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Hiragino Kaku Gothic ProN",sans-serif; }}
.shell {{ max-width:1600px; margin:0 auto; padding:24px 32px 100px; }}
.header {{ display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:16px; border-bottom:1px solid var(--line); padding-bottom:18px; margin-bottom:18px; }}
.brand-row {{ display:flex; align-items:center; gap:12px; }}
.brand-badge {{ width:36px; height:36px; border-radius:10px; background:var(--brand); color:#fff; font-weight:800; font-size:17px; display:flex; align-items:center; justify-content:center; flex-shrink:0; }}
.meta {{ color:var(--muted); font-size:11px; font-weight:700; letter-spacing:.08em; text-transform:uppercase; margin:0 0 2px; }}
h1 {{ font-size:24px; margin:0; letter-spacing:-.01em; }}
.toolbar {{ position:sticky; top:0; z-index:40; background:var(--bg); padding:10px 0 12px; border-bottom:1px solid var(--line); margin-bottom:24px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; }}
.vp-switch {{ display:inline-flex; background:var(--surface); border:1px solid var(--line); border-radius:10px; padding:3px; gap:3px; }}
.vp-btn {{ border:0; background:none; color:var(--muted); font-size:12.5px; font-weight:700; padding:6px 14px; border-radius:7px; cursor:pointer; }}
.vp-btn:hover {{ color:var(--fg); }}
.vp-btn.active {{ background:var(--accent); color:#ffffff; }}
.tool-right {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
.filter-input {{ background:var(--surface); color:var(--fg); border:1px solid var(--line); border-radius:8px; padding:6px 12px; font-size:12.5px; outline:none; min-width:200px; }}
.filter-input:focus {{ border-color:var(--accent); }}
.theme-btn {{ background:var(--surface); color:var(--fg); border:1px solid var(--line); border-radius:8px; padding:6px 12px; font-size:12px; font-weight:600; cursor:pointer; }}
.pills-bar {{ display:flex; flex-wrap:wrap; gap:6px; margin-bottom:20px; }}
.pill {{ display:inline-block; border:1px solid var(--line); background:var(--surface); border-radius:999px; padding:4px 11px; color:var(--muted); font-size:12px; text-decoration:none; font-weight:600; }}
.pill:hover {{ border-color:var(--accent); color:var(--accent-ink); }}
.flow-lane {{ margin-bottom:40px; padding-bottom:28px; border-bottom:1px solid var(--line); }}
.flow-head {{ display:flex; justify-content:space-between; align-items:flex-end; gap:16px; margin-bottom:14px; }}
.flow-head h2 {{ font-size:18px; margin:0 0 2px; }}
.flow-meta {{ margin:0; color:var(--muted); font-size:12.5px; }}
.lane-nav {{ display:flex; gap:6px; }}
.scroll-btn {{ width:30px; height:30px; border-radius:50%; border:1px solid var(--line); background:var(--surface); color:var(--fg); cursor:pointer; font-weight:700; }}
.scroll-btn:hover {{ border-color:var(--accent); color:var(--accent-ink); }}
.screen-track {{ display:flex; align-items:flex-start; gap:12px; overflow-x:auto; padding:4px 2px 12px; scroll-behavior:smooth; }}
.player-card, .screen-card {{ flex:0 0 auto; background:var(--surface); border:1px solid var(--line); border-radius:16px; padding:10px; transition:border-color .15s, transform .15s, box-shadow .15s; }}
.player-card {{ border-color:var(--accent); background:var(--code-bg); margin-right:6px; }}
.screen-card {{ cursor:pointer; }}
.screen-card:hover {{ border-color:var(--accent); transform:translateY(-2px); }}
.screen-card.is-active-step {{ border-color:var(--accent); box-shadow:0 0 0 2px rgba(6,199,85,0.18); }}
.flow-connector {{ flex:0 0 auto; align-self:center; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:6px; min-width:54px; max-width:118px; padding:0 2px; color:var(--muted); transition:color .18s, transform .18s; }}
.flow-arrow-line {{ display:flex; align-items:center; width:100%; justify-content:center; }}
.flow-arrow-shaft {{ flex:1; min-width:26px; height:2px; background:currentColor; border-radius:2px; opacity:0.65; }}
.flow-arrow-head {{ flex-shrink:0; margin-left:-2px; }}
.flow-trigger-pill {{ font-size:10.5px; font-weight:600; line-height:1.25; text-align:center; padding:3px 8px; border-radius:999px; background:var(--surface); border:1px solid var(--line); color:var(--muted); max-width:116px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.flow-connector.active {{ color:var(--accent); transform:scale(1.04); }}
.flow-connector.active .flow-arrow-shaft {{ opacity:1; }}
.flow-connector.active .flow-trigger-pill {{ border-color:var(--accent); color:var(--accent-ink); background:var(--code-bg); }}
.meta-pill {{ display:inline-block; padding:1px 7px; border-radius:999px; border:1px solid var(--line); background:var(--surface); color:var(--fg); font-size:10.5px; font-weight:700; letter-spacing:0; text-transform:none; margin-left:4px; }}
html[data-viewport="app"] .player-card, html[data-viewport="app"] .screen-card {{ width:236px; }}
html[data-viewport="tablet"] .player-card, html[data-viewport="tablet"] .screen-card {{ width:376px; }}
html[data-viewport="pc"] .player-card, html[data-viewport="pc"] .screen-card {{ width:432px; }}
.device-stage img {{ width:100%; height:auto; display:block; border-radius:10px; }}
.hidden {{ display:none !important; }}
.screen-label {{ margin-top:8px; padding:0 4px; }}
.screen-label strong {{ font-size:12.5px; color:var(--fg); }}
.screen-caption {{ display:block; color:var(--muted); font-size:11.5px; margin-top:2px; }}
.stype-badge {{ display:inline-block; font-size:10px; font-weight:700; text-transform:uppercase; padding:1px 6px; border-radius:999px; margin-left:4px; border:1px solid var(--line); color:var(--cost); }}
.stype-sheet, .stype-modal {{ color:var(--warn); border-color:var(--warn); }}
.stype-success {{ color:var(--accent-ink); border-color:var(--accent); }}
.player-controls {{ margin-top:8px; padding:0 4px; }}
.player-top {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:6px; }}
.player-status {{ font-size:11.5px; color:var(--muted); font-weight:600; }}
.player-btn {{ width:26px; height:26px; border-radius:6px; border:1px solid var(--line); background:var(--surface); color:var(--fg); cursor:pointer; font-size:11px; }}
.prog-bar {{ display:flex; gap:4px; margin-bottom:6px; }}
.prog-seg {{ flex:1; height:4px; border:0; border-radius:2px; background:var(--line); cursor:pointer; padding:0; }}
.prog-seg.on {{ background:var(--accent); }}
.player-step-title {{ display:block; font-size:11.5px; color:var(--fg); font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.lightbox {{ display:none; position:fixed; inset:0; z-index:1000; background:rgba(0,0,0,0.78); backdrop-filter:blur(8px); align-items:center; justify-content:center; padding:20px; }}
.lightbox.open {{ display:flex; }}
.lb-box {{ background:var(--surface); border:1px solid var(--line); border-radius:16px; padding:18px 22px; max-width:92vw; max-height:92vh; display:flex; flex-direction:column; align-items:center; gap:12px; }}
.lb-top {{ width:100%; display:flex; justify-content:space-between; align-items:center; gap:16px; }}
.lb-stage img {{ max-height:72vh; max-width:84vw; width:auto; height:auto; display:block; }}
.lb-nav {{ display:flex; align-items:center; gap:12px; }}
@media (max-width:900px) {{ .shell {{ padding:16px 14px 64px; }} }}
</style>
</head>
<body>
<div class="shell">
  <header class="header">
    <div class="brand-row">
      <div class="brand-badge">{_safe((storyboard.get("title") or "S")[:1].upper())}</div>
      <div>
        <p class="meta">Speedy Specs View · {spec_ver} · {len(flows)} luồng · {total_screens} màn ({spec_path}) <span class="meta-pill">Theme: {_safe(theme_id)}</span> <span class="meta-pill">{_safe(renderer_label)}</span></p>
        <h1>{title}</h1>
      </div>
    </div>
    <p class="flow-meta">{subtitle} · Bấm một màn để chạy thử cỡ lớn</p>
  </header>

  <div class="toolbar">
    <div class="vp-switch" role="tablist" aria-label="Chọn giao diện thiết bị">
      <button type="button" class="vp-btn{" active" if default_vp == "app" else ""}" data-set-vp="app">📱 App (iOS)</button>
      <button type="button" class="vp-btn{" active" if default_vp == "tablet" else ""}" data-set-vp="tablet">📲 Tablet (iPad)</button>
      <button type="button" class="vp-btn{" active" if default_vp == "pc" else ""}" data-set-vp="pc">💻 PC (Desktop)</button>
    </div>
    <div class="tool-right">
      <input type="search" class="filter-input" id="flow-filter" placeholder="Lọc luồng hoặc tên màn..." aria-label="Lọc luồng">
      <button type="button" class="theme-btn" id="theme-toggle">🌓 Sáng / Tối</button>
    </div>
  </div>

  <div class="pills-bar">{"".join(flow_pills)}</div>
  <main>{"".join(flow_sections)}</main>
</div>

<div class="lightbox" id="lightbox">
  <div class="lb-box">
    <div class="lb-top">
      <div><strong id="lb-title"></strong><small class="screen-caption" id="lb-caption"></small></div>
      <button type="button" class="theme-btn" id="lb-close">✖ Đóng (ESC)</button>
    </div>
    <div class="lb-stage"><img id="lb-img" src="" alt="Preview"></div>
    <div class="lb-nav">
      <button type="button" class="theme-btn" id="lb-prev">← Bước trước</button>
      <span class="flow-meta" id="lb-counter"></span>
      <button type="button" class="theme-btn" id="lb-next">Bước tiếp →</button>
    </div>
  </div>
</div>

<script>
const FLOWS = {flows_json_safe};
let currentVp = document.documentElement.dataset.viewport || 'app';
const playerState = {{}};

function setViewport(vp) {{
  currentVp = vp;
  document.documentElement.dataset.viewport = vp;
  document.querySelectorAll('.vp-btn').forEach(b => b.classList.toggle('active', b.dataset.setVp === vp));
  document.querySelectorAll('.vp-img, .player-img').forEach(img => {{
    img.classList.toggle('hidden', !img.classList.contains('vp-' + vp));
  }});
  if (lbState.flowId) renderLightbox();
}}

document.querySelectorAll('.vp-btn').forEach(btn => {{
  btn.addEventListener('click', () => setViewport(btn.dataset.setVp));
}});

document.getElementById('theme-toggle').addEventListener('click', () => {{
  const root = document.documentElement;
  const isDark = root.dataset.theme === 'dark' || (!root.dataset.theme && window.matchMedia('(prefers-color-scheme: dark)').matches);
  root.dataset.theme = isDark ? 'light' : 'dark';
}});

document.getElementById('flow-filter').addEventListener('input', e => {{
  const q = e.target.value.trim().toLowerCase();
  document.querySelectorAll('.flow-lane').forEach(sec => {{
    sec.style.display = (!q || (sec.dataset.search || '').includes(q)) ? '' : 'none';
  }});
}});

document.querySelectorAll('.scroll-btn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    const track = document.getElementById(btn.dataset.target);
    if (track) track.scrollBy({{ left: Number(btn.dataset.scrollDir) * 340, behavior: 'smooth' }});
  }});
}});

function updatePlayerStep(fid, stepIdx) {{
  const screens = FLOWS[fid] || [];
  if (!screens.length) return;
  const idx = ((stepIdx % screens.length) + screens.length) % screens.length;
  playerState[fid] = playerState[fid] || {{ idx: 0, timer: null }};
  playerState[fid].idx = idx;
  const sc = screens[idx];
  const card = document.querySelector(`.player-card[data-player-flow="${{fid}}"]`);
  if (!card) return;
  card.querySelectorAll('.player-img').forEach(img => {{
    const vp = img.dataset.vp;
    if (sc.assets[vp]) img.src = sc.assets[vp];
  }});
  card.querySelector('.player-step-num').textContent = String(idx + 1);
  card.querySelector('.player-step-title').textContent = `${{sc.order}}. ${{sc.title}}`;
  card.querySelectorAll('.prog-seg').forEach((seg, i) => seg.classList.toggle('on', i <= idx));
  const lane = document.getElementById('flow-' + fid);
  if (lane) {{
    lane.querySelectorAll('.screen-card').forEach(scEl => {{
      scEl.classList.toggle('is-active-step', Number(scEl.dataset.screenIdx) === idx);
    }});
    lane.querySelectorAll('.flow-connector').forEach(conn => {{
      conn.classList.toggle('active', Number(conn.dataset.toIdx) === idx);
    }});
  }}
}}

document.querySelectorAll('.player-card').forEach(card => {{
  const fid = card.dataset.playerFlow;
  playerState[fid] = {{ idx: 0, timer: null }};
  card.querySelectorAll('.prog-seg').forEach(seg => {{
    seg.addEventListener('click', () => updatePlayerStep(fid, Number(seg.dataset.step)));
  }});
  const playBtn = card.querySelector('[data-toggle-play]');
  playBtn.addEventListener('click', () => {{
    const st = playerState[fid];
    if (st.timer) {{
      clearInterval(st.timer);
      st.timer = null;
      playBtn.textContent = '▶';
    }} else {{
      playBtn.textContent = '⏸';
      st.timer = setInterval(() => updatePlayerStep(fid, st.idx + 1), 1600);
    }}
  }});
}});

const lb = document.getElementById('lightbox');
const lbState = {{ flowId: null, idx: 0 }};
function renderLightbox() {{
  const screens = FLOWS[lbState.flowId] || [];
  if (!screens.length) return;
  const sc = screens[lbState.idx];
  document.getElementById('lb-title').textContent = `${{sc.order}}. ${{sc.title}}`;
  document.getElementById('lb-caption').textContent = sc.caption || '';
  document.getElementById('lb-img').src = sc.assets[currentVp] || '';
  document.getElementById('lb-counter').textContent = `Màn ${{lbState.idx + 1}} / ${{screens.length}} (${{currentVp.toUpperCase()}})`;
}}
document.querySelectorAll('.screen-card').forEach(card => {{
  card.addEventListener('click', () => {{
    lbState.flowId = card.dataset.flowId;
    lbState.idx = Number(card.dataset.screenIdx);
    renderLightbox();
    lb.classList.add('open');
  }});
}});
document.getElementById('lb-close').addEventListener('click', () => lb.classList.remove('open'));
lb.addEventListener('click', e => {{ if (e.target === lb) lb.classList.remove('open'); }});
document.getElementById('lb-prev').addEventListener('click', () => {{
  const n = (FLOWS[lbState.flowId] || []).length;
  if (n) {{ lbState.idx = (lbState.idx - 1 + n) % n; renderLightbox(); }}
}});
document.getElementById('lb-next').addEventListener('click', () => {{
  const n = (FLOWS[lbState.flowId] || []).length;
  if (n) {{ lbState.idx = (lbState.idx + 1) % n; renderLightbox(); }}
}});
document.addEventListener('keydown', e => {{
  if (!lb.classList.contains('open')) return;
  if (e.key === 'Escape') lb.classList.remove('open');
  if (e.key === 'ArrowLeft') document.getElementById('lb-prev').click();
  if (e.key === 'ArrowRight') document.getElementById('lb-next').click();
}});
</script>
</body>
</html>
"""


def _unlink_if_exists(path: Path) -> None:
    if path.is_file():
        try:
            path.unlink()
        except OSError:
            pass


def render_storyboard(
    layout: WorkspaceLayout,
    storyboard_payload: Dict[str, Any],
    *,
    spec_path: Optional[str] = None,
    theme: Optional[str] = None,
    renderer: str = "auto",
    grounding_payload: Optional[Dict[str, Any]] = None,
    open_browser: bool = False,
) -> SpecsViewResult:
    """
    Render Storyboard từ JSON có kiểm tra Incremental Hash + Theme SSOT + Chrome/SVG Renderer:
    - Nếu `has_ui_changes == False` -> trả ngay `NO_UI_MESSAGE` và không sinh lại ảnh.
    - Tự phân giải Theme (explicit -> setup.json -> spec -> fallback `1.default`).
    - Nếu `renderer == "auto"` và có Headless Chrome cục bộ -> biên dịch HTML5/CSS3 nạp đúng token của Theme
      và rasterize ra PNG; tự fallback về Theme-Aware SVG nếu không có Chrome hoặc `--renderer svg`.
    - Chỉ tạo lại file ảnh trong `assets/` cho các màn hình mới hoặc có `content_hash` thay đổi;
      tái sử dụng nguyên vẹn file ảnh của các màn không đổi (kể cả khi đổi `order` hoặc sửa `transition_to_next`!).
    """
    spec_info: Optional[Dict[str, Any]] = None
    try:
        spec_info = discover_target_spec(layout, spec_path or storyboard_payload.get("spec_path") or None)
    except SpeedyError:
        spec_info = None

    if storyboard_payload.get("has_ui_changes") is False:
        return record_no_ui_specs_view(
            layout,
            spec_path=spec_info["spec_rel"] if spec_info else spec_path,
            slug=storyboard_payload.get("slug"),
            reason=storyboard_payload.get("no_ui_reason"),
        )

    sb = _normalize_storyboard(storyboard_payload, "specs", spec_info)
    if not sb["flows"]:
        return record_no_ui_specs_view(
            layout,
            spec_path=spec_info["spec_rel"] if spec_info else spec_path,
            slug=sb["slug"],
            reason="Storyboard không có màn hình giao diện nào.",
        )

    spec_text = ""
    if spec_info and spec_info["spec_abs"].is_file():
        spec_text = spec_info["spec_abs"].read_text(encoding="utf-8", errors="replace")[:8000]

    theme_ctx = resolve_theme_context(
        layout,
        explicit_theme=theme or sb.get("theme"),
        spec_text=spec_text,
        grounding=grounding_payload,
    )
    sb["theme"] = theme_ctx["theme_id"]
    if not storyboard_payload.get("accent_color"):
        sb["accent_color"] = theme_ctx["accent_hex"]

    req_renderer = str(renderer or "auto").lower()
    chrome_bin = find_chrome_binary() if req_renderer in {"auto", "chrome"} else None
    effective_renderer = "chrome" if chrome_bin else "svg"
    actual_renderer_used = effective_renderer

    slug = sb["slug"]
    out_dir = layout.reports_dir / "specs-view" / slug
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    storyboard_file = out_dir / "storyboard.json"
    manifest_file = out_dir / "manifest.json"
    html_file = out_dir / "index.html"
    root_html_file = layout.reports_dir / "specs-view" / "index.html"

    prev_manifest = read_json_safe(manifest_file) if manifest_file.is_file() else {}
    prev_screens: Dict[str, Any] = prev_manifest.get("screens") if isinstance(prev_manifest.get("screens"), dict) else {}

    accent = sb["accent_color"]
    new_screens_meta: Dict[str, Any] = {}
    screen_assets_rel: Dict[str, Dict[str, str]] = {}
    root_screen_assets_rel: Dict[str, Dict[str, str]] = {}
    generated_ids: List[str] = []
    reused_ids: List[str] = []

    target_ext = "png" if effective_renderer == "chrome" else "svg"

    for fl in sb["flows"]:
        fid = fl["id"]
        for sc in fl["screens"]:
            sid = sc["id"]
            chash = compute_screen_content_hash(
                sc,
                accent,
                theme_hash=theme_ctx["theme_hash"],
                grounding_hash=theme_ctx["grounding_hash"],
                renderer_mode=effective_renderer,
            )
            custom_imgs = sc.get("custom_images") if isinstance(sc.get("custom_images"), dict) else {}

            prev_entry = prev_screens.get(sid) if isinstance(prev_screens.get(sid), dict) else {}
            prev_assets = prev_entry.get("assets") if isinstance(prev_entry.get("assets"), dict) else {}
            expected_assets: Dict[str, str] = {}
            expected_root_assets: Dict[str, str] = {}
            all_exist = True

            for vp in VIEWPORTS:
                if custom_imgs.get(vp):
                    custom_abs = resolve_within_scope(layout.root, str(custom_imgs[vp]))
                    if not custom_abs.is_file():
                        raise SpeedyError(
                            ErrorCode.NOT_FOUND,
                            f"File custom_images['{vp}'] không tồn tại: {custom_imgs[vp]}",
                            path=str(custom_imgs[vp]),
                        )
                    expected_assets[vp] = Path(os.path.relpath(str(custom_abs), str(out_dir))).as_posix()
                    expected_root_assets[vp] = Path(os.path.relpath(str(custom_abs), str(root_html_file.parent))).as_posix()
                    _unlink_if_exists(assets_dir / f"{sid}-{vp}.svg")
                    _unlink_if_exists(assets_dir / f"{sid}-{vp}.png")
                else:
                    rel_asset = prev_assets.get(vp) if prev_entry.get("content_hash") == chash else f"assets/{sid}-{vp}.{target_ext}"
                    if not isinstance(rel_asset, str) or not rel_asset:
                        rel_asset = f"assets/{sid}-{vp}.{target_ext}"
                    expected_assets[vp] = rel_asset
                    expected_root_assets[vp] = f"{slug}/{rel_asset}"
                    if not (out_dir / rel_asset).is_file():
                        all_exist = False

            if prev_entry.get("content_hash") == chash and all_exist:
                reused_ids.append(sid)
                updated_ts = prev_entry.get("updated_at") or utc_now_iso()
            else:
                need_asset_gen = False
                for vp in VIEWPORTS:
                    if not custom_imgs.get(vp):
                        rendered_png = False
                        if effective_renderer == "chrome" and chrome_bin:
                            html_doc = compile_screen_html(sc, vp, theme_ctx)
                            png_path = assets_dir / f"{sid}-{vp}.png"
                            rendered_png = render_html_to_png(chrome_bin, html_doc, png_path, vp)
                            if rendered_png:
                                expected_assets[vp] = f"assets/{sid}-{vp}.png"
                                expected_root_assets[vp] = f"{slug}/assets/{sid}-{vp}.png"
                                _unlink_if_exists(assets_dir / f"{sid}-{vp}.svg")
                        if not rendered_png:
                            svg_str = render_screen_svg(sc, vp, accent=accent, theme_tokens=theme_ctx["tokens"])
                            atomic_write_bytes(assets_dir / f"{sid}-{vp}.svg", svg_str.encode("utf-8"))
                            expected_assets[vp] = f"assets/{sid}-{vp}.svg"
                            expected_root_assets[vp] = f"{slug}/assets/{sid}-{vp}.svg"
                            _unlink_if_exists(assets_dir / f"{sid}-{vp}.png")
                            if effective_renderer == "chrome":
                                actual_renderer_used = "svg"
                        need_asset_gen = True
                if need_asset_gen or prev_entry.get("content_hash") != chash:
                    generated_ids.append(sid)
                updated_ts = utc_now_iso()

            screen_assets_rel[sid] = expected_assets
            root_screen_assets_rel[sid] = expected_root_assets
            new_screens_meta[sid] = {
                "flow_id": fid,
                "order": sc["order"],
                "title": sc["title"],
                "screen_type": sc["screen_type"],
                "content_hash": chash,
                "assets": expected_assets,
                "updated_at": updated_ts,
            }

    # Xóa ảnh cũ (.svg / .png) của các màn đã bị gỡ khỏi spec
    removed_ids = sorted(set(prev_screens.keys()) - set(new_screens_meta.keys()))
    for r_id in removed_ids:
        for vp in VIEWPORTS:
            _unlink_if_exists(assets_dir / f"{r_id}-{vp}.svg")
            _unlink_if_exists(assets_dir / f"{r_id}-{vp}.png")

    atomic_write_json(storyboard_file, sb)
    new_manifest = {
        "schema_version": 2,
        "slug": slug,
        "spec_path": sb["spec_path"],
        "spec_version": sb["spec_version"],
        "spec_checksum": spec_info["checksum"] if spec_info else prev_manifest.get("spec_checksum"),
        "theme_id": theme_ctx["theme_id"],
        "theme_source": theme_ctx["theme_source"],
        "renderer_used": actual_renderer_used,
        "last_status": "rendered",
        "flows_count": len(sb["flows"]),
        "screens_count": len(new_screens_meta),
        "screens": new_screens_meta,
        "updated_at": utc_now_iso(),
    }
    atomic_write_json(manifest_file, new_manifest)

    slug_html_bytes = _build_storyboard_html(
        sb,
        screen_assets_rel,
        asset_prefix="",
        theme_id=theme_ctx["theme_id"],
        renderer_used=actual_renderer_used,
    ).encode("utf-8")
    root_html_bytes = _build_storyboard_html(
        sb,
        root_screen_assets_rel,
        asset_prefix="",
        theme_id=theme_ctx["theme_id"],
        renderer_used=actual_renderer_used,
    ).encode("utf-8")

    if not html_file.exists():
        atomic_write_bytes(html_file, slug_html_bytes)
        status = "created"
    elif html_file.read_bytes() == slug_html_bytes and not generated_ids and not removed_ids:
        status = "unchanged"
    else:
        atomic_write_bytes(html_file, slug_html_bytes)
        status = "updated"

    atomic_write_bytes(root_html_file, root_html_bytes)

    if open_browser:
        webbrowser.open(html_file.as_uri())

    return SpecsViewResult(
        status=status,
        message=(
            f"Đã kết xuất Specs Storyboard ({len(generated_ids)} màn tạo mới/cập nhật, "
            f"{len(reused_ids)} màn tái sử dụng cache · Theme: {theme_ctx['theme_id']} · Renderer: {actual_renderer_used})."
        ),
        slug=slug,
        html_path=html_file,
        root_html_path=root_html_file,
        storyboard_path=storyboard_file,
        manifest_path=manifest_file,
        generated_screens=generated_ids,
        reused_screens=reused_ids,
        removed_screens=removed_ids,
        flows_count=len(sb["flows"]),
        screens_count=len(new_screens_meta),
        theme_id=theme_ctx["theme_id"],
        renderer_used=actual_renderer_used,
    )


def apply_storyboard_patch(
    layout: WorkspaceLayout,
    *,
    slug: str,
    patch_payload: Dict[str, Any],
    spec_path: Optional[str] = None,
    theme: Optional[str] = None,
    renderer: str = "auto",
    grounding_payload: Optional[Dict[str, Any]] = None,
    open_browser: bool = False,
) -> SpecsViewResult:
    """
    Áp dụng bản vá Delta JSON vào `storyboard.json` hiện có rồi gọi `render_storyboard`:
    - Cho phép LLM chỉ gửi đúng màn hình thêm/sửa/xóa và thứ tự mới (`screen_orders` / `flow_order`)
      thay vì phải sinh lại toàn bộ JSON lớn (tiết kiệm 70%–90% output token!).
    """
    if not isinstance(patch_payload, dict):
        raise SpeedyError(ErrorCode.INVALID_INPUT, "patch_payload phải là JSON object.")

    if patch_payload.get("has_ui_changes") is False:
        return record_no_ui_specs_view(
            layout,
            spec_path=spec_path or patch_payload.get("spec_path"),
            slug=slug,
            reason=patch_payload.get("no_ui_reason"),
        )

    target_slug = sanitize_slug(slug)
    sb_path = layout.reports_dir / "specs-view" / target_slug / "storyboard.json"
    if not sb_path.is_file():
        # Nếu chưa có storyboard cũ, coi patch như bản khởi tạo nếu có trường flows
        if isinstance(patch_payload.get("flows"), list):
            merged_init = dict(patch_payload)
            merged_init["slug"] = target_slug
            return render_storyboard(
                layout,
                merged_init,
                spec_path=spec_path,
                theme=theme,
                renderer=renderer,
                grounding_payload=grounding_payload,
                open_browser=open_browser,
            )
        raise SpeedyError(
            ErrorCode.NOT_FOUND,
            f"Chưa có storyboard.json cho '{target_slug}'. Hãy dùng `specs-view render` cho lần đầu tiên.",
        )

    current = read_json_safe(sb_path)
    for meta_key in ("title", "subtitle", "spec_version", "accent_color", "default_viewport", "spec_path", "theme"):
        if patch_payload.get(meta_key):
            current[meta_key] = patch_payload[meta_key]

    flows_by_id: Dict[str, Dict[str, Any]] = {
        str(f["id"]): dict(f, screens=[dict(s) for s in (f.get("screens") or [])])
        for f in (current.get("flows") or [])
        if isinstance(f, dict) and f.get("id")
    }

    # 1. Xóa flow / screen theo ID
    for rm_fid in patch_payload.get("remove_flow_ids") or []:
        flows_by_id.pop(sanitize_slug(str(rm_fid)), None)

    rm_sids = {sanitize_slug(str(x)) for x in (patch_payload.get("remove_screen_ids") or [])}
    if rm_sids:
        for fl in flows_by_id.values():
            fl["screens"] = [s for s in fl["screens"] if s.get("id") not in rm_sids]

    # 2. Thêm / cập nhật metadata của flow
    for uf in patch_payload.get("upsert_flows") or []:
        if not isinstance(uf, dict) or not uf.get("id"):
            continue
        fid = sanitize_slug(str(uf["id"]))
        if fid not in flows_by_id:
            flows_by_id[fid] = {
                "id": fid,
                "order": uf.get("order", len(flows_by_id) + 1),
                "title": uf.get("title", fid),
                "subtitle": uf.get("subtitle", ""),
                "screens": list(uf.get("screens") or []),
            }
        else:
            for k in ("title", "subtitle", "order"):
                if uf.get(k) is not None:
                    flows_by_id[fid][k] = uf[k]
            if isinstance(uf.get("screens"), list):
                flows_by_id[fid]["screens"] = list(uf["screens"])

    # 3. Thêm / sửa từng screen riêng lẻ (chỉ thay thế đúng screen đó!)
    for us in patch_payload.get("upsert_screens") or []:
        if not isinstance(us, dict) or not us.get("id"):
            continue
        sid = sanitize_slug(str(us["id"]))
        target_fid = sanitize_slug(str(us.get("flow_id") or ""))
        if not target_fid:
            # Tìm flow đang chứa screen này
            target_fid = next(
                (fid for fid, fl in flows_by_id.items() if any(s.get("id") == sid for s in fl["screens"])),
                next(iter(flows_by_id.keys()), "main-flow"),
            )
        if target_fid not in flows_by_id:
            flows_by_id[target_fid] = {
                "id": target_fid,
                "order": len(flows_by_id) + 1,
                "title": target_fid,
                "subtitle": "",
                "screens": [],
            }
        # Nếu màn đã tồn tại trong một flow khác và đổi flow_id -> gỡ khỏi flow cũ
        for fid_other, fl_other in flows_by_id.items():
            if fid_other != target_fid:
                fl_other["screens"] = [s for s in fl_other["screens"] if s.get("id") != sid]

        fl_screens = flows_by_id[target_fid]["screens"]
        existing_idx = next((i for i, s in enumerate(fl_screens) if s.get("id") == sid), None)
        clean_sc = {k: v for k, v in us.items() if k != "flow_id"}
        clean_sc["id"] = sid
        if existing_idx is not None:
            merged_sc = dict(fl_screens[existing_idx])
            merged_sc.update(clean_sc)
            fl_screens[existing_idx] = merged_sc
        else:
            fl_screens.append(clean_sc)

    # 4. Cập nhật thứ tự màn hình trong từng flow (`screen_orders`: {"flow_id": ["s1", "s2", ...]})
    screen_orders = patch_payload.get("screen_orders")
    if isinstance(screen_orders, dict):
        for raw_fid, ordered_sids in screen_orders.items():
            fid = sanitize_slug(str(raw_fid))
            if fid in flows_by_id and isinstance(ordered_sids, list):
                rank_map = {sanitize_slug(str(sid)): idx + 1 for idx, sid in enumerate(ordered_sids)}
                offset = len(rank_map)
                for orig_idx, sc in enumerate(flows_by_id[fid]["screens"], start=1):
                    if sc.get("id") in rank_map:
                        sc["order"] = rank_map[sc["id"]]
                    else:
                        sc["order"] = offset + orig_idx
                flows_by_id[fid]["screens"].sort(key=lambda s: (_safe_int(s.get("order"), 999), s.get("id", "")))

    # 5. Cập nhật thứ tự các flow (`flow_order`: ["flow-1", "flow-2"])
    flow_order = patch_payload.get("flow_order")
    if isinstance(flow_order, list):
        f_rank = {sanitize_slug(str(fid)): idx + 1 for idx, fid in enumerate(flow_order)}
        f_offset = len(f_rank)
        for orig_fidx, (fid, fl) in enumerate(flows_by_id.items(), start=1):
            fl["order"] = f_rank[fid] if fid in f_rank else (f_offset + orig_fidx)

    current["flows"] = sorted(flows_by_id.values(), key=lambda f: (_safe_int(f.get("order"), 999), f["id"]))
    current["has_ui_changes"] = True
    return render_storyboard(
        layout,
        current,
        spec_path=spec_path,
        theme=theme,
        renderer=renderer,
        grounding_payload=grounding_payload,
        open_browser=open_browser,
    )
