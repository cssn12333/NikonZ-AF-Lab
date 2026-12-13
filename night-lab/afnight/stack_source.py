"""Read two fixed public optical research archives without executing or extracting them."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
from zipfile import ZipFile

import numpy as np
from PIL import Image
from scipy.io import loadmat


PLAN_HASH = "ed4ee100ed3c30692c65027885a1bd7c55bf19debe0c674b8766c98dfc99dbca"
BATH = ("USAF_SD", "USAF_HD")
DEV = ("sony01", "sony02")
HELD = ("sony03", "sony04")
STAGES = tuple(range(1134, 2085, 50))
REFERENCE = (1784, 1884)
SOURCES = {
    "USAF.zip": (
        "https://researchdata.bath.ac.uk/1063/1/USAF.zip", 76165721,
        "5b326c44144075c48e165566602ef2e12f8c8ae1f1df467f9b0ff2f9dfb7991c"),
    "sony.zip": (
        "https://drive.google.com/uc?export=download&id=1z-xx73AplBwLAo7vpOrJgP1WNcdiOPoD",
        17846633, "7537ae59400a6116cdc84a914d7cb70f037a4fb692346fc59ae50d145d179910"),
}


class _PublicDrive(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urlsplit(req.full_url), urlsplit(newurl)
        if (old.hostname == "drive.google.com" and new.netloc == "drive.usercontent.google.com"
                and new.scheme == "https"):
            return super().redirect_request(req, fp, code, msg, headers, newurl)
        return None


def archive(path: Path, fetch=False):
    url, limit, sha = SOURCES[path.name]
    exists = path.is_file()
    if exists:
        with path.open("rb") as source:
            data = source.read(limit+1)
    elif fetch:
        with build_opener(_PublicDrive()).open(url, timeout=120) as source:
            data = source.read(limit+1)
    else:
        raise FileNotFoundError(f"缺少 {path.name}。可用 --fetch 只补取两个公开研究包中缺少的文件。")
    if len(data) != limit or hashlib.sha256(data).hexdigest() != sha:
        raise ValueError(f"{path.name} 的大小或 SHA-256 不一致。请核对来源，程序不会解包或覆盖。")
    if not exists:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(data)
    return ZipFile(io.BytesIO(data))


@dataclass(frozen=True)
class Series:
    scene: str
    split: str
    unit: str
    labels: tuple
    skipped: tuple


def series(z, scene):
    if scene in BATH:
        return Series(scene, "chart", "z_steps", STAGES, ())
    if scene not in (*DEV, *HELD):
        raise ValueError(f"未知场景 {scene}")
    values = loadmat(io.BytesIO(z.read(scene+"/focus.mat")), variable_names=["u"])["u"].ravel()
    valid = np.isfinite(values)
    skip = tuple(int(i+1) for i in np.flatnonzero(~valid))
    expected = 50 if scene in DEV else 100
    if (len(values) != expected or skip != (() if scene in DEV else (100,)) or
            not np.all(np.diff(values[valid]) < 0)):
        raise ValueError(f"{scene} 的焦位标签或顺序与记录不符")
    return Series(scene, "development" if scene in DEV else "holdout", "m",
                  tuple(map(float, values[valid])), skip)


def gray(z, item, index):
    if item.scene in BATH:
        tag = item.scene[-2:]
        src = f"11/{item.labels[index]}_{tag}.jpeg"
        dims = (3280, 2464) if tag == "HD" else (832, 624)
    else:
        src = f"{item.scene}/image{index+1}.jpg"  # Only the final labels can be absent.
        dims = (640, 480)
    with Image.open(io.BytesIO(z.read(src))) as image:
        if image.format != "JPEG" or image.size != dims:
            raise ValueError(f"{src} 图像规格有误")
        if item.scene in BATH:
            comment = image.getexif().get_ifd(0x8769)[37510]
            pos = json.loads(comment)["instrument"]["state"]["stage"]["position"]
            if pos["z"] != item.labels[index]:
                raise ValueError(f"{src} 与照片中 z 标签不符")
        return np.asarray(image.convert("L"))


def sources(split):
    if split not in ("all", "development", "holdout"):
        raise ValueError("场景选择错误")
    if split != "holdout":
        yield "USAF.zip", BATH
    yield "sony.zip", {"all": DEV+HELD, "development": DEV, "holdout": HELD}[split]
