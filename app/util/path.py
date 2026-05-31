import os
from pathlib import Path

from app.person_pc import MePC
from app.util import dat2pic

if not os.path.exists('./data/'):
    os.mkdir('./data/')
if not os.path.exists('./data/image'):
    os.mkdir('./data/image')


def get_abs_path(path):
    # return os.path.join(os.getcwd(), 'app/data/icons/404.png')
    if path:
        base_path = os.getcwd() + "/data/image"
        output_path = dat2pic.decode_dat(os.path.join(MePC().wx_dir, path), base_path)  # './data/image')
        return output_path if output_path else ':/icons/icons/404.png'
    else:
        return ':/icons/icons/404.png'


def _macos_wechat_paths():
    home = Path.home()
    container_root = home / 'Library' / 'Containers'
    containers = sorted(container_root.glob('com.tencent.xinWeChat*'))
    containers.extend(
        [
            container_root / 'com.tencent.xinWeChat',
            container_root / 'com.tencent.xinWeChatAppStore',
        ]
    )

    roots = []
    for container in containers:
        roots.extend(
            [
                container / 'Data' / 'Documents' / 'xwechat_files',
                container / 'Data' / 'Library' / 'Application Support' / 'com.tencent.xinWeChat',
            ]
        )

    account_dirs = []
    for root in roots:
        if not root.exists():
            continue
        account_dirs.extend(path.parent for path in root.glob('*/db_storage') if path.is_dir())
        account_dirs.extend(path.parent for path in root.glob('*/*/Message') if path.is_dir())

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
    if unique_dirs:
        return str(sorted(unique_dirs, key=lambda p: p.stat().st_mtime, reverse=True)[0])

    existing_roots = [root for root in roots if root.exists()]
    if existing_roots:
        return str(sorted(existing_roots, key=lambda p: p.stat().st_mtime, reverse=True)[0])
    return str(container_root / 'com.tencent.xinWeChat' / 'Data' / 'Documents')


def wx_path():
    return _macos_wechat_paths()
