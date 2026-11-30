#!/usr/bin/env python3
"""Bounded, metadata-only inventory. Never deletes, moves, or reads file contents."""

from __future__ import annotations

import argparse
from collections import Counter
import fnmatch
import heapq
import json
import os
from pathlib import Path
import shutil
import stat
import sys

# Adapted from Kondo's project markers and artifact directory tables (MIT).
# Copyright (c) 2020 Trent Billington. Full notice: ../references/upstream.md
# Deliberately only hints: these names never authorize deletion.
ARTIFACT_RULES = (
    ("Node", ("package.json",), ("node_modules", ".angular")),
    ("Rust", ("Cargo.toml",), ("target", ".xwin-cache")),
    ("Python", ("pyproject.toml", "setup.py", "requirements.txt"),
     ("__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox", ".nox")),
    ("Maven", ("pom.xml",), ("target",)),
    ("Gradle", ("build.gradle", "build.gradle.kts"), ("build", ".gradle")),
    ("CMake", ("CMakeLists.txt",), ("build", "cmake-build-debug", "cmake-build-release")),
    ("Composer", ("composer.json",), ("vendor",)),
    ("Dart", ("pubspec.yaml",), ("build", ".dart_tool")),
    ("Swift", ("Package.swift",), (".build", ".swiftpm")),
)
MARKERS = {marker for _, markers, _ in ARTIFACT_RULES for marker in markers}
PROTECTED = {".git", ".hg", ".svn", ".ssh", ".gnupg", ".aws", ".azure", ".kube", "private", ".private"}
SYSTEM_PATHS = {"/proc", "/sys", "/dev", "/run", "/System"}
if os.name == "nt":
    SYSTEM_PATHS = {os.path.normcase(os.path.abspath(p)) for p in (
        os.environ.get("SystemRoot"), os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramData"),
    ) if p}


def skip_kind(info):
    if stat.S_ISLNK(info.st_mode):
        return "link"
    attrs = getattr(info, "st_file_attributes", 0)
    if attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return "reparse_point"
    if attrs & stat.FILE_ATTRIBUTE_OFFLINE:
        return "offline"
    # macOS SDK sys/stat.h defines SF_DATALESS; Python exposes it from 3.13.
    if getattr(info, "st_flags", 0) & getattr(stat, "SF_DATALESS", 0x40000000):
        return "dataless"
    return None


def node():
    return {"bytes": 0, "files": 0, "entries": 0, "enumerated": False, "markers": set()}


def protected_path(path):
    # macOS resolves ordinary temporary paths beneath the OS /private directory.
    named_private = path.name.casefold() in PROTECTED and not (
        sys.platform == "darwin" and path == Path("/private"))
    return named_private or os.path.normcase(str(path)) in SYSTEM_PATHS


def scan(target, top=15, max_entries=100000, excludes=()):
    if top < 1 or max_entries < 1:
        raise ValueError("top and max_entries must be positive")
    requested = Path(target).expanduser().absolute()
    info = requested.lstat()
    if skip_kind(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError("target must be a local directory, not a link or placeholder")
    root = requested.resolve()
    if any(protected_path(p) for p in (root, *root.parents)):
        raise ValueError("target is inside a protected directory")
    device = info.st_dev
    dirs = {root: node()}
    stack, seen_dirs, seen_files = [root], set(), set()
    largest, skipped, errors = [], Counter(), []
    visited = error_count = hardlinks = 0
    limited = False

    def error(path, exc):
        nonlocal error_count
        error_count += 1
        if len(errors) < 20:
            errors.append({"path": str(path.relative_to(root)), "reason": type(exc).__name__})

    while stack and not limited:
        current = stack.pop()
        data = dirs[current]
        try:
            fresh = current.lstat()
            reason = skip_kind(fresh)
            if reason or fresh.st_dev != device or not current.resolve().is_relative_to(root):
                skipped[reason or "boundary"] += 1
                continue
            identity = (fresh.st_dev, fresh.st_ino)
            if fresh.st_ino and identity in seen_dirs:
                skipped["repeated_directory"] += 1
                continue
            seen_dirs.add(identity)
            with os.scandir(current) as entries:
                for entry in entries:
                    if visited >= max_entries:
                        limited = True
                        break
                    visited += 1
                    data["entries"] += 1
                    path = Path(entry.path)
                    relative = path.relative_to(root).as_posix()
                    if protected_path(path):
                        skipped["protected"] += 1
                        continue
                    if any(fnmatch.fnmatchcase(relative, pattern) or
                           fnmatch.fnmatchcase(path.name, pattern) for pattern in excludes):
                        skipped["excluded"] += 1
                        continue
                    try:
                        meta = entry.stat(follow_symlinks=False)
                        reason = skip_kind(meta)
                        if reason:
                            skipped[reason] += 1
                        elif meta.st_dev != device or (stat.S_ISDIR(meta.st_mode) and os.path.ismount(path)):
                            skipped["filesystem_boundary"] += 1
                        elif stat.S_ISDIR(meta.st_mode):
                            dirs[path] = node()
                            stack.append(path)
                        elif stat.S_ISREG(meta.st_mode):
                            if path.name in MARKERS:
                                data["markers"].add(path.name)
                            identity = (meta.st_dev, meta.st_ino)
                            if meta.st_ino and identity in seen_files:
                                hardlinks += 1
                                continue
                            if meta.st_ino and meta.st_nlink > 1:
                                seen_files.add(identity)
                            data["bytes"] += meta.st_size
                            data["files"] += 1
                            heapq.heappush(largest, (meta.st_size, relative))
                            if len(largest) > top:
                                heapq.heappop(largest)
                        else:
                            skipped["special_file"] += 1
                    except OSError as exc:
                        error(path, exc)
                data["enumerated"] = not limited
        except OSError as exc:
            error(current, exc)

    # Child totals go to parents once; ranking entries can overlap, so do not sum them.
    for path in sorted(dirs, key=lambda p: len(p.parts), reverse=True):
        if path != root:
            dirs[path.parent]["bytes"] += dirs[path]["bytes"]
            dirs[path.parent]["files"] += dirs[path]["files"]
    rows = [{"path": p.relative_to(root).as_posix(), "logical_bytes": d["bytes"], "files": d["files"]}
            for p, d in dirs.items() if p != root]
    ranked = sorted(rows, key=lambda r: (-r["logical_bytes"], r["path"]))
    candidates = []
    for project, data in dirs.items():
        for kind, markers, artifacts in ARTIFACT_RULES:
            matched = sorted(data["markers"].intersection(markers))
            for name in artifacts if matched else ():
                path = project / name
                if path in dirs:
                    candidates.append({"path": path.relative_to(root).as_posix(),
                                       "project_type": kind, "markers": matched,
                                       "logical_bytes": dirs[path]["bytes"], "requires_review": True})
    candidates.sort(key=lambda r: (-r["logical_bytes"], r["path"]))
    try:
        disk = dict(zip(("total", "used", "free"), shutil.disk_usage(root)))
    except OSError as exc:
        error(root, exc)
        disk = None
    return {
        "root": str(root), "disk_bytes": disk,
        "logical_bytes_counted": dirs[root]["bytes"], "files_counted": dirs[root]["files"],
        "coverage": {"enumeration_complete": not limited and not error_count,
                     "entry_limit_reached": limited, "entries_visited": visited,
                     "max_entries": max_entries, "excludes": list(excludes),
                     "note": "Filtered metadata inventory; logical sizes are not reclaimable space. Rankings overlap."},
        "skipped": dict(skipped), "hardlink_aliases_not_counted": hardlinks,
        "error_count": error_count, "errors": errors,
        "top_directories": ranked[:top],
        "top_level_directories": [r for r in ranked if len(Path(r["path"]).parts) == 1][:top],
        "largest_files": [{"path": p, "logical_bytes": size} for size, p in sorted(largest, reverse=True)],
        "artifact_candidates_total": len(candidates), "artifact_candidates": candidates[:top],
        "empty_directories": sorted(p.relative_to(root).as_posix() for p, d in dirs.items()
                                    if p != root and d["enumerated"] and d["entries"] == 0)[:top],
    }


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="explicit local directory or absolute volume root")
    parser.add_argument("--top", type=positive, default=15)
    parser.add_argument("--max-entries", type=positive, default=100000)
    parser.add_argument("--exclude", action="append", default=[], help="relative path glob or basename, repeatable")
    args = parser.parse_args()
    if os.name == "nt" and Path(args.path).drive and not Path(args.path).is_absolute():
        parser.error("use an absolute Windows path, not a drive-relative path")
    try:
        report = scan(args.path, args.top, args.max_entries, args.exclude)
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
