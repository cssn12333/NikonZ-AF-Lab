"""Verify the fixed Z5II CC0 corpus offline. Fetch missing files only by opt-in."""

from __future__ import annotations

import argparse
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
import os
from pathlib import Path
import re
from stat import S_ISREG
import sys
from tempfile import NamedTemporaryFile
from time import monotonic

from .z5 import load_cases
from .z5_source import IDS

HOST = "raw.pixls.us"
MAX_BYTES = 64 * 1024 * 1024
SOCKET_TIMEOUT = 30
TRANSFER_TIMEOUT = 180


def checked_path(case: dict) -> str:
    """Pin the complete request path independently of the fixture's URL."""
    i = case["id"]
    if type(i) is not int or i not in IDS:
        raise ValueError("未知的样本编号")
    ratio = "1%3A1" if i in (7735, 7740, 7744) else "16%3A9" if i in (7736, 7741) else "3%3A2"
    path = f"/getfile.php/{i}/nice/Nikon%20-%20Z5_2%20-%208bit%20compressed%20%28{ratio}%29.NEF"
    if case["url"] != f"https://{HOST}{path}":
        raise ValueError(f"{i} 的地址与固定清单不符")
    if not re.fullmatch("[0-9a-f]{64}", case["archive_nef_sha256"]):
        raise ValueError(f"{i} 缺少有效的 SHA-256")
    return path


def verify_stream(source, expected, *, dest=None, deadline=None):
    digest = sha256()
    size = 0
    while True:
        chunk = source.read1(min(256 * 1024, MAX_BYTES + 1 - size))
        if deadline is not None and monotonic() > deadline:
            raise TimeoutError("下载超时")
        if not chunk:
            break
        size += len(chunk)
        if size > MAX_BYTES:
            raise ValueError("文件超过体积上限")
        digest.update(chunk)
        if dest is not None:
            dest.write(chunk)
    if digest.hexdigest() != expected:
        raise ValueError("SHA-256 不匹配")
    return size


def check_one(target: Path, case: dict, *, fetch: bool) -> int:
    path = checked_path(case)
    expected = case["archive_nef_sha256"]
    try:
        entry = target.lstat()
    except FileNotFoundError:
        if not fetch:
            raise ValueError("缺少文件，离线模式未下载") from None
    else:
        if not S_ISREG(entry.st_mode):
            raise ValueError("目标不是普通文件")
        with target.open("rb") as source:
            return verify_stream(source, expected)

    # HTTPSConnection never follows Location. Even a same-host redirect fails.
    target.parent.mkdir(parents=True, exist_ok=True)
    deadline = monotonic() + TRANSFER_TIMEOUT
    client = HTTPSConnection(HOST, timeout=SOCKET_TIMEOUT)
    temp = None
    try:
        client.request("GET", path, headers={"User-Agent": "AF-Lab-Z5II/1.0"})
        with client.getresponse() as response:
            if response.status != 200:
                raise ValueError(f"HTTP {response.status}，只接受直接返回的 200")
            length = response.getheader("Content-Length")
            if length is not None and not 0 < int(length) <= MAX_BYTES:
                raise ValueError("Content-Length 超出允许范围")
            with NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False) as staged:
                temp = Path(staged.name)
                size = verify_stream(response, expected, dest=staged, deadline=deadline)
                if length is not None and size != int(length):
                    raise ValueError("下载长度与声明不符")
        # Atomic publish without replacing a file created during the download.
        if os.name == "nt":
            os.rename(temp, target)
        else:
            os.link(temp, target)
        return size
    finally:
        client.close()
        if temp is not None:
            temp.unlink(missing_ok=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="逐张核验 Z5II 样本 SHA-256。默认离线，已有文件只读。",
                                     allow_abbrev=False)
    parser.add_argument("--out", type=Path, required=True, help="存放 7735.NEF 等 11 张原片的目录")
    parser.add_argument("--fetch", action="store_true",
                        help="允许从 raw.pixls.us 补齐缺失文件，每张最多 64 MiB，拒绝重定向")
    args = parser.parse_args(argv)
    try:
        cases = load_cases()
        for case in cases:
            checked_path(case)  # Reject an unexpected entry before any network I/O.
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.error(str(exc))

    passed = total = 0
    for case in cases:
        target = args.out / f"{case['id']}.NEF"
        try:
            size = check_one(target, case, fetch=args.fetch)
        except (OSError, ValueError, HTTPException) as exc:
            print(f"{target.name}  失败  {exc}", file=sys.stderr)
            continue
        print(f"{target.name}  SHA-256 OK  {size} 字节", flush=True)
        total += size
        passed += 1
    print(f"通过 {passed}/{len(cases)}，共 {total} 字节")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
