#!/usr/bin/env python3
"""检查代码树与镜像文档树是否一致。

    python check_docs.py --root .
    python check_docs.py --root . --changed
    python check_docs.py --root . --changed --base origin/main
    python check_docs.py --root . --json

退出码：0 通过，1 有问题，2 无法执行。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from fnmatch import fnmatch
from pathlib import Path

DEFAULT_EXTS = (".py",)
DEFAULT_SKIP_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", ".pytest_cache", ".mypy_cache",
    ".ruff_cache", ".tox", "node_modules", ".venv", "venv", "env",
    "dist", "build", "outputs", "vendor", "_vendor", "third_party",
    "site-packages", ".idea", ".vscode", "_archive",
}
DOCS_DIR = "docs"
MAP_FILE = "MAP.md"
CONFIG_FILE = "docmap.json"
MARK_RE = re.compile(r"核对[：:]\s*(\d{4}-\d{2}-\d{2})")
LINK_RE = re.compile(r"\[[^\]\n]*\]\(([^)\s]+)\)")


def walk(root: Path, skip_dirs: set[str]):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if d not in skip_dirs and not d.startswith(".")
        )
        yield Path(dirpath), filenames


def read_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def load_config(root: Path) -> dict:
    path = root / CONFIG_FILE
    if not path.is_file():
        return {}
    try:
        return json.loads(read_text(path))
    except json.JSONDecodeError as exc:
        print(f"配置文件解析失败：{path}：{exc}", file=sys.stderr)
        return {}


def git(root: Path, *args: str) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout if proc.returncode == 0 else None


def split_z(out: str) -> list[str]:
    return [item for item in out.split("\0") if item]


def changed_paths(root: Path, base: str | None) -> set[str] | None:
    paths: set[str] = set()
    if base:
        for args in (
            ("diff", "--name-only", "-z", base),
            ("ls-files", "--others", "--exclude-standard", "-z"),
        ):
            out = git(root, *args)
            if out is None:
                return None
            paths.update(split_z(out))
        return paths

    out = git(root, "status", "--porcelain", "-z")
    if out is None:
        return None
    items = split_z(out)
    index = 0
    while index < len(items):
        entry = items[index]
        index += 1
        if len(entry) < 4:
            continue
        status, path = entry[:2], entry[3:]
        paths.add(path)
        if "R" in status or "C" in status:
            index += 1
    return paths


class Repo:
    def __init__(self, root: Path):
        self.root = root
        self._dates: dict[str, str | None] = {}

    def last_commit_date(self, rel: str) -> str | None:
        if rel not in self._dates:
            out = git(self.root, "log", "-1", "--format=%cs", "--", rel)
            self._dates[rel] = out.strip() if out and out.strip() else None
        return self._dates[rel]


def broken_links(md: Path) -> list[str]:
    text = read_text(md)
    missing: list[str] = []
    for match in LINK_RE.finditer(text):
        target = match.group(1)
        if target.startswith(("http://", "https://", "mailto:", "#", "//")):
            continue
        # 尖括号包裹、带锚点或查询串的写法都合法，剥掉后再判断
        target = target.split("#", 1)[0].split("?", 1)[0].strip("<>")
        if not target:
            continue
        for candidate in {target, target.replace("%20", " ")}:
            if (md.parent / candidate).exists():
                break
        else:
            missing.append(target)
    return missing


def collect(root: Path, repo: Repo, exts, skip_dirs, min_lines, scope, skip_files=()):
    docs_root = root / DOCS_DIR
    code_files: list[str] = []
    for dirpath, filenames in walk(root, skip_dirs):
        for name in filenames:
            path = Path(dirpath) / name
            if path.suffix not in exts:
                continue
            rel = path.relative_to(root).as_posix()
            if rel.split("/")[0] == DOCS_DIR:
                continue
            # 空壳、纯转发、一次性脚本按文件名模式排除，不用为此加目录规则
            if any(fnmatch(rel, pat) for pat in skip_files):
                continue
            code_files.append(rel)

    if scope is not None:
        code_files = [rel for rel in code_files if rel in scope]

    missing: list[dict] = []
    stale: list[dict] = []
    unmarked: list[str] = []

    for rel in code_files:
        rel_path = Path(rel)
        doc = docs_root / rel_path.with_suffix(".md")
        if not doc.is_file():
            code_abs = root / rel_path
            try:
                lines = len(read_text(code_abs).splitlines())
            except OSError:
                lines = 0
            if lines >= min_lines:
                missing.append({"code": rel, "lines": lines,
                                "expected_doc": (Path(DOCS_DIR) / rel_path.with_suffix(".md")).as_posix()})
            continue

        text = read_text(doc)
        doc_rel = (Path(DOCS_DIR) / rel_path.with_suffix(".md")).as_posix()
        match = MARK_RE.search(text)
        if not match:
            unmarked.append(doc_rel)
            continue
        code_date = repo.last_commit_date(rel)
        if code_date and match.group(1) < code_date:
            stale.append({"doc": doc_rel, "checked": match.group(1), "code_changed": code_date})

    orphans: list[str] = []
    if docs_root.is_dir() and DOCS_DIR not in skip_dirs:
        for dirpath, filenames in walk(docs_root, set()):
            for name in filenames:
                if not name.endswith(".md"):
                    continue
                path = Path(dirpath) / name
                rel = path.relative_to(docs_root)
                if rel.parts[0] == "_archive" or name in (MAP_FILE, "README.md"):
                    continue
                stem = rel.with_suffix("")
                if any((root / stem.with_suffix(ext)).exists() for ext in exts):
                    continue
                orphans.append((Path(DOCS_DIR) / rel).as_posix())

    links: list[dict] = []
    if docs_root.is_dir() and DOCS_DIR not in skip_dirs:
        for dirpath, filenames in walk(docs_root, set()):
            for name in filenames:
                if not name.endswith(".md"):
                    continue
                path = Path(dirpath) / name
                lost = broken_links(path)
                if lost:
                    links.append({"doc": path.relative_to(root).as_posix(), "missing": lost})

    return {
        "code_files": len(code_files),
        "missing_doc": missing,
        "stale_doc": stale,
        "unmarked_doc": unmarked,
        "orphan_doc": orphans,
        "broken_link": links,
    }


def render(result: dict, root: Path) -> None:
    errors = len(result["missing_doc"]) + len(result["stale_doc"]) + len(result["broken_link"])
    warnings = len(result["unmarked_doc"]) + len(result["orphan_doc"])

    print(f"docs 校验 · {root}")
    print(f"代码文件 {result['code_files']} 个 · 错误 {errors} · 警告 {warnings}")

    if result["missing_doc"]:
        print(f"\n[错误] 缺少文档 {len(result['missing_doc'])}")
        for item in result["missing_doc"]:
            print(f"  {item['code']}  ({item['lines']} 行)  →  {item['expected_doc']}")

    if result["stale_doc"]:
        print(f"\n[错误] 文档过期 {len(result['stale_doc'])}")
        for item in result["stale_doc"]:
            print(f"  {item['doc']}  核对 {item['checked']} 早于代码 {item['code_changed']}")

    if result["broken_link"]:
        print(f"\n[错误] 链接失效 {len(result['broken_link'])}")
        for item in result["broken_link"]:
            for target in item["missing"]:
                print(f"  {item['doc']}  →  {target}")

    if result["unmarked_doc"]:
        print(f"\n[警告] 缺少核对标记 {len(result['unmarked_doc'])}")
        for doc in result["unmarked_doc"]:
            print(f"  {doc}")

    if result["orphan_doc"]:
        print(f"\n[警告] 没有对应代码 {len(result['orphan_doc'])}")
        for doc in result["orphan_doc"]:
            print(f"  {doc}")

    if errors == 0 and warnings == 0:
        print("\n通过")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="检查代码树与镜像文档树是否一致")
    parser.add_argument("--root", default=".", help="项目根目录，默认当前目录")
    parser.add_argument("--changed", action="store_true", help="只检查本次改动涉及的文件")
    parser.add_argument("--base", help="配合 --changed，比较的基准分支或提交")
    parser.add_argument("--ext", action="append", help="代码文件扩展名，可重复，默认 .py")
    parser.add_argument("--skip", action="append", help="额外跳过的目录名，可重复")
    parser.add_argument("--skip-files", action="append",
                        help="按相对路径模式排除文件，支持通配符，可重复，例如 '*__init__.py'")
    parser.add_argument("--min-lines", type=int, help="低于此行数不要求建档，默认 20")
    parser.add_argument("--strict", action="store_true", help="警告也计为失败")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"根目录不存在：{root}", file=sys.stderr)
        return 2

    config = load_config(root)
    exts = tuple(args.ext or config.get("exts") or DEFAULT_EXTS)
    skip_dirs = set(DEFAULT_SKIP_DIRS) | set(args.skip or config.get("skip") or [])
    skip_files = tuple(args.skip_files or config.get("skip_files") or ())
    min_lines = args.min_lines if args.min_lines is not None else config.get("min_lines", 20)

    scope = None
    if args.changed:
        scope = changed_paths(root, args.base)
        if scope is None:
            print("无法读取 git 改动，改用全库检查", file=sys.stderr)
        else:
            scope = {p.replace("\\", "/") for p in scope}

    repo = Repo(root)
    result = collect(root, repo, exts, skip_dirs, min_lines, scope, skip_files)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        render(result, root)

    errors = len(result["missing_doc"]) + len(result["stale_doc"]) + len(result["broken_link"])
    warnings = len(result["unmarked_doc"]) + len(result["orphan_doc"])
    if errors or (args.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
