"""Kiểm thử nghiệm thu Bước 8: Ownership Manifest, Đóng gói sạch, Xung đột Cài đặt/Cập nhật, Obsolete Cleanup & Rollback."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = WORKSPACE_ROOT / "src"
SCRIPTS_DIR = SRC_ROOT / ".speedy" / "scripts"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from contracts import ErrorCode, SpeedyError  # noqa: E402
from installer_core import (  # noqa: E402
    apply_install_or_update,
    export_clean_package,
    rollback_from_backup,
    update_from_source,
    write_manifest_in_place,
)


class TestStep8PackageInstallUpdateRollback(unittest.TestCase):
    def test_package_install_conflict_preservation_obsolete_removal_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pkg_v1 = Path(tmp) / "pkg_v1"
            pkg_v2 = Path(tmp) / "pkg_v2"
            user_app = Path(tmp) / "user_app"
            user_app.mkdir(parents=True, exist_ok=True)

            # Dự án của user đã có sẵn AGENTS.md tùy chỉnh và một rule riêng trong .agents/rules/
            user_agents_md = "# Custom Project Rules\nQuy định riêng của team.\n"
            (user_app / "AGENTS.md").write_text(user_agents_md, encoding="utf-8")
            custom_rule = user_app / ".agents" / "rules" / "99-team-rule.md"
            custom_rule.parent.mkdir(parents=True, exist_ok=True)
            custom_rule.write_text("---\ntrigger: always_on\ndescription: Team rule\n---\n# Team\n", encoding="utf-8")

            export_clean_package(SRC_ROOT, pkg_v1)

            # 1. Cài đặt khi có xung đột AGENTS.md mà chưa chỉ định cách xử lý -> phải chặn lại (không ghi đè âm thầm!)
            with self.assertRaises(SpeedyError) as conf_err:
                apply_install_or_update(pkg_v1, user_app, dry_run=False)
            self.assertEqual(conf_err.exception.code, ErrorCode.CONTRACT_VIOLATION)
            self.assertEqual((user_app / "AGENTS.md").read_text(encoding="utf-8"), user_agents_md)

            # 2. Cài đặt với allow_with_conflicts_skipped=True -> cài đầy đủ Speedy nhưng GIỮ NGUYÊN AGENTS.md và 99-team-rule.md!
            inst = apply_install_or_update(pkg_v1, user_app, dry_run=False, allow_with_conflicts_skipped=True)
            self.assertTrue(inst["applied"])
            self.assertEqual((user_app / "AGENTS.md").read_text(encoding="utf-8"), user_agents_md)
            self.assertTrue(custom_rule.is_file())
            self.assertTrue((user_app / ".speedy" / "scripts" / "speedy_cli.py").is_file())

            # Người dùng tạo dữ liệu runtime thật trong ai-workspace/sessions/
            rt_session_file = user_app / "ai-workspace" / "sessions" / "2026-11-27-real-work-123abc" / "state.json"
            rt_session_file.parent.mkdir(parents=True, exist_ok=True)
            rt_session_file.write_text('{"sid": "2026-11-27-real-work-123abc"}', encoding="utf-8")

            # 3. Chuẩn bị gói nâng cấp minor: nâng VERSION, thêm 1 file mới, và xóa 1 file kit-owned cũ (repomap.md) để test dọn obsolete
            base_ver = (SRC_ROOT / ".speedy" / "VERSION").read_text(encoding="utf-8").strip()
            maj, min_, pat = (int(x) for x in base_ver.split("."))
            next_minor = f"{maj}.{min_ + 1}.0"
            export_clean_package(SRC_ROOT, pkg_v2)
            (pkg_v2 / ".speedy" / "VERSION").write_text(f"{next_minor}\n", encoding="utf-8")
            (pkg_v2 / ".speedy" / "commands" / "new-helper.md").write_text("# New Helper\n", encoding="utf-8")
            (pkg_v2 / ".speedy" / "commands" / "repomap.md").unlink()
            write_manifest_in_place(pkg_v2)

            # Update qua update_from_source (local source): giữ nguyên ai-workspace/, giữ AGENTS.md, xóa đúng file obsolete repomap.md!
            upd = update_from_source(
                user_app,
                source=str(pkg_v2),
                dry_run=False,
                allow_with_conflicts_skipped=True,
            )
            self.assertTrue(upd["applied"])
            self.assertEqual((user_app / ".speedy" / "VERSION").read_text(encoding="utf-8").strip(), next_minor)
            self.assertTrue((user_app / ".speedy" / "commands" / "new-helper.md").is_file())
            self.assertFalse((user_app / ".speedy" / "commands" / "repomap.md").exists())
            self.assertTrue(rt_session_file.is_file(), "Update phải bảo toàn tuyệt đối dữ liệu runtime ai-workspace!")
            self.assertTrue(custom_rule.is_file())

            # 4. Rollback từ bản backup của đợt update -> khôi phục lại base_ver và file repomap.md, gỡ bỏ new-helper.md, giữ nguyên runtime!
            rb = rollback_from_backup(Path(upd["backup_dir"]), user_app)
            self.assertTrue(rb["rolled_back"])
            self.assertEqual((user_app / ".speedy" / "VERSION").read_text(encoding="utf-8").strip(), base_ver)
            self.assertTrue((user_app / ".speedy" / "commands" / "repomap.md").is_file())
            self.assertFalse((user_app / ".speedy" / "commands" / "new-helper.md").exists())
            self.assertTrue(rt_session_file.is_file())

    def test_update_from_git_remote_annotated_tag(self) -> None:
        """Kiểm chứng cập nhật qua Git repository cục bộ có annotated tag SemVer patch mới hơn."""
        with tempfile.TemporaryDirectory() as tmp:
            bare_repo = Path(tmp) / "remote.git"
            work_repo = Path(tmp) / "work_repo"
            target_app = Path(tmp) / "target_app"

            base_ver = (SRC_ROOT / ".speedy" / "VERSION").read_text(encoding="utf-8").strip()
            maj, min_, pat = (int(x) for x in base_ver.split("."))
            next_patch = f"{maj}.{min_}.{pat + 1}"
            tag_name = f"speedy-v{next_patch}"

            export_clean_package(SRC_ROOT, target_app)
            export_clean_package(SRC_ROOT, work_repo / "src")
            (work_repo / "src" / ".speedy" / "VERSION").write_text(f"{next_patch}\n", encoding="utf-8")
            write_manifest_in_place(work_repo / "src")

            env = {
                **os.environ,
                "GIT_AUTHOR_NAME": "Test",
                "GIT_AUTHOR_EMAIL": "test@example.com",
                "GIT_COMMITTER_NAME": "Test",
                "GIT_COMMITTER_EMAIL": "test@example.com",
            }
            subprocess.run(["git", "init", "--bare", str(bare_repo)], check=True, capture_output=True)
            subprocess.run(["git", "init", str(work_repo)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(work_repo), "add", "."], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(work_repo), "commit", "-m", f"release {next_patch}"], check=True, capture_output=True, env=env)
            subprocess.run(
                ["git", "-C", str(work_repo), "tag", "-a", tag_name, "-m", f"Annotated v{next_patch}"],
                check=True,
                capture_output=True,
                env=env,
            )
            subprocess.run(
                ["git", "-C", str(work_repo), "push", str(bare_repo), "HEAD", tag_name],
                check=True,
                capture_output=True,
                env=env,
            )

            res = update_from_source(target_app, source=str(bare_repo), dry_run=False)
            self.assertTrue(res["applied"])
            self.assertEqual((target_app / ".speedy" / "VERSION").read_text(encoding="utf-8").strip(), next_patch)

            # Gọi update lần nữa khi đã ở bản mới nhất -> trả UP_TO_DATE
            up_to_date = update_from_source(target_app, source=str(bare_repo), dry_run=False)
            self.assertEqual(up_to_date["status"], "UP_TO_DATE")

    def test_auto_gitignore_idempotent_and_rollback(self) -> None:
        """Khi cài Speedy, .gitignore chỉ ignore .speedy/ & ai-workspace/ (không chặn Antigravity quét .agents/); .git/info/exclude ignore .agents/ & AGENTS.md."""
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "pkg"
            export_clean_package(SRC_ROOT, pkg)
            app = Path(tmp) / "user_app"
            app.mkdir()
            (app / ".git" / "info").mkdir(parents=True)
            (app / ".gitignore").write_text("node_modules/\n.env\n", encoding="utf-8")

            res1 = apply_install_or_update(pkg, app, dry_run=False)
            self.assertTrue(res1["applied"])
            self.assertEqual(res1["gitignore"]["action"], "appended")
            gi_text = (app / ".gitignore").read_text(encoding="utf-8")
            self.assertIn("node_modules/", gi_text)
            self.assertIn("/.speedy/", gi_text)
            self.assertIn("/ai-workspace/", gi_text)
            self.assertNotIn("/.agents/", gi_text)
            self.assertNotIn("/AGENTS.md", gi_text)

            ex_text = (app / ".git" / "info" / "exclude").read_text(encoding="utf-8")
            self.assertIn("/.agents/", ex_text)
            self.assertIn("/AGENTS.md", ex_text)

            # Cài lại lần 2 -> không nhân đôi block .gitignore và .git/info/exclude
            res2 = apply_install_or_update(pkg, app, dry_run=False)
            self.assertEqual(res2["gitignore"]["action"], "unchanged")
            self.assertEqual(res2["gitignore"]["git_exclude"]["action"], "unchanged")
            self.assertEqual((app / ".gitignore").read_text(encoding="utf-8").count("# >>> Speedy DevKit (local) >>>"), 1)

            # Rollback về trước khi cài -> khôi phục đúng .gitignore gốc và xóa .git/info/exclude mới tạo
            rollback_from_backup(Path(res1["backup_dir"]), app)
            self.assertEqual((app / ".gitignore").read_text(encoding="utf-8"), "node_modules/\n.env\n")
            self.assertFalse((app / ".git" / "info" / "exclude").exists())

    def test_auto_gitignore_creates_when_missing_and_removes_on_rollback(self) -> None:
        """Nếu dự án đích chưa có .gitignore, tự tạo mới với /.speedy/ & /ai-workspace/ và xóa sạch khi rollback."""
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "pkg"
            export_clean_package(SRC_ROOT, pkg)
            app = Path(tmp) / "fresh_app"
            app.mkdir()
            self.assertFalse((app / ".gitignore").exists())

            res = apply_install_or_update(
                pkg,
                app,
                dry_run=False,
                source_meta={"source_url": str(pkg), "source_kind": "local"},
            )
            self.assertEqual(res["gitignore"]["action"], "created")
            gi_text = (app / ".gitignore").read_text(encoding="utf-8")
            self.assertIn("/.speedy/", gi_text)
            self.assertIn("/ai-workspace/", gi_text)
            self.assertNotIn("/.agents/", gi_text)
            self.assertTrue((app / ".speedy" / "config" / "source.local.json").is_file())

            rollback_from_backup(Path(res["backup_dir"]), app)
            self.assertFalse((app / ".gitignore").exists())
            self.assertFalse((app / ".speedy" / "config" / "source.local.json").exists())

    def test_remote_install_sh_branch_fallback_and_zero_config_update(self) -> None:
        """Kiểm chứng E2E scripts/install.sh (1 lệnh) + tạo .gitignore + zero-config /update-speedy (branch fallback -> tag)."""
        import shutil

        with tempfile.TemporaryDirectory() as tmp:
            bare_repo = Path(tmp) / "remote.git"
            work_repo = Path(tmp) / "work_repo"
            target_app = Path(tmp) / "my user app"
            target_app.mkdir(parents=True)

            # Chuẩn bị bản sao repo Builder tối giản (scripts/install.py + src/) trên nhánh main (chưa có tag)
            (work_repo / "scripts").mkdir(parents=True)
            shutil.copy2(WORKSPACE_ROOT / "scripts" / "install.py", work_repo / "scripts" / "install.py")
            export_clean_package(SRC_ROOT, work_repo / "src")

            env = {
                **os.environ,
                "PYTHONDONTWRITEBYTECODE": "1",
                "GIT_AUTHOR_NAME": "Test",
                "GIT_AUTHOR_EMAIL": "test@example.com",
                "GIT_COMMITTER_NAME": "Test",
                "GIT_COMMITTER_EMAIL": "test@example.com",
            }
            subprocess.run(["git", "init", "--bare", "-b", "main", str(bare_repo)], check=True, capture_output=True)
            subprocess.run(["git", "init", "-b", "main", str(work_repo)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(work_repo), "add", "."], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(work_repo), "commit", "-m", "init main"], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(work_repo), "push", str(bare_repo), "main"], check=True, capture_output=True, env=env)

            # 1. Cài 1 lệnh bằng scripts/install.sh (kể cả khi đường dẫn target có khoảng trắng)
            inst_proc = subprocess.run(
                [
                    "bash",
                    str(WORKSPACE_ROOT / "scripts" / "install.sh"),
                    "--target",
                    str(target_app),
                    "--source",
                    str(bare_repo),
                ],
                capture_output=True,
                text=True,
                env=env,
                timeout=60,
            )
            self.assertEqual(inst_proc.returncode, 0, inst_proc.stderr)
            self.assertIn("/update-speedy", inst_proc.stdout)
            self.assertTrue((target_app / ".gitignore").is_file())
            self.assertTrue((target_app / ".agents" / "skills" / "update-speedy" / "SKILL.md").is_file())
            local_cfg_path = target_app / ".speedy" / "config" / "source.local.json"
            self.assertTrue(local_cfg_path.is_file())
            local_cfg = json.loads(local_cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(local_cfg["source_url"], str(bare_repo))
            self.assertEqual(local_cfg["source_kind"], "branch")
            self.assertEqual(local_cfg["source_ref"], "main")

            # Tạo dữ liệu runtime người dùng để xác minh luôn được bảo toàn
            rt_note = target_app / "ai-workspace" / "plans" / "my-feature.md"
            rt_note.write_text("# My Feature Plan\n", encoding="utf-8")

            # 2. Chạy `speedy_cli.py update` KHÔNG truyền --source -> trả UP_TO_DATE
            cli = target_app / ".speedy" / "scripts" / "speedy_cli.py"
            up0 = subprocess.run(
                [sys.executable, "-B", str(cli), "--workspace", str(target_app), "update"],
                capture_output=True,
                text=True,
                env=env,
                timeout=30,
            )
            self.assertEqual(up0.returncode, 0, up0.stderr)
            self.assertEqual(json.loads(up0.stdout)["status"], "UP_TO_DATE")

            # 3. Xóa 1 file kit-owned -> chạy update KHÔNG còn báo UP_TO_DATE mà đề xuất khôi phục
            missing_cmd = target_app / ".speedy" / "commands" / "update-speedy.md"
            missing_cmd.unlink()
            up_heal = subprocess.run(
                [sys.executable, "-B", str(cli), "--workspace", str(target_app), "update"],
                capture_output=True,
                text=True,
                env=env,
                timeout=30,
            )
            self.assertEqual(up_heal.returncode, 0, up_heal.stderr)
            heal_data = json.loads(up_heal.stdout)
            self.assertIn(".speedy/commands/update-speedy.md", heal_data["plan"]["to_create"])

            # 4. Đẩy commit mới lên main -> chạy update --apply --skip-conflicts KHÔNG cần --source
            (work_repo / "src" / ".speedy" / "commands" / "branch-feature.md").write_text("# Branch Feature\n", encoding="utf-8")
            write_manifest_in_place(work_repo / "src")
            subprocess.run(["git", "-C", str(work_repo), "add", "."], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(work_repo), "commit", "-m", "add branch feature"], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(work_repo), "push", str(bare_repo), "main"], check=True, capture_output=True, env=env)

            up1 = subprocess.run(
                [sys.executable, "-B", str(cli), "--workspace", str(target_app), "update", "--apply", "--skip-conflicts"],
                capture_output=True,
                text=True,
                env=env,
                timeout=60,
            )
            self.assertEqual(up1.returncode, 0, up1.stderr)
            self.assertTrue(json.loads(up1.stdout)["applied"])
            self.assertTrue((target_app / ".speedy" / "commands" / "branch-feature.md").is_file())
            self.assertTrue(missing_cmd.is_file())
            self.assertTrue(rt_note.is_file())

            # 5. Gắn tag phát hành ở commit mới hơn -> chuyển mượt từ branch sang tag!
            base_ver = (SRC_ROOT / ".speedy" / "VERSION").read_text(encoding="utf-8").strip()
            tag_name = f"speedy-v{base_ver}"
            (work_repo / "src" / ".speedy" / "commands" / "tag-release.md").write_text("# Tag Release\n", encoding="utf-8")
            write_manifest_in_place(work_repo / "src")
            subprocess.run(["git", "-C", str(work_repo), "add", "."], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(work_repo), "commit", "-m", f"release v{base_ver}"], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(work_repo), "tag", "-a", tag_name, "-m", f"v{base_ver}"], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(work_repo), "push", str(bare_repo), "main", tag_name], check=True, capture_output=True, env=env)

            up2 = subprocess.run(
                [sys.executable, "-B", str(cli), "--workspace", str(target_app), "update", "--apply", "--skip-conflicts"],
                capture_output=True,
                text=True,
                env=env,
                timeout=60,
            )
            self.assertEqual(up2.returncode, 0, up2.stderr)
            self.assertTrue(json.loads(up2.stdout)["applied"])
            self.assertTrue((target_app / ".speedy" / "commands" / "tag-release.md").is_file())
            self.assertEqual(json.loads(local_cfg_path.read_text(encoding="utf-8"))["source_kind"], "tag")

    def test_git_argument_injection_blocked(self) -> None:
        """Chặn argument injection khi --source hoặc --ref bắt đầu bằng '-' ở cả Python lẫn install.sh."""
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            export_clean_package(SRC_ROOT, app)
            with self.assertRaises(SpeedyError) as err1:
                update_from_source(app, source="--upload-pack=echo", dry_run=True)
            self.assertEqual(err1.exception.code, ErrorCode.INVALID_INPUT)

            with self.assertRaises(SpeedyError) as err2:
                update_from_source(app, source="https://example.com/repo.git", ref="--evil", dry_run=True)
            self.assertEqual(err2.exception.code, ErrorCode.INVALID_INPUT)

            sh_proc = subprocess.run(
                ["bash", str(WORKSPACE_ROOT / "scripts" / "install.sh"), "--target", str(app), "--source", "--upload-pack=echo"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(sh_proc.returncode, 2)

    def test_auto_heal_git_exclude_when_git_init_after_install(self) -> None:
        """Nếu cài Speedy trước khi `git init`, `session new` tự vá `.git/info/exclude` để chặn commit `.agents/` và `AGENTS.md`."""
        with tempfile.TemporaryDirectory() as tmp:
            pkg_dir = Path(tmp) / "pkg"
            app = Path(tmp) / "greenfield_app"
            app.mkdir(parents=True)
            export_clean_package(SRC_ROOT, pkg_dir)

            # 1. Cài Speedy khi CHƯA có .git/
            res = apply_install_or_update(pkg_dir, app, dry_run=False)
            self.assertTrue(res["applied"])
            self.assertEqual(res["gitignore"]["git_exclude"]["action"], "skipped_no_git_dir")

            # 2. Người dùng chạy `git init` sau khi cài
            subprocess.run(["git", "init", "-q"], cwd=str(app), check=True)

            # 3. Chạy `session new` -> tự vá `.git/info/exclude`!
            cli = app / ".speedy" / "scripts" / "speedy_cli.py"
            sn = subprocess.run(
                [sys.executable, "-B", str(cli), "--workspace", str(app), "session", "new", "--slug", "init-check", "--goal", "Test heal"],
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                timeout=20,
            )
            self.assertEqual(sn.returncode, 0, sn.stderr)
            exclude_txt = (app / ".git" / "info" / "exclude").read_text(encoding="utf-8")
            self.assertIn("/.agents/", exclude_txt)
            self.assertIn("/AGENTS.md", exclude_txt)

            # 4. `git status --porcelain` không hiện `.agents/` hay `AGENTS.md`!
            st = subprocess.run(["git", "status", "--porcelain"], cwd=str(app), capture_output=True, text=True, check=True).stdout
            self.assertNotIn(".agents", st)
            self.assertNotIn("AGENTS.md", st)

    def test_git_exclude_monorepo_subfolder_worktree_cli_heal_and_tracked_warning(self) -> None:
        """Hỗ trợ đầy đủ monorepo subfolder, git worktree, auto-heal trên mọi lệnh CLI và cảnh báo khi file đã bị track."""
        with tempfile.TemporaryDirectory() as tmp:
            pkg_dir = Path(tmp) / "pkg"
            export_clean_package(SRC_ROOT, pkg_dir)

            # 1. Monorepo subfolder: .git nằm ở repo cha, Speedy cài ở apps/web
            mono = Path(tmp) / "mono"
            web_app = mono / "apps" / "web"
            web_app.mkdir(parents=True)
            subprocess.run(["git", "init", "-q"], cwd=str(mono), check=True)
            res_mono = apply_install_or_update(pkg_dir, web_app, dry_run=False)
            self.assertTrue(res_mono["applied"])
            ge_mono = res_mono["gitignore"]["git_exclude"]
            self.assertEqual(ge_mono["prefix"], "apps/web")
            self.assertEqual(ge_mono["entries"], ["/apps/web/.agents/", "/apps/web/AGENTS.md"])
            mono_exclude = (mono / ".git" / "info" / "exclude").read_text(encoding="utf-8")
            self.assertIn("/apps/web/.agents/", mono_exclude)
            self.assertIn("/apps/web/AGENTS.md", mono_exclude)

            st_mono = subprocess.run(["git", "status", "--porcelain"], cwd=str(mono), capture_output=True, text=True, check=True).stdout
            self.assertNotIn(".agents", st_mono)
            self.assertNotIn("AGENTS.md", st_mono)

            # 2. Git worktree (.git là FILE, không phải folder) + cảnh báo khi AGENTS.md đã bị track sẵn
            repo = Path(tmp) / "main_repo"
            repo.mkdir(parents=True)
            subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
            subprocess.run(["git", "config", "user.email", "test@local"], cwd=str(repo), check=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=str(repo), check=True)
            (repo / "README.md").write_text("# Main\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=str(repo), check=True)
            subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=str(repo), check=True)

            wt_dir = Path(tmp) / "wt_app"
            subprocess.run(["git", "worktree", "add", "-q", "-b", "feat-wt", str(wt_dir)], cwd=str(repo), check=True)
            self.assertTrue((wt_dir / ".git").is_file())

            res_wt = apply_install_or_update(pkg_dir, wt_dir, dry_run=False)
            self.assertTrue(res_wt["applied"])
            self.assertNotEqual(res_wt["gitignore"]["git_exclude"]["action"], "skipped_no_git_dir")
            st_wt = subprocess.run(["git", "status", "--porcelain"], cwd=str(wt_dir), capture_output=True, text=True, check=True).stdout
            self.assertNotIn(".agents", st_wt)
            self.assertNotIn("AGENTS.md", st_wt)

            # 3. Nếu AGENTS.md lỡ bị `git add -f` (tracked) -> ensure_speedy_gitignore phải trả `tracked_warning`
            subprocess.run(["git", "add", "-f", "AGENTS.md"], cwd=str(wt_dir), check=True)
            res_tracked = apply_install_or_update(pkg_dir, wt_dir, dry_run=False)
            self.assertIn("tracked_warning", res_tracked["gitignore"]["git_exclude"])
            self.assertIn("git rm -r --cached", res_tracked["gitignore"]["git_exclude"]["tracked_warning"])

            # 4. Auto-heal trên lệnh CLI bất kỳ (không chỉ `session new`), ví dụ `capabilities` sau khi `git init`
            app2 = Path(tmp) / "late_git_app"
            app2.mkdir(parents=True)
            apply_install_or_update(pkg_dir, app2, dry_run=False)
            subprocess.run(["git", "init", "-q"], cwd=str(app2), check=True)
            cli2 = app2 / ".speedy" / "scripts" / "speedy_cli.py"
            cap = subprocess.run(
                [sys.executable, "-B", str(cli2), "--workspace", str(app2), "capabilities"],
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                timeout=20,
            )
            self.assertEqual(cap.returncode, 0, cap.stderr)
            st_app2 = subprocess.run(["git", "status", "--porcelain"], cwd=str(app2), capture_output=True, text=True, check=True).stdout
            self.assertNotIn(".agents", st_app2)
            self.assertNotIn("AGENTS.md", st_app2)


if __name__ == "__main__":
    unittest.main()
