#!/usr/bin/env python3
"""Run syntax and data checks for this repository, with focused targets."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
import tomllib
from pathlib import Path

TEXT_SUFFIXES = {".html", ".json", ".md", ".rules", ".txt", ".toml", ".yaml", ".yml"}
TEST_DIRECTORIES = {
    "epub": "tests",
    "codex-usage": "tests/codex_usage",
}


def repository_files(pattern: str) -> list[Path]:
    output = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", pattern]
    )
    return [Path(value.decode()) for value in output.split(b"\0") if value and Path(value.decode()).is_file()]


def documents(paths: list[Path]) -> None:
    for path in paths:
        if path.suffix.lower() not in TEXT_SUFFIXES or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        # i3 layout exports use JSON with full-line // comments.
        if path.suffix.lower() == ".json" and path.parts[:3] == ("profiles", "base", "i3"):
            text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//"))
        if any(line.startswith(("<<<<<<< ", ">>>>>>> ")) or line == "=======" for line in text.splitlines()):
            raise ValueError(f"{path}: unresolved merge marker")
        if path.suffix.lower() == ".json":
            json.loads(text)
        elif path.suffix.lower() == ".toml":
            tomllib.loads(text)
        elif path.suffix.lower() == ".rules":
            ast.parse(text, filename=str(path))


def run(target: str) -> None:
    if target == "codex-usage-app":
        subprocess.run(["bash", "scripts/build-codex-usage.sh"], check=True)
    elif target == "codex-usage-app-smoke":
        subprocess.run(["artifacts/codex-usage/Codex Usage.app/Contents/MacOS/CodexUsage",
                        "--smoke-test"], check=True, timeout=60)
    elif target == "tests":
        for name in TEST_DIRECTORIES:
            run(name)
    elif target in TEST_DIRECTORIES:
        subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", TEST_DIRECTORIES[target], "-v"],
            check=True,
        )
    elif target == "documents":
        documents(repository_files("*"))
    elif target == "python":
        for path in repository_files("*.py"):
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    elif target == "shell":
        for path in repository_files("*.sh"):
            subprocess.run(["bash", "-n", str(path)], check=True)
    else:
        path = Path(target)
        if not path.is_file() or path.is_absolute() or ".." in path.parts:
            raise ValueError(f"Unknown check target or unsafe path: {target}")
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        elif path.suffix == ".sh":
            subprocess.run(["bash", "-n", str(path)], check=True)
        else:
            documents([path])


def main() -> int:
    targets = sys.argv[1:] or ["documents", "python", "shell", "tests"]
    subprocess.run(["git", "diff", "--check"], check=True)
    for target in targets:
        run(target)
    print(f"Passed repository checks: {', '.join(targets)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, UnicodeError, ValueError, SyntaxError, json.JSONDecodeError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1)
