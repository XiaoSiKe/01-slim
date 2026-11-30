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
PYTHON_MARKERS = ("pyproject.toml", "setup.py", "requirements.txt")
ARTIFACT_RULES = (
    ("Node", ("package.json",), ("node_modules", ".angular")),
    ("Rust", ("Cargo.toml",), ("target", ".xwin-cache")),
    ("Python", PYTHON_MARKERS,
     ("__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox", ".nox")),
    ("Maven", ("pom.xml",), ("target",)),
    ("Gradle", ("build.gradle", "build.gradle.kts"), ("build", ".gradle")),
    ("CMake", ("CMakeLists.txt",), ("build", "cmake-build-debug", "cmake-build-release")),
    ("Composer", ("composer.json",), ("vendor",)),
    ("Dart", ("pubspec.yaml",), ("build", ".dart_tool")),
    ("Swift", ("Package.swift",), (".build", ".swiftpm")),
)
MARKERS = {os.path.normcase(marker) for _, markers, _ in ARTIFACT_RULES for marker in markers} | {"pyvenv.cfg"}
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
    return {"bytes": 0, "files": 0, "entries": 0, "enumerated": False,
            "complete": False, "markers": set()}


def protected_path(path):
    # macOS resolves ordinary temporary paths beneath the OS /private directory.
    named_private = path.name.casefold() in PROTECTED and not (
        sys.platform == "darwin" and path == Path("/private"))
    return named_private or os.path.normcase(str(path)) in SYSTEM_PATHS


def scan(target, top=15, max_entries=100000, excludes=()):
    if top < 1 or max_entries < 1:
        raise ValueError("top and max_entries must be positive")
    target = Path(target).expanduser()
    if os.name == "nt" and target.drive and not target.is_absolute():
        raise ValueError("use an absolute Windows path, not a drive-relative path")
    requested = target.absolute()
    info = requested.lstat()
    if skip_kind(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError("target must be a local directory, not a link or placeholder")
    root = requested.resolve()
    if any(protected_path(p) for p in (root, *root.parents)):
        raise ValueError("target is inside a protected directory")
    device = info.st_dev
    dirs = {root: node()}
    stack, seen_dirs, seen_files = [root], set(), set()
    largest, skipped, skipped_samples, errors = [], Counter(), [], []
    visited = error_count = hardlinks = alias_bytes = 0
    limited = False

    def error(path, exc):
        nonlocal error_count
        error_count += 1
        if len(errors) < 20:
            errors.append({"path": str(path.relative_to(root)), "reason": type(exc).__name__})
        dirs[path if path in dirs else path.parent]["complete"] = False

    def skip(path, reason):
        skipped[reason] += 1
        dirs[path if path in dirs else path.parent]["complete"] = False
        if len(skipped_samples) < 20:
            skipped_samples.append({"path": path.relative_to(root).as_posix(), "reason": reason})

    while stack and not limited:
        current = stack.pop()
        data = dirs[current]
        try:
            fresh = current.lstat()
            reason = skip_kind(fresh)
            if reason or fresh.st_dev != device or not current.resolve().is_relative_to(root):
                skip(current, reason or "boundary")
                continue
            identity = (fresh.st_dev, fresh.st_ino)
            if fresh.st_ino and identity in seen_dirs:
                skip(current, "repeated_directory")
                continue
            seen_dirs.add(identity)
            data["complete"] = True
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
                        skip(path, "protected")
                        continue
                    if any(fnmatch.fnmatch(relative, pattern) or
                           fnmatch.fnmatch(path.name, pattern) for pattern in excludes):
                        skip(path, "excluded")
                        continue
                    try:
                        meta = entry.stat(follow_symlinks=False)
                        # Windows DirEntry.stat() can omit volume/file identity.
                        # A fresh lstat supplies it without following junctions.
                        if not meta.st_dev and not meta.st_ino:
                            meta = path.lstat()
                        reason = skip_kind(meta)
                        if reason:
                            skip(path, reason)
                        elif meta.st_dev != device or (stat.S_ISDIR(meta.st_mode) and os.path.ismount(path)):
                            skip(path, "filesystem_boundary")
                        elif stat.S_ISDIR(meta.st_mode):
                            dirs[path] = node()
                            stack.append(path)
                        elif stat.S_ISREG(meta.st_mode):
                            marker = os.path.normcase(path.name)
                            if marker in MARKERS:
                                data["markers"].add(marker)
                            data["bytes"] += meta.st_size
                            data["files"] += 1
                            identity = (meta.st_dev, meta.st_ino)
                            if meta.st_ino and identity in seen_files:
                                hardlinks += 1
                                alias_bytes += meta.st_size
                                continue
                            if meta.st_ino and meta.st_nlink > 1:
                                seen_files.add(identity)
                            heapq.heappush(largest, (meta.st_size, relative))
                            if len(largest) > top:
                                heapq.heappop(largest)
                        else:
                            skip(path, "special_file")
                    except OSError as exc:
                        error(path, exc)
                data["enumerated"] = not limited
                data["complete"] &= not limited
        except OSError as exc:
            error(current, exc)

    # Child totals go to parents once; ranking entries can overlap, so do not sum them.
    for path in sorted(dirs, key=lambda p: len(p.parts), reverse=True):
        if path != root:
            dirs[path.parent]["bytes"] += dirs[path]["bytes"]
            dirs[path.parent]["files"] += dirs[path]["files"]
            dirs[path.parent]["complete"] &= dirs[path]["complete"]

    def row(path):
        data = dirs[path]
        return {"path": path.relative_to(root).as_posix(),
                "logical_bytes": data["bytes"] if data["enumerated"] or data["entries"] else None,
                "files": data["files"], "size_complete": data["complete"]}

    def rank(item):
        return (-(item["logical_bytes"] or 0), item["path"])

    ranked = sorted((row(p) for p in dirs if p != root), key=rank)
    candidates = {}

    def add_candidate(path, project, kind, markers):
        if path in candidates:
            item = candidates[path]
            item["project_type"] += ", " + kind
            item["markers"] = sorted(set(item["markers"]).union(markers))
        else:
            candidates[path] = dict(row(path), project_type=kind, markers=markers,
                                    project_path=project.relative_to(root).as_posix(), requires_review=True)

    for project, data in dirs.items():
        for kind, markers, artifacts in ARTIFACT_RULES:
            matched = sorted(m for m in markers if os.path.normcase(m) in data["markers"])
            for name in artifacts if matched else ():
                path = project / name
                if path in dirs:
                    add_candidate(path, project, kind, matched)
    # Python emits bytecode caches alongside nested source packages. The nearest
    # project marker owns them; another project stops inherited ownership.
    for path in dirs:
        if os.path.normcase(path.name) != "__pycache__" or path in candidates:
            continue
        for parent in path.parents:
            if parent not in dirs:
                break
            if dirs[parent]["markers"]:
                markers = [m for m in PYTHON_MARKERS if os.path.normcase(m) in dirs[parent]["markers"]]
                if markers:
                    add_candidate(path, parent, "Python", markers)
                break
    # The outer dependency/build directory is the review unit, not each package
    # inside it. Never suggest separately deleting internals of an owned artifact.
    candidates = sorted((item for path, item in candidates.items()
                         if not any(parent in candidates for parent in path.parents)), key=rank)
    try:
        disk = dict(zip(("total", "used", "free"), shutil.disk_usage(root)))
    except OSError as exc:
        error(root, exc)
        disk = None
    return {
        "root": str(root), "disk_bytes": disk,
        "logical_bytes_counted": dirs[root]["bytes"] - alias_bytes,
        "files_counted": dirs[root]["files"] - hardlinks,
        "coverage": {"enumeration_complete": not limited and not error_count,
                     "all_entries_counted": dirs[root]["complete"],
                     "entry_limit_reached": limited, "entries_visited": visited,
                     "max_entries": max_entries, "excludes": list(excludes),
                     "note": "Incomplete sizes are lower bounds; null means unscanned. Directory sizes include hardlink paths; only root totals deduplicate. Rankings overlap; sizes are not reclaimable space."},
        "skipped": dict(skipped), "skipped_samples": skipped_samples,
        "hardlink_aliases_not_counted": hardlinks,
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
    try:
        report = scan(args.path, args.top, args.max_entries, args.exclude)
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}), file=sys.stderr)
        return 2
    # ASCII-safe JSON also represents Chinese and surrogate-escaped filenames
    # losslessly when piped through older Windows or non-UTF-8 terminals.
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
