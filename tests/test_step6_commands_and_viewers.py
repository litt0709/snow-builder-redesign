"""Kiểm thử nghiệm thu Bước 6: Toàn bộ User Commands, Liên kết Skills -> Commands, Viewers & Cleanup."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = WORKSPACE_ROOT / "src"
CLI_PATH = SRC_ROOT / ".speedy" / "scripts" / "speedy_cli.py"


def _cli(ws: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI_PATH), "--workspace", str(ws), *args],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        timeout=45,
    )


class TestStep6UserCommandsAndViewers(unittest.TestCase):
    def test_all_command_specs_exist_and_zero_broken_links_from_skills(self) -> None:
        expected_commands = {
            "flow.md",
            "specs.md",
            "specs-view.md",
            "analyst.md",
            "docs.md",
            "refresh-rule.md",
            "refresh-style.md",
            "docs-view.md",
            "audit.md",
            "audit-view.md",
            "cleanup.md",
            "update-speedy.md",
            "repomap.md",
            "hitl-template.md",
            "audit-lifecycle.md",
        }
        cmd_dir = SRC_ROOT / ".speedy" / "commands"
        actual = {p.name for p in cmd_dir.glob("*.md")}
        self.assertEqual(actual, expected_commands)

        banned = re.compile(r"copilot|vscode_askQuestions|\.vscode\b|\.github\b|commit-push|create-pr|linecorp\.com", re.IGNORECASE)
        for cname in expected_commands:
            content = (cmd_dir / cname).read_text(encoding="utf-8")
            self.assertIsNone(banned.search(content), f"Command spec {cname} còn sót từ khóa cấm")

        # Kiểm tra mọi Markdown link trong src/AGENTS.md và src/.agents/skills/*/SKILL.md đều trỏ tới file có thật!
        link_re = re.compile(r"\]\(([^)#\s]+)\)")
        check_sources = [
            SRC_ROOT / "AGENTS.md",
            *list((SRC_ROOT / ".agents" / "skills").glob("*/SKILL.md")),
        ]
        for md_file in check_sources:
            raw = md_file.read_text(encoding="utf-8")
            for m in link_re.finditer(raw):
                href = m.group(1)
                if href.startswith(("http://", "https://")):
                    continue
                resolved = (md_file.parent / href).resolve()
                self.assertTrue(
                    resolved.is_file(),
                    f"Broken link '{href}' trong {md_file.relative_to(SRC_ROOT)} -> không tìm thấy {resolved}",
                )

    def test_docs_view_audit_view_states_and_cleanup_completed_vs_active(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "app"
            shutil.copytree(SRC_ROOT, ws)

            # 1. Audit-view khi chưa có dữ liệu -> status_reason = no_audit_data
            av_empty = json.loads(_cli(ws, "audit-view", "--month", "2026-11", "--no-open").stdout)
            self.assertEqual(av_empty["status_reason"], "no_audit_data")
            self.assertEqual(av_empty["status"], "created")

            # Audit-view khi IS_AUDIT=0 -> status_reason = audit_disabled
            (ws / "ai-workspace" / ".env").write_text("IS_AUDIT=0\n", encoding="utf-8")
            av_off = json.loads(_cli(ws, "audit-view", "--month", "2026-11", "--no-open").stdout)
            self.assertEqual(av_off["status_reason"], "audit_disabled")
            self.assertEqual(av_off["status"], "updated")
            (ws / "ai-workspace" / ".env").write_text("IS_AUDIT=1\n", encoding="utf-8")

            # 2. Docs-view: created -> unchanged -> updated khi sửa tài liệu
            d1 = json.loads(_cli(ws, "docs-view", "--no-open").stdout)
            d2 = json.loads(_cli(ws, "docs-view", "--no-open").stdout)
            self.assertEqual(d1["status"], "created")
            self.assertEqual(d2["status"], "unchanged")

            (ws / "ai-workspace" / "docs" / "guides" / "quickstart.md").write_text("# Quickstart\nBắt đầu nhanh.\n", encoding="utf-8")
            d3 = json.loads(_cli(ws, "docs-view", "--no-open").stdout)
            self.assertEqual(d3["status"], "updated")

            # 3. Cleanup: xóa session cũ đã aborted/completed nhưng giữ nguyên session đang in_progress
            old_aborted = ws / "ai-workspace" / "sessions" / "2025-01-10-old-task-aa11bb"
            old_aborted.mkdir(parents=True, exist_ok=True)
            (old_aborted / "state.json").write_text(
                json.dumps({"sid": "2025-01-10-old-task-aa11bb", "status": "aborted"}), encoding="utf-8"
            )

            active_sess = json.loads(_cli(ws, "session", "new", "--slug", "live-work", "--goal", "Đang chạy").stdout)
            live_sid = active_sess["sid"]

            dry = json.loads(_cli(ws, "cleanup", "--older-than", "30").stdout)
            self.assertTrue(dry["dry_run"])
            self.assertIn("ai-workspace/sessions/2025-01-10-old-task-aa11bb", dry["candidates"]["sessions"])
            self.assertIn(f"ai-workspace/sessions/{live_sid}", dry["protected_active_sessions"])

            applied = json.loads(_cli(ws, "cleanup", "--older-than", "30", "--apply").stdout)
            self.assertFalse(applied["dry_run"])
            self.assertFalse(old_aborted.exists())
            self.assertTrue((ws / "ai-workspace" / "sessions" / live_sid / "state.json").exists())

    def test_specs_view_no_ui_multi_viewport_and_incremental_hash_patch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "app"
            shutil.copytree(SRC_ROOT, ws)
            specs_dir = ws / "ai-workspace" / "specs"
            specs_dir.mkdir(parents=True, exist_ok=True)
            (specs_dir / "01-v1-lung-coffee.md").write_text(
                "# Ứng Dụng Đặt Cà Phê Lửng\n- **Version**: `v1.0`\n\n## 1. Tổng quan\nMàn hình đặt món, bottom sheet chọn cách nhận và thanh toán QR.\n",
                encoding="utf-8",
            )
            (specs_dir / "INDEX.md").write_text(
                "# Specs Index\n- **Active Spec**: `01-v1-lung-coffee.md`\n",
                encoding="utf-8",
            )

            # 1. AC-001: Khi spec chỉ đổi hiệu năng/logic -> trả đúng câu "Không có cập nhật giao diện specs lần này"
            noui = json.loads(_cli(ws, "specs-view", "no-ui", "--reason", "Chỉ tối ưu chỉ mục Firestore").stdout)
            self.assertEqual(noui["status"], "no_ui_changes")
            self.assertEqual(noui["message"], "Không có cập nhật giao diện specs lần này")

            # 2. AC-002 & AC-003: Render lần đầu cho 3 giao diện (app, tablet, pc) + sheet transition + QR + chống XSS
            sb_init = {
                "slug": "01-v1-lung-coffee",
                "title": "Lửng <script>alert(1)</script>",
                "subtitle": "Bản mẫu app đặt món",
                "accent_color": "#c2410c",
                "flows": [
                    {
                        "id": "dat-mon",
                        "title": "Đặt món & Thanh toán",
                        "subtitle": "Chọn món, mở sheet tùy chọn và quét QR",
                        "screens": [
                            {
                                "id": "menu-home",
                                "order": 1,
                                "title": "Thực đơn chính",
                                "screen_type": "page",
                                "nav": {"title": "Lửng Võ Văn Tần", "subtitle": "Giao trong 15 phút"},
                                "search": "Tìm cà phê, bánh...",
                                "banner": {"badge": "ƯU ĐÃI", "title": "Ly thứ hai giảm 50%", "tone": "dark"},
                                "chips": ["Cà phê", "Trà sữa", "Bánh"],
                                "items": [
                                    {"icon": "☕", "title": "Cà phê sữa đá", "subtitle": "Đậm vị truyền thống", "meta": "35.000đ", "active": True},
                                    {"icon": "🥛", "title": "Bạc xỉu", "subtitle": "Béo thơm", "meta": "39.000đ"},
                                ],
                                "cta": {"label": "Xem giỏ hàng", "price": "74.000đ"},
                                "tabs": ["Đặt món", "Ưu đãi", "Đơn hàng", "Tài khoản"],
                            },
                            {
                                "id": "chon-cach-nhan",
                                "order": 2,
                                "title": "Cách nhận (sheet)",
                                "screen_type": "sheet",
                                "caption": "Bấm địa chỉ -> trượt Bottom Sheet",
                                "nav": {"title": "Lửng Võ Văn Tần"},
                                "items": [{"icon": "☕", "title": "Cà phê sữa đá", "meta": "35.000đ"}],
                                "sheet": {
                                    "title": "Nhận món thế nào?",
                                    "options": [
                                        {"label": "Tự đến lấy", "hint": "10 phút", "selected": True},
                                        {"label": "Giao tận nơi", "hint": "20 phút"},
                                    ],
                                    "cta": "Xác nhận",
                                },
                            },
                            {
                                "id": "thanh-toan-qr",
                                "order": 3,
                                "title": "Chuyển khoản QR",
                                "screen_type": "qr",
                                "nav": {"title": "Chuyển khoản", "back": True},
                                "qr_box": {"amount": "74.000đ", "code_label": "VIETQR · LUNG COFFEE", "account": "MB Bank · 240419879999"},
                                "cta": {"label": "Tôi đã chuyển khoản"},
                            },
                        ],
                    }
                ],
            }
            sb_tmp = ws / "ai-workspace" / "tmp" / "sb.json"
            sb_tmp.write_text(json.dumps(sb_init, ensure_ascii=False), encoding="utf-8")

            r1 = json.loads(_cli(ws, "specs-view", "render", "--storyboard-json", "@ai-workspace/tmp/sb.json", "--renderer", "svg", "--no-open").stdout)
            self.assertEqual(r1["status"], "created")
            self.assertEqual(r1["theme_id"], "1.default")
            self.assertEqual(r1["renderer_used"], "svg")
            self.assertEqual(set(r1["generated_screens"]), {"menu-home", "chon-cach-nhan", "thanh-toan-qr"})
            self.assertEqual(r1["reused_screens"], [])

            out_dir = ws / "ai-workspace" / "reports" / "specs-view" / "01-v1-lung-coffee"
            for vp in ("app", "tablet", "pc"):
                self.assertTrue((out_dir / "assets" / f"menu-home-{vp}.svg").is_file())
                self.assertTrue((out_dir / "assets" / f"chon-cach-nhan-{vp}.svg").is_file())
                self.assertTrue((out_dir / "assets" / f"thanh-toan-qr-{vp}.svg").is_file())

            html_txt = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn("App (iOS)", html_txt)
            self.assertIn("Tablet (iPad)", html_txt)
            self.assertIn("PC (Desktop)", html_txt)
            self.assertIn("Chạy luồng", html_txt)
            self.assertIn("flow-connector", html_txt)
            self.assertIn("Theme: 1.default", html_txt)
            self.assertNotIn("<script>alert(1)</script>", html_txt)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_txt)

            # 3. AC-004: Chạy apply-patch (sửa 1 màn, thêm 1 màn mới, giữ nguyên `chon-cach-nhan` nhưng ĐỔI THỨ TỰ lên #1, xóa `thanh-toan-qr`)
            unchanged_svg = out_dir / "assets" / "chon-cach-nhan-app.svg"
            mtime_before = unchanged_svg.stat().st_mtime_ns

            patch = {
                "spec_version": "v1.1",
                "remove_screen_ids": ["thanh-toan-qr"],
                "upsert_screens": [
                    {
                        "id": "menu-home",
                        "flow_id": "dat-mon",
                        "title": "Thực đơn chính (Mới)",
                        "screen_type": "page",
                        "nav": {"title": "Lửng Quận 3"},
                        "items": [{"icon": "🍵", "title": "Matcha Latte", "meta": "45.000đ"}],
                    },
                    {
                        "id": "da-dat-don",
                        "flow_id": "dat-mon",
                        "title": "Đã đặt đơn thành công",
                        "screen_type": "success",
                        "nav": {"title": "Hoàn tất"},
                        "status_hero": {"title": "Đã đặt đơn LU-2482", "subtitle": "Quán đang pha chế món của bạn", "code": "2482", "tone": "success"},
                    },
                ],
                "screen_orders": {
                    "dat-mon": ["chon-cach-nhan", "menu-home", "da-dat-don"]
                },
            }
            patch_tmp = ws / "ai-workspace" / "tmp" / "patch.json"
            patch_tmp.write_text(json.dumps(patch, ensure_ascii=False), encoding="utf-8")

            r2 = json.loads(
                _cli(ws, "specs-view", "apply-patch", "--slug", "01-v1-lung-coffee", "--patch-json", "@ai-workspace/tmp/patch.json", "--renderer", "svg", "--no-open").stdout
            )
            self.assertEqual(r2["status"], "updated")
            # Màn `chon-cach-nhan` đổi thứ tự từ #2 -> #1 nhưng KHÔNG đổi nội dung -> BẮT BUỘC tái sử dụng cache, không ghi lại file SVG!
            self.assertEqual(r2["reused_screens"], ["chon-cach-nhan"])
            self.assertEqual(set(r2["generated_screens"]), {"menu-home", "da-dat-don"})
            self.assertEqual(r2["removed_screens"], ["thanh-toan-qr"])
            self.assertEqual(unchanged_svg.stat().st_mtime_ns, mtime_before)
            self.assertFalse((out_dir / "assets" / "thanh-toan-qr-app.svg").exists())

            manifest_after = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest_after["screens"]["chon-cach-nhan"]["order"], 1)
            self.assertEqual(manifest_after["screens"]["menu-home"]["order"], 2)
            self.assertEqual(manifest_after["screens"]["da-dat-don"]["order"], 3)

            # 4. Kiểm tra specs-view status + chặn path traversal trong custom_images
            st_out = json.loads(_cli(ws, "specs-view", "status").stdout)
            self.assertTrue(st_out["has_existing_storyboard"])
            self.assertEqual(st_out["resolved_theme"], "1.default")
            self.assertEqual(len(st_out["flows"][0]["screens"]), 3)

            evil_patch = {
                "upsert_screens": [
                    {
                        "id": "evil-screen",
                        "flow_id": "dat-mon",
                        "title": "Evil",
                        "custom_images": {"app": "../../../etc/passwd"},
                    }
                ]
            }
            patch_tmp.write_text(json.dumps(evil_patch), encoding="utf-8")
            evil_res = _cli(ws, "specs-view", "apply-patch", "--slug", "01-v1-lung-coffee", "--patch-json", "@ai-workspace/tmp/patch.json", "--renderer", "svg")
            self.assertNotEqual(evil_res.returncode, 0)

    def test_specs_view_v2_theme_grounding_blueprint_arrows_and_auto_renderer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "app"
            shutil.copytree(SRC_ROOT, ws)

            # Tạo workspace đã có sẵn Web app (React/Vite) + chọn theme 3.midnight trong setup.json
            (ws / "package.json").write_text(
                json.dumps({"name": "demo-web", "dependencies": {"react": "^18.0.0", "vite": "^5.0.0"}}),
                encoding="utf-8",
            )
            (ws / "ai-workspace" / "state").mkdir(parents=True, exist_ok=True)
            (ws / "ai-workspace" / "state" / "setup.json").write_text(
                json.dumps({"selected_theme": "3.midnight"}),
                encoding="utf-8",
            )
            specs_dir = ws / "ai-workspace" / "specs"
            specs_dir.mkdir(parents=True, exist_ok=True)
            (specs_dir / "INDEX.md").write_text("- Active Spec: `01-v2-dashboard.md`\n", encoding="utf-8")
            (specs_dir / "01-v2-dashboard.md").write_text(
                "# Analytics Dashboard v2\n\n- Version: `v2.0`\n- Màn hình dashboard 2 cột, card KPI và Hero 3D visual.\n",
                encoding="utf-8",
            )

            # 1. Status phải nhận diện được Web sẵn có (`existing_web_detected == True`) và Theme `3.midnight` từ setup.json
            st = json.loads(_cli(ws, "specs-view", "status").stdout)
            self.assertTrue(st["existing_web_detected"])
            self.assertEqual(st["recommended_grounding"], "hitl_chrome_grounding")
            self.assertEqual(st["resolved_theme"], "3.midnight")
            self.assertEqual(st["theme_source"], "setup.json")

            # 2. Render với --renderer auto (Chrome PNG nếu máy có Chrome, ngược lại fallback SVG),
            #    kèm Compositional Layout AST, Technical Blueprint asset_slot, Chrome Grounding & transition_to_next arrow
            grounding_file = ws / "ai-workspace" / "tmp" / "live-grounding.json"
            grounding_file.parent.mkdir(parents=True, exist_ok=True)
            grounding_file.write_text(
                json.dumps({"tokens": {"color_primary": "#38bdf8", "bg_canvas": "#09090b"}}),
                encoding="utf-8",
            )
            sb_v2 = {
                "slug": "01-v2-dashboard",
                "title": "Analytics Studio",
                "flows": [
                    {
                        "id": "overview",
                        "order": 1,
                        "title": "1. Tổng quan & Phân tích",
                        "screens": [
                            {
                                "id": "dash-home",
                                "order": 1,
                                "title": "Bảng điều khiển",
                                "transition_to_next": "Bấm xem chi tiết 3D",
                                "nav": {"title": "Overview"},
                                "layout": {
                                    "type": "col",
                                    "children": [
                                        {
                                            "type": "grid",
                                            "cols": 2,
                                            "children": [
                                                {"type": "kpi", "label": "MRR", "value": "$48,200", "delta": "+14%"},
                                                {"type": "kpi", "label": "Active Users", "value": "12,480", "delta": "+8%"},
                                            ],
                                        },
                                        {
                                            "type": "asset_slot",
                                            "category": "3D",
                                            "predicted_object": "Isometric Server Cluster Topology",
                                            "aspect_ratio": "16:9",
                                        },
                                    ],
                                },
                                "asset_slots": [
                                    {
                                        "category": "3D",
                                        "predicted_object": "Isometric Server Cluster Topology",
                                        "aspect_ratio": "16:9",
                                    }
                                ],
                            },
                            {
                                "id": "dash-detail",
                                "order": 2,
                                "title": "Chi tiết cụm máy chủ",
                                "nav": {"title": "Cluster Detail", "back": True},
                                "items": [{"title": "Node EU-West-1", "subtitle": "Latency 12ms", "badge": "OK", "active": True}],
                            },
                        ],
                    }
                ],
            }
            sb_file = ws / "ai-workspace" / "tmp" / "sb_v2.json"
            sb_file.write_text(json.dumps(sb_v2, ensure_ascii=False), encoding="utf-8")

            r1 = json.loads(
                _cli(
                    ws,
                    "specs-view",
                    "render",
                    "--storyboard-json",
                    "@ai-workspace/tmp/sb_v2.json",
                    "--grounding-json",
                    "@ai-workspace/tmp/live-grounding.json",
                    "--renderer",
                    "auto",
                    "--no-open",
                ).stdout
            )
            self.assertEqual(r1["status"], "created")
            self.assertEqual(r1["theme_id"], "3.midnight")
            self.assertIn(r1["renderer_used"], ("chrome", "svg"))

            out_dir = ws / "ai-workspace" / "reports" / "specs-view" / "01-v2-dashboard"
            manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["theme_id"], "3.midnight")
            expected_ext = ".png" if r1["renderer_used"] == "chrome" else ".svg"
            for vp in ("app", "tablet", "pc"):
                rel_p = manifest["screens"]["dash-home"]["assets"][vp]
                self.assertTrue(rel_p.endswith(expected_ext), f"Expected {expected_ext}, got {rel_p}")
                self.assertTrue((out_dir / rel_p).is_file())

            html_txt = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn("flow-connector", html_txt)
            self.assertIn("Bấm xem chi tiết 3D", html_txt)
            self.assertIn("Theme: 3.midnight", html_txt)

            # 3. Đổi nhãn mũi tên `transition_to_next` KHÔNG làm đổi content_hash -> 0 ảnh bị render lại!
            dash_asset = out_dir / manifest["screens"]["dash-home"]["assets"]["pc"]
            mtime_before = dash_asset.stat().st_mtime_ns
            edge_patch = {
                "upsert_screens": [
                    {
                        "id": "dash-home",
                        "flow_id": "overview",
                        "transition_to_next": "Click mở Cluster Detail",
                    }
                ]
            }
            patch_file = ws / "ai-workspace" / "tmp" / "edge_patch.json"
            patch_file.write_text(json.dumps(edge_patch, ensure_ascii=False), encoding="utf-8")
            r2 = json.loads(
                _cli(
                    ws,
                    "specs-view",
                    "apply-patch",
                    "--slug",
                    "01-v2-dashboard",
                    "--patch-json",
                    "@ai-workspace/tmp/edge_patch.json",
                    "--grounding-json",
                    "@ai-workspace/tmp/live-grounding.json",
                    "--renderer",
                    "auto",
                    "--no-open",
                ).stdout
            )
            self.assertEqual(set(r2["reused_screens"]), {"dash-home", "dash-detail"})
            self.assertEqual(r2["generated_screens"], [])
            self.assertEqual(dash_asset.stat().st_mtime_ns, mtime_before)
            html_after = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn("Click mở Cluster Detail", html_after)


if __name__ == "__main__":
    unittest.main()
