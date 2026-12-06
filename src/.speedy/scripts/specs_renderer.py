"""
specs_renderer.py — Theme-Compiled Predictive UI Renderer cho Speedy `/specs-view` (v2).

Trách nhiệm (SOLID-S):
1. `resolve_theme_context`: Đọc trực tiếp CSS Tokens từ `.speedy/docs/themes/<theme>/1.DESIGN_SYSTEM_AND_TOKENS.md`
   theo chuỗi ưu tiên tất định (explicit -> setup.json -> spec text -> fallback `1.default`).
2. `detect_existing_web_app`: Phát hiện dự án đã có mã nguồn Web/Frontend sẵn để bật Chrome HITL Grounding.
3. `compile_screen_html`: Biên dịch Compositional Layout AST (`layout`) và/hoặc Declarative Blocks (v1)
   + Technical Blueprint `asset_slot` thành HTML5/CSS3 thật nạp đúng biến CSS của Theme.
4. `render_html_to_png`: Rasterize HTML/CSS qua Headless Chrome/Chromium cục bộ (0 dependency Python ngoài stdlib).
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from contracts import WorkspaceLayout
from storage import atomic_write_bytes, read_json_safe

DEFAULT_THEME_ID = "1.default"
VIEWPORT_DIMENSIONS: Dict[str, Tuple[int, int]] = {
    "app": (390, 844),
    "tablet": (820, 1180),
    "pc": (1376, 768),
}

_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_CSS_FENCE_RE = re.compile(r"```css\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_GFONT_LINK_RE = re.compile(r"https://fonts\.googleapis\.com/css2\?[^\"'\s<>]+")
_CSS_VAR_RE = re.compile(r"(--[a-zA-Z0-9_-]+)\s*:\s*([^;}\n]+);")
_HEX_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")

_WEB_FRAMEWORK_DEPS = {
    "react",
    "react-dom",
    "next",
    "vite",
    "vue",
    "nuxt",
    "svelte",
    "@sveltejs/kit",
    "astro",
    "@angular/core",
    "solid-js",
    "tailwindcss",
}


def _safe(val: Any) -> str:
    if val is None:
        return ""
    return html.escape(_XML_CTRL_RE.sub("", str(val)), quote=True)


def _trunc(text: Any, max_chars: int) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(s) <= max_chars:
        return s
    return s[: max(1, max_chars - 1)].rstrip() + "…"


def _themes_root(layout: WorkspaceLayout) -> Path:
    return layout.speedy_dir / "docs" / "themes"


def list_available_themes(layout: WorkspaceLayout) -> List[str]:
    troot = _themes_root(layout)
    if not troot.is_dir():
        return [DEFAULT_THEME_ID]
    found = sorted(
        p.name
        for p in troot.iterdir()
        if p.is_dir() and (p / "1.DESIGN_SYSTEM_AND_TOKENS.md").is_file()
    )
    return found or [DEFAULT_THEME_ID]


def _parse_css_vars_from_block(css_text: str) -> Dict[str, str]:
    return {m.group(1).strip(): m.group(2).strip() for m in _CSS_VAR_RE.finditer(css_text)}


def _extract_theme_css(md_text: str) -> Tuple[str, str, str]:
    """Trích xuất block CSS variables, default_mode ('dark'|'light') và Google Fonts URL từ file theme SSOT."""
    css_blocks = _CSS_FENCE_RE.findall(md_text)
    raw_css = "\n\n".join(b.strip() for b in css_blocks if "--" in b).strip()
    is_dark_first = bool(
        re.search(r"Dark-First|:root,\s*\[data-theme=\"dark\"\]", md_text[:1800], re.IGNORECASE)
    )
    default_mode = "dark" if is_dark_first else "light"
    gfont_m = _GFONT_LINK_RE.search(md_text)
    gfont_url = gfont_m.group(0) if gfont_m else ""
    return raw_css, default_mode, gfont_url


def _pick_token(var_map: Dict[str, str], keys: Tuple[str, ...], fallback: str) -> str:
    for k in keys:
        val = var_map.get(k)
        if val and not val.startswith("var("):
            return val
    return fallback


def resolve_theme_context(
    layout: WorkspaceLayout,
    *,
    explicit_theme: Optional[str] = None,
    spec_text: str = "",
    grounding: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Phân giải Theme theo chuỗi ưu tiên tất định:
    1. explicit_theme (--theme hoặc storyboard['theme'])
    2. ai-workspace/state/setup.json -> selected_theme
    3. Theme ID được đề cập trong spec_text
    4. Mặc định tất định: `1.default`
    """
    available = list_available_themes(layout)
    avail_set = set(available)

    chosen: Optional[str] = None
    source = "default_fallback"

    def _match_theme(candidate: Optional[str]) -> Optional[str]:
        if not candidate:
            return None
        c = str(candidate).strip().rstrip("/")
        if not c or c.lower() in {"custom", "none", "auto"}:
            return None
        if c in avail_set:
            return c
        for name in available:
            if name.lower() == c.lower() or name.split(".", 1)[-1].lower() == c.lower():
                return name
        return None

    chosen = _match_theme(explicit_theme)
    if chosen:
        source = "explicit"

    if not chosen:
        setup_file = layout.state_dir / "setup.json"
        if setup_file.is_file():
            setup_data = read_json_safe(setup_file)
            chosen = _match_theme(setup_data.get("selected_theme"))
            if chosen:
                source = "setup.json"

    if not chosen and spec_text:
        for name in available:
            if re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w.-])", spec_text, re.IGNORECASE):
                chosen = name
                source = "spec_mention"
                break

    if not chosen:
        chosen = DEFAULT_THEME_ID if DEFAULT_THEME_ID in avail_set else available[0]
        source = "default_fallback"

    theme_dir = _themes_root(layout) / chosen
    tokens_md = theme_dir / "1.DESIGN_SYSTEM_AND_TOKENS.md"
    md_text = tokens_md.read_text(encoding="utf-8", errors="replace") if tokens_md.is_file() else ""
    raw_css, default_mode, gfont_url = _extract_theme_css(md_text)

    # Trích xuất các biến màu đại diện từ đoạn đầu tiên của block CSS (mode mặc định)
    first_block = raw_css.split("[data-theme=\"dark\"]")[0] if default_mode == "light" else raw_css.split("[data-theme=\"light\"]")[0]
    var_map = _parse_css_vars_from_block(first_block or raw_css)

    if default_mode == "dark":
        defaults = {
            "color_primary": "#38bdf8",
            "on_primary": "#09090b",
            "bg_canvas": "#0b0f19",
            "bg_surface": "#111827",
            "bg_surface_elevated": "#1e293b",
            "text_main": "#f8fafc",
            "text_body": "#cbd5e1",
            "text_muted": "#94a3b8",
            "border_subtle": "rgba(255, 255, 255, 0.10)",
        }
    else:
        defaults = {
            "color_primary": "#0284c7",
            "on_primary": "#ffffff",
            "bg_canvas": "#f1f5f9",
            "bg_surface": "#ffffff",
            "bg_surface_elevated": "#f8fafc",
            "text_main": "#0f172a",
            "text_body": "#334155",
            "text_muted": "#64748b",
            "border_subtle": "#e2e8f0",
        }

    tokens = {
        "color_primary": _pick_token(var_map, ("--color-primary", "--color-primary-cta", "--tblr-primary"), defaults["color_primary"]),
        "on_primary": _pick_token(var_map, ("--color-on-primary",), defaults["on_primary"]),
        "bg_canvas": _pick_token(var_map, ("--bg-canvas", "--tblr-body-bg"), defaults["bg_canvas"]),
        "bg_surface": _pick_token(var_map, ("--bg-surface", "--glass", "--bg-glass", "--tblr-bg-surface"), defaults["bg_surface"]),
        "bg_surface_elevated": _pick_token(var_map, ("--bg-surface-elevated", "--bg-well"), defaults["bg_surface_elevated"]),
        "text_main": _pick_token(var_map, ("--text-main", "--tblr-body-color"), defaults["text_main"]),
        "text_body": _pick_token(var_map, ("--text-body", "--text-main"), defaults["text_body"]),
        "text_muted": _pick_token(var_map, ("--text-muted", "--tblr-secondary"), defaults["text_muted"]),
        "border_subtle": _pick_token(var_map, ("--border-subtle", "--tblr-border-color"), defaults["border_subtle"]),
        "font_sans": '"Be Vietnam Pro", "Geist", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
        "font_mono": '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace',
    }
    if chosen == "2.editorial":
        tokens["font_display"] = '"Lora", Georgia, serif'
    elif chosen == "10.claude":
        tokens["font_display"] = '"Playfair Display", Georgia, serif'
    elif chosen == "3.midnight":
        tokens["font_sans"] = '"Geist", "Be Vietnam Pro", -apple-system, BlinkMacSystemFont, sans-serif'
        tokens["font_display"] = tokens["font_sans"]
    else:
        tokens["font_display"] = tokens["font_sans"]

    grounding_css = ""
    grounding_hash = "none"
    if isinstance(grounding, dict) and grounding:
        g_tokens = grounding.get("tokens") if isinstance(grounding.get("tokens"), dict) else grounding
        override_lines: List[str] = []
        for k_json, css_var in (
            ("bg_canvas", "--bg-canvas"),
            ("bg_surface", "--bg-surface"),
            ("bg_surface_elevated", "--bg-surface-elevated"),
            ("color_primary", "--color-primary"),
            ("text_main", "--text-main"),
            ("text_muted", "--text-muted"),
            ("border_subtle", "--border-subtle"),
        ):
            v = g_tokens.get(k_json)
            if isinstance(v, str) and v.strip():
                tokens[k_json] = v.strip()
                override_lines.append(f"  {css_var}: {v.strip()};")
        if isinstance(g_tokens.get("font_sans"), str) and g_tokens["font_sans"].strip():
            tokens["font_sans"] = g_tokens["font_sans"].strip()
        if override_lines:
            grounding_css = ":root, [data-theme] {\n" + "\n".join(override_lines) + "\n}"
        grounding_hash = hashlib.sha256(
            json.dumps(grounding, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()[:12]
        source = f"{source}+chrome_grounding"

    # Extract clean hex primary for SVG / badge accent
    hex_m = _HEX_RE.search(tokens["color_primary"])
    accent_hex = hex_m.group(0) if hex_m else defaults["color_primary"]

    theme_hash = hashlib.sha256(
        f"{chosen}|{default_mode}|{raw_css[:2000]}|{grounding_hash}".encode("utf-8")
    ).hexdigest()[:12]

    return {
        "theme_id": chosen,
        "theme_source": source,
        "default_mode": default_mode,
        "raw_css": raw_css,
        "grounding_css": grounding_css,
        "google_fonts_url": gfont_url,
        "tokens": tokens,
        "accent_hex": accent_hex,
        "theme_hash": theme_hash,
        "grounding_hash": grounding_hash,
        "available_themes": available,
    }


def detect_existing_web_app(layout: WorkspaceLayout) -> Dict[str, Any]:
    """Phát hiện xem workspace hiện tại đã có mã nguồn Web/Frontend hay chưa để bật Chrome HITL Grounding."""
    signals: List[str] = []
    root = layout.root

    pkg_path = root / "package.json"
    if pkg_path.is_file():
        pkg = read_json_safe(pkg_path)
        all_deps = set((pkg.get("dependencies") or {}).keys()) | set((pkg.get("devDependencies") or {}).keys())
        matched = sorted(all_deps & _WEB_FRAMEWORK_DEPS)
        if matched:
            signals.append(f"package.json({','.join(matched[:4])})")

    for rel in ("index.html", "public/index.html", "src/App.tsx", "src/App.jsx", "src/App.vue", "app/layout.tsx", "src/app/layout.tsx"):
        if (root / rel).is_file():
            signals.append(rel)

    detected = bool(signals)
    return {
        "existing_web_detected": detected,
        "web_signals": signals[:6],
        "recommended_grounding": "hitl_chrome_grounding" if detected else "greenfield_predictive",
    }


def find_chrome_binary() -> Optional[str]:
    """Tìm đường dẫn Headless Chrome/Chromium cục bộ (nếu có); trả None nếu không có."""
    env_bin = os.environ.get("SPEEDY_CHROME_BIN")
    if env_bin and Path(env_bin).is_file():
        return env_bin

    mac_candidates = (
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    )
    for cand in mac_candidates:
        if Path(cand).is_file():
            return cand

    for cmd in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        found = shutil.which(cmd)
        if found:
            return found
    return None


# ---------------------------------------------------------------------------
# Technical Blueprint Asset Placeholder + Compositional Layout AST -> HTML/CSS
# ---------------------------------------------------------------------------


def _render_asset_slot_html(slot: Dict[str, Any]) -> str:
    """Render khối Technical Blueprint cho vùng ảnh Art / AI chưa sinh (giữ đúng tỷ lệ & thông tin object)."""
    kind = str(slot.get("kind") or slot.get("type") or "AI ASSET").upper()
    label = str(slot.get("label") or slot.get("object") or slot.get("title") or "Vùng hình ảnh / Art chưa xác định")
    aspect = str(slot.get("aspect_ratio") or slot.get("ratio") or "16:9")
    size_txt = str(slot.get("size") or "")
    height_px = int(slot.get("height") or 0)

    ratio_css = ""
    if ":" in aspect:
        parts = aspect.split(":", 1)
        if parts[0].strip().isdigit() and parts[1].strip().isdigit():
            ratio_css = f"aspect-ratio:{parts[0].strip()} / {parts[1].strip()};"
    if height_px > 0:
        style_attr = f"height:{max(72, min(420, height_px))}px;"
    elif ratio_css:
        style_attr = f"{ratio_css} min-height:110px; max-height:280px;"
    else:
        style_attr = "min-height:140px;"

    meta_parts = [p for p in (aspect, size_txt, "Chưa sinh asset") if p]
    meta_str = " · ".join(meta_parts)
    return (
        f'<div class="asset-blueprint" style="{style_attr}">'
        f'<span class="bp-mark tl">+</span><span class="bp-mark tr">+</span>'
        f'<span class="bp-mark bl">+</span><span class="bp-mark br">+</span>'
        f'<span class="bp-badge">{_safe(_trunc(kind, 18))}</span>'
        f'<div class="bp-label">{_safe(_trunc(label, 68))}</div>'
        f'<div class="bp-meta mono">{_safe(_trunc(meta_str, 48))}</div>'
        f"</div>"
    )


def _render_ast_node_html(node: Dict[str, Any], viewport: str) -> str:
    """Biên dịch đệ quy một node trong Compositional Layout AST v2 sang HTML an toàn (100% escaped)."""
    if not isinstance(node, dict):
        return ""
    ntype = str(node.get("type") or "card").lower()
    children = node.get("children") if isinstance(node.get("children"), list) else []
    children_html = "".join(_render_ast_node_html(c, viewport) for c in children if isinstance(c, dict))

    if ntype == "asset_slot":
        return _render_asset_slot_html(node)

    if ntype in {"row", "grid"}:
        cols = int(node.get("cols") or (len(children) if children else 2))
        if viewport == "app":
            cols = min(cols, 2 if all(c.get("type") == "kpi" for c in children if isinstance(c, dict)) else 1)
        elif viewport == "tablet":
            cols = min(cols, 2)
        ratio = str(node.get("ratio") or "").strip()
        if ratio and viewport == "pc" and re.match(r"^[\d.fr\s%px]+$", ratio):
            grid_css = f"grid-template-columns:{ratio};"
        else:
            grid_css = f"grid-template-columns:repeat({max(1, min(6, cols))}, minmax(0, 1fr));"
        return f'<div class="ast-grid" style="{grid_css}">{children_html}</div>'

    if ntype == "col":
        return f'<div class="ast-col">{children_html}</div>'

    if ntype == "kpi":
        lbl = _safe(_trunc(node.get("label") or "", 28))
        val = _safe(_trunc(node.get("value") or "—", 20))
        delta = str(node.get("delta") or "")
        delta_html = f'<span class="kpi-delta mono">{_safe(_trunc(delta, 16))}</span>' if delta else ""
        return (
            f'<div class="ui-card kpi-card">'
            f'<div class="kpi-top"><span class="muted">{lbl}</span>{delta_html}</div>'
            f'<div class="kpi-val mono">{val}</div>'
            f"</div>"
        )

    if ntype == "table":
        title = str(node.get("title") or "")
        headers = node.get("headers") if isinstance(node.get("headers"), list) else []
        rows = node.get("rows") if isinstance(node.get("rows"), list) else []
        th_html = "".join(f"<th>{_safe(_trunc(h, 24))}</th>" for h in headers[:6])
        tr_html = "".join(
            "<tr>" + "".join(f"<td>{_safe(_trunc(cell, 34))}</td>" for cell in (r[:6] if isinstance(r, list) else [r])) + "</tr>"
            for r in rows[:6]
        )
        head_bar = f'<div class="card-title">{_safe(_trunc(title, 44))}</div>' if title else ""
        return (
            f'<div class="ui-card">{head_bar}'
            f'<div class="tbl-wrap"><table><thead><tr>{th_html}</tr></thead><tbody>{tr_html}</tbody></table></div>'
            f"</div>"
        )

    if ntype == "chart":
        title = _safe(_trunc(node.get("title") or "Biểu đồ", 44))
        sub = _safe(_trunc(node.get("subtitle") or "", 48))
        return (
            f'<div class="ui-card">'
            f'<div class="card-head"><span class="card-title">{title}</span><span class="muted">{sub}</span></div>'
            f'<svg class="mini-chart" viewBox="0 0 420 92" fill="none">'
            f'<path d="M0 78 C60 72, 100 46, 160 52 C220 58, 270 26, 330 30 C370 32, 395 16, 420 12" stroke="var(--color-primary)" stroke-width="2.6" stroke-linecap="round"/>'
            f'<circle cx="330" cy="30" r="4.5" fill="var(--color-primary)"/>'
            f"</svg>{children_html}</div>"
        )

    if ntype == "code":
        title = _safe(_trunc(node.get("title") or "Code", 36))
        snippet = _safe(str(node.get("content") or node.get("code") or "// code snippet"))
        return f'<div class="code-box"><div class="code-head">{title}</div><pre class="mono">{snippet}</pre></div>'

    if ntype == "card":
        title = str(node.get("title") or "")
        sub = str(node.get("subtitle") or node.get("body") or "")
        head = f'<div class="card-title">{_safe(_trunc(title, 52))}</div>' if title else ""
        body = f'<p class="card-sub">{_safe(_trunc(sub, 140))}</p>' if sub else ""
        return f'<div class="ui-card">{head}{body}{children_html}</div>'

    if ntype == "shell":
        shell_kind = str(node.get("variant") or "sidebar").lower()
        nav_items = node.get("nav_items") if isinstance(node.get("nav_items"), list) else []
        if viewport == "pc" and shell_kind in {"sidebar", "rail", "docs"} and nav_items:
            nav_html = "".join(
                f'<div class="side-item{" active" if i == 0 else ""}">{_safe(_trunc(it, 24))}</div>'
                for i, it in enumerate(nav_items[:7])
            )
            return f'<div class="shell-split"><aside class="side-nav">{nav_html}</aside><div class="shell-main">{children_html}</div></div>'
        return f'<div class="ast-col">{children_html}</div>'

    return f'<div class="ui-card">{children_html}</div>'


def _render_v1_blocks_html(screen: Dict[str, Any], viewport: str) -> str:
    """Biên dịch các declarative blocks chuẩn v1 sang HTML/CSS chuẩn Theme hiện hành."""
    parts: List[str] = []

    if screen.get("search"):
        parts.append(f'<div class="ui-search">🔍 <span>{_safe(_trunc(screen["search"], 56))}</span></div>')

    banner = screen.get("banner")
    if isinstance(banner, dict):
        b_badge = f'<span class="banner-badge">{_safe(_trunc(banner["badge"], 24))}</span>' if banner.get("badge") else ""
        b_title = f'<div class="banner-title">{_safe(_trunc(banner.get("title") or "", 64))}</div>'
        b_sub = f'<div class="banner-sub">{_safe(_trunc(banner["subtitle"], 96))}</div>' if banner.get("subtitle") else ""
        parts.append(f'<div class="ui-banner">{b_badge}{b_title}{b_sub}</div>')

    asset_slots = screen.get("asset_slots")
    if isinstance(asset_slots, list) and asset_slots:
        cols = 1 if (viewport == "app" or len(asset_slots) == 1) else min(2, len(asset_slots))
        slots_html = "".join(_render_asset_slot_html(s) for s in asset_slots[:4] if isinstance(s, dict))
        parts.append(f'<div class="ast-grid" style="grid-template-columns:repeat({cols}, minmax(0, 1fr));">{slots_html}</div>')

    chips = screen.get("chips")
    if isinstance(chips, list) and chips:
        chips_html = "".join(
            f'<span class="ui-chip{" active" if i == 0 else ""}">{_safe(_trunc(c, 22))}</span>'
            for i, c in enumerate(chips[:8])
        )
        parts.append(f'<div class="chip-row">{chips_html}</div>')

    kpis = screen.get("kpis")
    if isinstance(kpis, list) and kpis:
        cols = 2 if viewport == "app" else min(4, len(kpis))
        k_html = "".join(
            _render_ast_node_html({"type": "kpi", **(k if isinstance(k, dict) else {"label": str(k), "value": ""})}, viewport)
            for k in kpis[:4]
        )
        parts.append(f'<div class="ast-grid" style="grid-template-columns:repeat({cols}, minmax(0, 1fr));">{k_html}</div>')

    shero = screen.get("status_hero")
    if isinstance(shero, dict):
        icon = _safe(shero.get("icon") or "✓")
        stitle = _safe(_trunc(shero.get("title") or "", 56))
        ssub = _safe(_trunc(shero.get("subtitle") or "", 110))
        code = f'<div class="hero-code mono">{_safe(_trunc(shero["code"], 24))}</div>' if shero.get("code") else ""
        parts.append(
            f'<div class="ui-card status-hero">'
            f'<div class="hero-circle">{icon}</div>'
            f'<div class="card-title" style="font-size:18px">{stitle}</div>'
            f'<p class="card-sub">{ssub}</p>{code}</div>'
        )

    qr = screen.get("qr_box")
    if isinstance(qr, dict):
        amt = _safe(_trunc(qr.get("amount") or "", 28))
        acc = _safe(_trunc(qr.get("account") or qr.get("code_label") or "", 44))
        parts.append(
            f'<div class="ui-card status-hero">'
            f'<div class="qr-placeholder mono">QR · {amt or "PAY"}</div>'
            f'<div class="card-title">{amt}</div>'
            f'<p class="card-sub">{acc}</p></div>'
        )

    fields = screen.get("fields")
    if isinstance(fields, list) and fields:
        f_html = []
        for fld in fields[:5]:
            if not isinstance(fld, dict):
                continue
            flbl = _safe(_trunc(fld.get("label") or "", 32))
            fval = _safe(_trunc(fld.get("value") or fld.get("placeholder") or "", 48))
            is_ph = not fld.get("value")
            f_html.append(f'<div class="ui-field"><label>{flbl}</label><div class="ui-input{" ph" if is_ph else ""}">{fval}</div></div>')
        parts.append(f'<div class="ui-card ast-col">{"".join(f_html)}</div>')

    items = screen.get("items")
    if isinstance(items, list) and items:
        cols = 1 if viewport == "app" else min(2, len(items))
        it_html = []
        for it in items[:6]:
            if not isinstance(it, dict):
                continue
            ico = _safe(str(it.get("icon") or "•")[:3])
            ititle = _safe(_trunc(it.get("title") or "", 40))
            isub = _safe(_trunc(it.get("subtitle") or "", 64))
            imeta = _safe(_trunc(it.get("meta") or "", 20))
            ibadge = f'<span class="ui-badge">{_safe(_trunc(it["badge"], 14))}</span>' if it.get("badge") else ""
            act = " active" if it.get("active") else ""
            it_html.append(
                f'<div class="ui-card item-card{act}">'
                f'<div class="item-ico">{ico}</div>'
                f'<div class="item-body"><div class="item-title">{ititle} {ibadge}</div>'
                f'<div class="item-sub">{isub}</div></div>'
                f'<div class="item-meta mono">{imeta}</div></div>'
            )
        parts.append(f'<div class="ast-grid" style="grid-template-columns:repeat({cols}, minmax(0, 1fr));">{"".join(it_html)}</div>')

    cta = screen.get("cta")
    if isinstance(cta, dict) and cta.get("label"):
        clbl = _safe(_trunc(cta["label"], 36))
        cprice = f'<span class="mono">{_safe(_trunc(cta["price"], 18))}</span>' if cta.get("price") else ""
        parts.append(f'<div class="ui-cta"><span>{clbl}</span>{cprice}</div>')

    return "".join(parts)


def _render_overlay_html(screen: Dict[str, Any]) -> str:
    stype = str(screen.get("screen_type") or "page").lower()
    if stype not in {"sheet", "modal"}:
        return ""
    ov = screen.get("sheet") if isinstance(screen.get("sheet"), dict) else (screen.get("modal") if isinstance(screen.get("modal"), dict) else {})
    otitle = _safe(_trunc(ov.get("title") or screen.get("title") or "Tùy chọn", 42))
    osub = _safe(_trunc(ov.get("subtitle") or screen.get("caption") or "", 84))
    opts = ov.get("options") if isinstance(ov.get("options"), list) else []
    opts_html = "".join(
        f'<div class="ov-opt{" sel" if o.get("selected") else ""}"><span>{_safe(_trunc(o.get("label") or "", 32))}</span>'
        f'<span class="muted mono">{_safe(_trunc(o.get("hint") or "", 18))}</span></div>'
        for o in opts[:4]
        if isinstance(o, dict)
    )
    octa = ov.get("cta")
    cta_lbl = octa.get("label") if isinstance(octa, dict) else (str(octa) if octa else "Xác nhận")
    cls = "ov-sheet" if stype == "sheet" else "ov-modal"
    return (
        f'<div class="ov-scrim"><div class="{cls}">'
        f'<div class="ov-handle"></div>'
        f'<div class="card-title">{otitle}</div>'
        f'<p class="card-sub">{osub}</p>'
        f'<div class="ast-col" style="gap:8px;margin-top:8px">{opts_html}</div>'
        f'<div class="ui-cta" style="margin-top:12px">{_safe(_trunc(cta_lbl, 32))}</div>'
        f"</div></div>"
    )


def compile_screen_html(screen: Dict[str, Any], viewport: str, theme_ctx: Dict[str, Any]) -> str:
    """Biên dịch 1 màn hình (AST v2 hoặc v1 blocks) thành HTML5/CSS3 hoàn chỉnh mang đúng Theme CSS Tokens."""
    w, h = VIEWPORT_DIMENSIONS.get(viewport, (1376, 768))
    mode = str(screen.get("theme_mode") or theme_ctx.get("default_mode") or "light").lower()
    if mode not in {"light", "dark"}:
        mode = theme_ctx.get("default_mode", "light")

    tokens = theme_ctx["tokens"]
    raw_css = theme_ctx.get("raw_css") or ""
    grounding_css = theme_ctx.get("grounding_css") or ""

    nav = screen.get("nav") if isinstance(screen.get("nav"), dict) else {}
    nav_title = _safe(_trunc(nav.get("title") or screen.get("title") or "Trang chính", 36))
    nav_sub = _safe(_trunc(nav.get("subtitle") or "", 44))
    back_btn = '<span class="nav-pill">‹ Quay lại</span>' if nav.get("back") else ""
    right_act = f'<span class="nav-pill primary">{_safe(_trunc(nav["right_action"], 18))}</span>' if nav.get("right_action") else ""

    tabs = screen.get("tabs") if isinstance(screen.get("tabs"), list) else []
    active_tab = int(screen.get("active_tab") or 0)
    tabs_html = ""
    if tabs:
        tabs_html = '<nav class="bottom-tabs">' + "".join(
            f'<span class="tab-item{" active" if i == active_tab else ""}">{_safe(_trunc(t, 14))}</span>'
            for i, t in enumerate(tabs[:5])
        ) + "</nav>"

    layout_ast = screen.get("layout")
    if isinstance(layout_ast, dict):
        body_html = _render_ast_node_html(layout_ast, viewport)
    elif isinstance(layout_ast, list):
        body_html = "".join(_render_ast_node_html(n, viewport) for n in layout_ast if isinstance(n, dict))
    else:
        body_html = _render_v1_blocks_html(screen, viewport)

    overlay_html = _render_overlay_html(screen)
    pad = "16px" if viewport == "app" else ("24px" if viewport == "tablet" else "28px 36px")

    return f"""<!doctype html>
<html lang="vi" data-theme="{_safe(mode)}">
<head>
<meta charset="utf-8">
<style>
{raw_css}
{grounding_css}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  width: {w}px; height: {h}px; overflow: hidden;
  background: var(--bg-canvas, {tokens['bg_canvas']});
  color: var(--text-body, {tokens['text_body']});
  font-family: {tokens['font_sans']};
  font-size: 14px; line-height: 1.55;
  -webkit-font-smoothing: antialiased;
}}
.mono {{ font-family: {tokens['font_mono']}; font-variant-numeric: tabular-nums; }}
.muted {{ color: var(--text-muted, {tokens['text_muted']}); font-size: 12.5px; }}
.frame {{ display: flex; flex-direction: column; width: 100%; height: 100%; position: relative; }}
.topbar {{
  min-height: 54px; padding: 10px 20px;
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  background: var(--bg-surface, {tokens['bg_surface']});
  border-bottom: 1px solid var(--border-subtle, {tokens['border_subtle']});
}}
.top-left {{ display: flex; align-items: center; gap: 10px; }}
.nav-title {{ font-family: {tokens['font_display']}; font-size: 16px; font-weight: 700; color: var(--text-main, {tokens['text_main']}); }}
.nav-sub {{ font-size: 12px; color: var(--text-muted, {tokens['text_muted']}); }}
.nav-pill {{
  font-size: 12px; font-weight: 600; padding: 5px 12px; border-radius: 999px;
  background: var(--bg-surface-elevated, {tokens['bg_surface_elevated']});
  border: 1px solid var(--border-subtle, {tokens['border_subtle']});
  color: var(--text-main, {tokens['text_main']});
}}
.nav-pill.primary {{ background: var(--color-primary, {tokens['color_primary']}); color: var(--color-on-primary, {tokens['on_primary']}); border-color: transparent; }}
.stage {{ flex: 1; padding: {pad}; display: flex; flex-direction: column; gap: 14px; overflow: hidden; }}
.ast-grid {{ display: grid; gap: 14px; }}
.ast-col {{ display: flex; flex-direction: column; gap: 12px; }}
.shell-split {{ display: grid; grid-template-columns: 230px 1fr; gap: 18px; flex: 1; }}
.side-nav {{
  background: var(--bg-surface, {tokens['bg_surface']});
  border: 1px solid var(--border-subtle, {tokens['border_subtle']});
  border-radius: 14px; padding: 14px; display: flex; flex-direction: column; gap: 6px;
}}
.side-item {{ padding: 9px 12px; border-radius: 8px; font-size: 13.5px; color: var(--text-body, {tokens['text_body']}); }}
.side-item.active {{ background: var(--color-primary-soft, rgba(56,189,248,0.14)); color: var(--color-primary, {tokens['color_primary']}); font-weight: 600; }}
.shell-main {{ display: flex; flex-direction: column; gap: 14px; }}
.ui-card {{
  background: var(--bg-surface, {tokens['bg_surface']});
  border: 1px solid var(--border-subtle, {tokens['border_subtle']});
  border-radius: 14px; padding: 16px 18px;
  box-shadow: var(--shadow-card, 0 2px 10px rgba(0,0,0,0.06));
}}
.card-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }}
.card-title {{ font-family: {tokens['font_display']}; font-size: 15.5px; font-weight: 600; color: var(--text-main, {tokens['text_main']}); }}
.card-sub {{ font-size: 13px; color: var(--text-muted, {tokens['text_muted']}); margin-top: 4px; }}
.ui-search {{
  height: 40px; padding: 0 14px; border-radius: 10px; display: flex; align-items: center; gap: 8px;
  background: var(--bg-surface-elevated, {tokens['bg_surface_elevated']});
  border: 1px solid var(--border-subtle, {tokens['border_subtle']});
  color: var(--text-muted, {tokens['text_muted']}); font-size: 13.5px;
}}
.ui-banner {{
  border-radius: 16px; padding: 18px 20px;
  background: var(--color-primary, {tokens['color_primary']});
  color: var(--color-on-primary, {tokens['on_primary']});
}}
.banner-badge {{ display: inline-block; font-size: 11px; font-weight: 700; padding: 2px 9px; border-radius: 999px; background: rgba(255,255,255,0.20); margin-bottom: 6px; }}
.banner-title {{ font-family: {tokens['font_display']}; font-size: 18px; font-weight: 700; }}
.banner-sub {{ font-size: 13px; opacity: 0.88; margin-top: 4px; }}
.chip-row {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.ui-chip {{
  padding: 6px 13px; border-radius: 999px; font-size: 12.5px; font-weight: 500;
  background: var(--bg-surface, {tokens['bg_surface']});
  border: 1px solid var(--border-subtle, {tokens['border_subtle']});
  color: var(--text-body, {tokens['text_body']});
}}
.ui-chip.active {{ background: var(--color-primary, {tokens['color_primary']}); color: var(--color-on-primary, {tokens['on_primary']}); border-color: transparent; font-weight: 600; }}
.kpi-card {{ display: flex; flex-direction: column; gap: 8px; }}
.kpi-top {{ display: flex; justify-content: space-between; align-items: center; }}
.kpi-val {{ font-size: 26px; font-weight: 700; color: var(--text-main, {tokens['text_main']}); letter-spacing: -0.02em; }}
.kpi-delta {{ font-size: 12px; font-weight: 600; color: var(--color-success, #10b981); }}
.item-card {{ display: flex; align-items: center; gap: 12px; padding: 12px 14px; }}
.item-card.active {{ border-color: var(--color-primary, {tokens['color_primary']}); }}
.item-ico {{
  width: 38px; height: 38px; border-radius: 10px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center; font-size: 16px;
  background: var(--bg-surface-elevated, {tokens['bg_surface_elevated']});
}}
.item-body {{ flex: 1; min-width: 0; }}
.item-title {{ font-size: 14px; font-weight: 600; color: var(--text-main, {tokens['text_main']}); }}
.item-sub {{ font-size: 12.5px; color: var(--text-muted, {tokens['text_muted']}); }}
.item-meta {{ font-size: 13px; font-weight: 600; color: var(--color-primary, {tokens['color_primary']}); }}
.ui-badge {{ font-size: 10.5px; font-weight: 700; padding: 2px 7px; border-radius: 999px; background: var(--color-primary-soft, rgba(56,189,248,0.16)); color: var(--color-primary, {tokens['color_primary']}); margin-left: 6px; }}
.ui-field label {{ display: block; font-size: 12px; font-weight: 600; color: var(--text-muted, {tokens['text_muted']}); margin-bottom: 5px; }}
.ui-input {{
  min-height: 40px; padding: 9px 12px; border-radius: 8px;
  background: var(--bg-surface-elevated, {tokens['bg_surface_elevated']});
  border: 1px solid var(--border-subtle, {tokens['border_subtle']});
  color: var(--text-main, {tokens['text_main']}); font-size: 13.5px;
}}
.ui-input.ph {{ color: var(--text-muted, {tokens['text_muted']}); }}
.ui-cta {{
  min-height: 42px; padding: 0 18px; border-radius: 10px; font-size: 14px; font-weight: 600;
  background: var(--color-primary, {tokens['color_primary']});
  color: var(--color-on-primary, {tokens['on_primary']});
  display: flex; align-items: center; justify-content: space-between;
}}
.status-hero {{ text-align: center; display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 24px 20px; }}
.hero-circle {{ width: 52px; height: 52px; border-radius: 50%; background: var(--color-primary-soft, rgba(56,189,248,0.16)); color: var(--color-primary, {tokens['color_primary']}); display: flex; align-items: center; justify-content: center; font-size: 24px; font-weight: 700; }}
.hero-code {{ padding: 4px 12px; border-radius: 999px; background: var(--bg-surface-elevated, {tokens['bg_surface_elevated']}); font-size: 13px; font-weight: 600; }}
.qr-placeholder {{ width: 120px; height: 120px; border-radius: 12px; border: 2px dashed var(--border-subtle, {tokens['border_subtle']}); display: flex; align-items: center; justify-content: center; font-weight: 700; color: var(--text-main, {tokens['text_main']}); }}
.tbl-wrap {{ overflow: hidden; border-radius: 8px; border: 1px solid var(--border-subtle, {tokens['border_subtle']}); margin-top: 8px; }}
table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
th, td {{ padding: 9px 12px; text-align: left; border-bottom: 1px solid var(--border-subtle, {tokens['border_subtle']}); }}
th {{ font-size: 11.5px; text-transform: uppercase; color: var(--text-muted, {tokens['text_muted']}); background: var(--bg-surface-elevated, {tokens['bg_surface_elevated']}); }}
.mini-chart {{ width: 100%; height: 92px; }}
.code-box {{ border-radius: 10px; overflow: hidden; border: 1px solid var(--border-subtle, {tokens['border_subtle']}); background: var(--bg-code, #111318); }}
.code-head {{ padding: 7px 12px; font-size: 12px; font-weight: 600; color: var(--text-muted, #94a3b8); border-bottom: 1px solid var(--border-subtle, rgba(255,255,255,0.08)); }}
.code-box pre {{ padding: 12px; font-size: 12.5px; color: #e2e8f0; white-space: pre-wrap; }}

/* Technical Blueprint Placeholder for Unspecified AI / Art Assets */
.asset-blueprint {{
  position: relative; border-radius: 14px; padding: 18px;
  display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; gap: 6px;
  background-color: #16181f;
  background-image: repeating-linear-gradient(-45deg, rgba(255,255,255,0.03) 0, rgba(255,255,255,0.03) 6px, transparent 6px, transparent 14px);
  border: 1.5px dashed rgba(148, 163, 184, 0.45);
  color: #e2e8f0;
}}
.bp-mark {{ position: absolute; font-family: monospace; font-size: 12px; color: rgba(148, 163, 184, 0.65); line-height: 1; }}
.bp-mark.tl {{ top: 8px; left: 10px; }} .bp-mark.tr {{ top: 8px; right: 10px; }}
.bp-mark.bl {{ bottom: 8px; left: 10px; }} .bp-mark.br {{ bottom: 8px; right: 10px; }}
.bp-badge {{ font-size: 11px; font-weight: 700; letter-spacing: 0.06em; padding: 3px 10px; border-radius: 999px; background: rgba(56, 189, 248, 0.16); color: #7dd3fc; border: 1px solid rgba(56, 189, 248, 0.35); }}
.bp-label {{ font-size: 13.5px; font-weight: 600; color: #f8fafc; max-width: 90%; }}
.bp-meta {{ font-size: 11.5px; color: #94a3b8; }}

.bottom-tabs {{
  height: 52px; padding: 0 12px; display: flex; align-items: center; justify-content: space-around;
  background: var(--bg-surface, {tokens['bg_surface']});
  border-top: 1px solid var(--border-subtle, {tokens['border_subtle']});
}}
.tab-item {{ font-size: 12px; font-weight: 500; color: var(--text-muted, {tokens['text_muted']}); }}
.tab-item.active {{ color: var(--color-primary, {tokens['color_primary']}); font-weight: 700; }}

.ov-scrim {{
  position: absolute; inset: 0; background: rgba(0, 0, 0, 0.48); backdrop-filter: blur(4px);
  display: flex; align-items: flex-end; justify-content: center; padding: 16px;
}}
.ov-sheet {{
  width: 100%; max-width: 520px; border-radius: 20px; padding: 18px 20px;
  background: var(--bg-surface, {tokens['bg_surface']}); border: 1px solid var(--border-subtle, {tokens['border_subtle']});
}}
.ov-modal {{
  width: 100%; max-width: 440px; margin: auto; border-radius: 18px; padding: 20px 22px;
  background: var(--bg-surface, {tokens['bg_surface']}); border: 1px solid var(--border-subtle, {tokens['border_subtle']});
}}
.ov-handle {{ width: 40px; height: 4px; border-radius: 999px; background: var(--border-subtle, {tokens['border_subtle']}); margin: 0 auto 12px; }}
.ov-opt {{
  display: flex; justify-content: space-between; align-items: center; padding: 10px 12px; border-radius: 10px;
  background: var(--bg-surface-elevated, {tokens['bg_surface_elevated']}); border: 1px solid var(--border-subtle, {tokens['border_subtle']});
  font-size: 13.5px; color: var(--text-main, {tokens['text_main']});
}}
.ov-opt.sel {{ border-color: var(--color-primary, {tokens['color_primary']}); font-weight: 600; }}
</style>
</head>
<body>
<div class="frame">
  <header class="topbar">
    <div class="top-left">
      {back_btn}
      <div>
        <div class="nav-title">{nav_title}</div>
        {f'<div class="nav-sub">{nav_sub}</div>' if nav_sub else ''}
      </div>
    </div>
    <div>{right_act}</div>
  </header>
  <main class="stage">{body_html}</main>
  {tabs_html}
  {overlay_html}
</div>
</body>
</html>"""


def render_html_to_png(
    chrome_bin: str,
    html_text: str,
    out_png: Path,
    viewport: str,
) -> bool:
    """Rasterize tài liệu HTML/CSS bằng Headless Chrome thành PNG sắc nét tại `out_png`."""
    w, h = VIEWPORT_DIMENSIONS.get(viewport, (1376, 768))
    try:
        with tempfile.TemporaryDirectory(prefix="speedy-sv-") as tmpdir:
            tmp_html = Path(tmpdir) / "screen.html"
            tmp_png = Path(tmpdir) / "screen.png"
            tmp_html.write_text(html_text, encoding="utf-8")
            cmd = [
                chrome_bin,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--no-first-run",
                "--disable-background-networking",
                f"--window-size={w},{h}",
                "--virtual-time-budget=1200",
                f"--screenshot={tmp_png}",
                tmp_html.as_uri(),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            if proc.returncode == 0 and tmp_png.is_file() and tmp_png.stat().st_size > 200:
                atomic_write_bytes(out_png, tmp_png.read_bytes())
                return True
    except (OSError, subprocess.SubprocessError):
        return False
    return False
