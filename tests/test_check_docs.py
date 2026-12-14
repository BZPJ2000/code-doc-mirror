import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "check_docs.py"
EXAMPLE = REPO / "examples" / "mini"

HEADER = "> 核对：2026-12-13 @ HEAD\n"


def run(root, *args):
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root), "--json", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return proc.returncode, json.loads(proc.stdout)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def body(lines: int) -> str:
    return "".join(f"VALUE_{i} = {i}\n" for i in range(lines))


class Draft(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "mini"
        shutil.copytree(EXAMPLE, self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_example_is_clean(self):
        code, result = run(self.root)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["code_files"], 3)
        self.assertEqual(result["missing_doc"], [])
        self.assertEqual(result["orphan_doc"], [])

    def test_missing_doc(self):
        write(self.root / "shop" / "inventory.py", body(30))
        code, result = run(self.root)
        self.assertEqual(code, 1)
        self.assertEqual([i["code"] for i in result["missing_doc"]], ["shop/inventory.py"])

    def test_short_file_exempt(self):
        write(self.root / "shop" / "tiny.py", body(3))
        code, result = run(self.root)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["missing_doc"], [])

    def test_broken_link(self):
        write(self.root / "docs" / "shop" / "extra.md", HEADER + "见 [文件](nowhere.md)\n")
        code, result = run(self.root)
        self.assertEqual(code, 1)
        self.assertEqual(result["broken_link"][0]["missing"], ["nowhere.md"])

    def test_orphan_doc(self):
        write(self.root / "docs" / "ghost.md", HEADER + "没有对应代码\n")
        code, result = run(self.root)
        self.assertEqual(code, 0)
        self.assertIn("docs/ghost.md", result["orphan_doc"])

    def test_orphan_is_error_under_strict(self):
        write(self.root / "docs" / "ghost.md", HEADER + "没有对应代码\n")
        code, _ = run(self.root, "--strict")
        self.assertEqual(code, 1)

    def test_missing_marker(self):
        write(self.root / "docs" / "shop" / "order.md", "# order\n\n没有头部元信息\n")
        code, result = run(self.root)
        self.assertEqual(code, 0)
        self.assertEqual(result["unmarked_doc"], ["docs/shop/order.md"])

    def test_archive_is_ignored(self):
        write(self.root / "docs" / "_archive" / "old.md", "已删除的模块\n")
        code, result = run(self.root)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["orphan_doc"], [])


class SkipFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "mini"
        shutil.copytree(EXAMPLE, self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_cli_skips_glob(self):
        write(self.root / "shop" / "sidecar.py", body(40))
        code, result = run(self.root, "--skip-files", "shop/sidecar.py")
        self.assertEqual(code, 0, result)
        self.assertEqual(result["missing_doc"], [])

    def test_config_skips_empty_init(self):
        write(self.root / "shop" / "extra" / "__init__.py", body(30))
        (self.root / "docmap.json").write_text(
            json.dumps({"skip_files": ["*__init__.py"]}), encoding="utf-8"
        )
        code, result = run(self.root)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["missing_doc"], [])

    def test_unmatched_pattern_still_reports(self):
        write(self.root / "shop" / "sidecar.py", body(40))
        code, result = run(self.root, "--skip-files", "other/*.py")
        self.assertEqual(code, 1)
        self.assertEqual([i["code"] for i in result["missing_doc"]], ["shop/sidecar.py"])

    def test_skipping_docs_dir_disables_mirror_checks(self):
        # 整个 docs 目录加进 skip 时，不该再报孤儿文档和模板里的示例链接
        write(self.root / "docs" / "ghost.md", HEADER + "见 [示例](nowhere.md)\n")
        (self.root / "docmap.json").write_text(
            json.dumps({"skip": ["docs"]}), encoding="utf-8"
        )
        code, result = run(self.root)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["orphan_doc"], [])
        self.assertEqual(result["broken_link"], [])


class Links(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "mini"
        shutil.copytree(EXAMPLE, self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_angle_bracket_and_anchor_are_legal(self):
        write(
            self.root / "docs" / "shop" / "extra.md",
            HEADER + "见 [甲](<pricing.md>)、[乙](pricing.md#L3)、[丙](pricing.md?raw=1)\n",
        )
        code, result = run(self.root)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["broken_link"], [])

    def test_anchor_does_not_mask_missing_file(self):
        write(self.root / "docs" / "shop" / "extra.md", HEADER + "见 [甲](nowhere.md#L3)\n")
        code, result = run(self.root)
        self.assertEqual(code, 1)
        self.assertEqual(result["broken_link"][0]["missing"], ["nowhere.md"])


@unittest.skipIf(shutil.which("git") is None, "需要 git")
class Staleness(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "mini"
        shutil.copytree(EXAMPLE, self.root)
        env = dict(
            os.environ,
            GIT_AUTHOR_DATE="2026-01-01T00:00:00",
            GIT_COMMITTER_DATE="2026-01-01T00:00:00",
        )
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "init", env=env)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def git(self, *args, env=None):
        subprocess.run(
            ["git", "-C", str(self.root), *args],
            check=True,
            capture_output=True,
            env=env,
        )

    def test_fresh_docs_pass(self):
        code, result = run(self.root)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["stale_doc"], [])

    def test_old_check_date_is_stale(self):
        doc = self.root / "docs" / "shop" / "pricing.md"
        text = doc.read_text(encoding="utf-8")
        text = re.sub(r"(核对：)\d{4}-\d{2}-\d{2}", r"\g<1>2025-12-31", text)
        doc.write_text(text, encoding="utf-8")
        code, result = run(self.root)
        self.assertEqual(code, 1)
        self.assertEqual(result["stale_doc"][0]["doc"], "docs/shop/pricing.md")

    def test_changed_scope_narrows(self):
        doc = self.root / "docs" / "shop" / "pricing.md"
        text = doc.read_text(encoding="utf-8")
        text = re.sub(r"(核对：)\d{4}-\d{2}-\d{2}", r"\g<1>2025-12-31", text)
        doc.write_text(text, encoding="utf-8")
        code, result = run(self.root, "--changed")
        self.assertEqual(code, 0, result)
        self.assertEqual(result["code_files"], 0)


if __name__ == "__main__":
    unittest.main()
