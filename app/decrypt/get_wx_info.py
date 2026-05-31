# -*- coding: utf-8 -*-#
"""macOS WeChat metadata discovery.

This module intentionally contains only the code needed by the Apple Silicon/macOS
runtime. WeChat for macOS 4.1.x stores account data under the sandbox container
and uses per-database keys, so this project discovers process/account metadata
and lets the UI import keys separately instead of carrying platform-specific
memory-offset code that cannot run on macOS.
"""
import os
import plistlib
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Union

import psutil

from app.log import log

IS_MACOS = sys.platform == "darwin"

MACOS_WECHAT_BUNDLE_IDS = (
    "com.tencent.xinWeChat",
    "com.tencent.xinWeChatAppStore",
)

MACOS_WECHAT_PROCESS_NAMES = {
    "WeChat",
    "WeChatAppEx",
    "WeChat Helper",
    "WeChatApp",
    "微信",
}


def _version_from_macos_app(exe_path: Optional[str]) -> str:
    """Return CFBundleShortVersionString/CFBundleVersion for WeChat.app."""
    candidate_paths = []
    if exe_path:
        path = Path(exe_path).resolve()
        for parent in [path, *path.parents]:
            if parent.suffix == ".app":
                candidate_paths.append(parent / "Contents" / "Info.plist")
                break
    candidate_paths.extend(
        Path(app_path) / "Contents" / "Info.plist"
        for app_path in (
            "/Applications/WeChat.app",
            "/Applications/微信.app",
        )
    )

    for plist_path in candidate_paths:
        try:
            with plist_path.open("rb") as f:
                info = plistlib.load(f)
            short_version = info.get("CFBundleShortVersionString") or info.get("CFBundleVersion")
            build = info.get("CFBundleVersion")
            if short_version and build and str(short_version) != str(build):
                return f"{short_version} ({build})"
            if short_version:
                return str(short_version)
        except Exception:
            continue
    return "Unknown"


def _macos_container_roots() -> List[Path]:
    home = Path.home()
    roots: List[Path] = []
    for bundle_id in MACOS_WECHAT_BUNDLE_IDS:
        roots.append(home / "Library" / "Containers" / bundle_id)
    roots.extend(sorted((home / "Library" / "Containers").glob("com.tencent.xinWeChat*")))

    unique_roots = []
    seen = set()
    for root in roots:
        try:
            resolved = root.expanduser().resolve()
        except Exception:
            resolved = root.expanduser()
        if resolved not in seen:
            seen.add(resolved)
            unique_roots.append(resolved)
    return unique_roots


def _macos_xwechat_roots() -> List[Path]:
    candidates: List[Path] = []
    for container in _macos_container_roots():
        candidates.extend(
            [
                container / "Data" / "Documents" / "xwechat_files",
                container / "Data" / "Library" / "Application Support" / "com.tencent.xinWeChat",
            ]
        )
    existing = [path for path in candidates if path.exists()]
    return sorted(set(existing), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)


def _looks_like_wxid(name: str) -> bool:
    return bool(re.match(r"^(wxid_|gh_|[a-zA-Z0-9_-]+_)[a-zA-Z0-9_-]*$", name))


def find_macos_account_dirs() -> List[Path]:
    """Return candidate WeChat account directories, newest first."""
    account_dirs: List[Path] = []
    for root in _macos_xwechat_roots():
        # WeChat 4.x: .../Data/Documents/xwechat_files/<account>/db_storage/...
        account_dirs.extend(path.parent for path in root.glob("*/db_storage") if path.is_dir())
        # Older macOS WeChat layouts kept for imported backups.
        account_dirs.extend(path.parent for path in root.glob("*/*/Message") if path.is_dir())
        if root.is_dir():
            account_dirs.extend(child for child in root.iterdir() if child.is_dir() and _looks_like_wxid(child.name))

    unique_dirs = []
    seen = set()
    for directory in account_dirs:
        try:
            resolved = directory.resolve()
        except Exception:
            resolved = directory
        if resolved not in seen:
            seen.add(resolved)
            unique_dirs.append(resolved)
    return sorted(unique_dirs, key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)


def get_macos_default_data_root() -> str:
    """Return the best macOS WeChat data root for QFileDialog defaults."""
    account_dirs = find_macos_account_dirs()
    if account_dirs:
        return str(account_dirs[0])
    roots = _macos_xwechat_roots()
    if roots:
        return str(roots[0])
    return str(Path.home() / "Library" / "Containers" / "com.tencent.xinWeChat" / "Data" / "Documents")


def _find_macos_wechat_processes() -> List[psutil.Process]:
    processes: List[psutil.Process] = []
    for process in psutil.process_iter(["name", "exe", "pid", "cmdline"]):
        try:
            name = process.info.get("name") or process.name()
            exe = process.info.get("exe") or ""
            cmdline = " ".join(process.info.get("cmdline") or [])
            if (
                name in MACOS_WECHAT_PROCESS_NAMES
                or "/WeChat.app/" in exe
                or "/WeChat.app/" in cmdline
                or "/微信.app/" in exe
                or "/微信.app/" in cmdline
            ):
                processes.append(process)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return processes


@log
def read_info(version_list=None, is_logging: bool = False) -> Union[str, List[Dict[str, str]]]:
    """Return macOS WeChat metadata used by the decrypt UI."""
    if not IS_MACOS:
        return "[-] This build only supports macOS"

    wechat_processes = _find_macos_wechat_processes()
    if not wechat_processes:
        error = "[-] WeChat No Run"
        if is_logging:
            print(error)
        return error

    account_dirs = find_macos_account_dirs()
    fallback_dir = Path(get_macos_default_data_root())
    result: List[Dict[str, str]] = []
    for process in wechat_processes[:1]:
        try:
            exe = process.exe()
        except Exception:
            exe = None
        account_dir = account_dirs[0] if account_dirs else fallback_dir
        result.append(
            {
                "pid": process.pid,
                "version": _version_from_macos_app(exe),
                "account": "None",
                "mobile": "None",
                "name": "None",
                "mail": "None",
                "wxid": account_dir.name if account_dir and account_dir.name else "None",
                "filePath": str(account_dir),
                "key": os.environ.get("WECHATMSG_KEY", "None"),
                "platform": "macOS",
                "key_note": "macOS WeChat 4.1.x uses per-database keys; import keys.json or set WECHATMSG_KEY.",
            }
        )

    if is_logging:
        print("=" * 32)
        for i, rlt in enumerate(result):
            for k, v in rlt.items():
                print(f"[+] {k:>8}: {v}")
            print(end="-" * 32 + "\n" if i != len(result) - 1 else "")
        print("=" * 32)
    return result


@log
def get_info(version_list=None):
    return read_info(version_list, True)


if __name__ == "__main__":
    read_info({}, True)
