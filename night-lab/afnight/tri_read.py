"""Locate and score three independently printed depth cards on a gray frame.

No file I/O, metadata, reference artwork, simulated positions or distance labels
are used. A score describes the photographed print. It is not a focus distance.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

try:
    import cv2
except ModuleNotFoundError:
    deps = Path(__file__).resolve().parents[2] / "private/night/geometry/deps"
    if not deps.is_dir():
        raise
    sys.path.insert(0, str(deps))
    import cv2


# A 2 sample/mm reference grid, with enough padding to check the outer whites.
_BOX = np.float32([[12, 12], [172, 12], [172, 172], [12, 172]])


def _patch(gray, corners):
    transform = cv2.getPerspectiveTransform(corners, _BOX)
    return cv2.warpPerspective(gray, transform, (185, 185))


def _edges(patch):
    return np.stack([np.rot90(patch, k)[:28, 28:157] for k in range(4)]).astype(np.float32)


def _refine(gray, corners):
    """Find the midline of each printed bar, including inner-contour proposals."""
    profiles = np.median(_edges(_patch(gray, corners)), axis=2)
    centers = []
    for row in profiles:
        # Maximize contrast against both flanks, even when a black plateau
        # has multiple minima. Compute a weighted center over that trough.
        search = np.arange(6, 21)
        dip = np.minimum(row[search-6], row[search+6]) - row[search]
        dark = int(search[dip.argmax()])
        if dip.max() < 17:
            return None
        j = np.arange(dark-6, dark+7)
        depth = np.maximum(0, min(row[j[0]], row[j[-1]]) - row[j])
        if not 3 <= (depth > depth.max() * .5).sum() <= 11:
            return None
        centers.append(float(np.average(j, weights=depth)) - 12)
    top, right, bottom, left = centers
    # 77 mm between the bar midlines, 1.5 mm from the midline to the outside.
    dw = (160-left-right) * 1.5 / 77
    dh = (160-top-bottom) * 1.5 / 77
    x0, x1 = left-dw, 160-right+dw
    y0, y1 = top-dh, 160-bottom+dh
    uv = np.float32([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]) + 12
    return cv2.perspectiveTransform(uv[None], cv2.getPerspectiveTransform(_BOX, corners))[0]


def _candidate(gray, box):
    corners = _refine(gray, box)
    if corners is None:
        return None
    side = float(np.linalg.norm(np.roll(corners, -1, axis=0)-corners, axis=1).mean())
    if not 92 <= side <= 760:
        return None
    center = corners.mean(axis=0)
    guard = center + 1.075*(corners-center)
    if (guard < 0).any() or (guard >= [gray.shape[1]-1, gray.shape[0]-1]).any():
        return None
    p = _patch(gray, corners)
    e = _edges(p)
    outside = np.median(e[:, 6:10], axis=1)
    inside = np.median(e[:, 22:26], axis=1)
    black = np.median(e[:, 14:17], axis=1)
    span = np.minimum(outside, inside) - black
    contrast = float(np.median(span))
    if contrast < 24 or np.min(np.percentile(span, 20, axis=1)) < max(14, .36*contrast):
        return None
    # The gap between the frame and texture must actually be blank. Random
    # backgrounds with a dark rectangle can pass the bar-contrast test alone.
    gap = e[:, 22:26]
    mad = np.median(abs(gap - np.median(gap, axis=(1, 2))[:, None, None]), axis=(1, 2))
    if mad.max() > .15*contrast:
        return None
    # As the black bars dissolve, normalizing by their vanishing contrast
    # can otherwise make additional blur raise the reported score.
    edge = float(np.median(e[:, [11, 19]]) - np.median(black)) / contrast
    if edge < .38:
        return None
    content = p[35:150, 35:150].astype(np.float32)
    smooth = cv2.GaussianBlur(content, (0, 0), 2)
    if smooth.std() < max(4, .065*contrast):
        return None
    return dict(box=corners, x=float(center[0]), y=float(center[1]), side=side,
                frame_contrast=contrast, white=float(np.median(inside)), edge=edge, smooth=smooth)


def _boxes(gray):
    # Keep proposals inexpensive at 24 MP. Measurements use original pixels.
    h, w = gray.shape
    if h*w > 6_000_000:
        reduced = cv2.resize(gray, ((w+1)//2, (h+1)//2), interpolation=cv2.INTER_AREA)
    else:
        reduced = gray
    scale = np.float32([w/reduced.shape[1], h/reduced.shape[0]])
    blurred = cv2.GaussianBlur(reduced, (5, 5), .85)
    binary = cv2.adaptiveThreshold(blurred, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                                   cv2.THRESH_BINARY_INV, 41, 9)
    # Tiny noise components needlessly inflate findContours on busy scenes.
    if cv2.countNonZero(binary) > .40*binary.size:
        raise ValueError("图像背景过杂或噪声过重。")
    contours = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]
    count = 0
    for c in contours:
        x, y, rw, rh = cv2.boundingRect(c)
        if min(rw, rh)*scale[0] < 76 or max(rw, rh)*scale[0] > 1000:
            continue
        rect = cv2.minAreaRect(c)
        a, b = rect[1]
        if min(a, b) < 1 or max(a, b) > 1.18*min(a, b):
            continue
        if cv2.contourArea(c) < .80*a*b:
            continue
        pts = (cv2.boxPoints(rect) + .5)*scale - .5
        s = pts.sum(axis=1)
        d = pts[:, 0] - pts[:, 1]
        box = pts[[s.argmin(), d.argmax(), s.argmax(), d.argmin()]]
        dx, dy = box[1]-box[0]
        if dx < 75 or abs(dy) > .36*dx:
            continue
        count += 1
        if count > 384:
            raise ValueError("候选方框过多，请去掉背景干扰。")
        yield box


def _locate(gray):
    found = []
    for box in _boxes(gray):
        card = _candidate(gray, box)
        if card is None:
            continue
        for i, other in enumerate(found):
            if np.hypot(card["x"]-other["x"], card["y"]-other["y"]) < .10*card["side"]:
                if card["frame_contrast"] > other["frame_contrast"]:
                    found[i] = card
                break
        else:
            found.append(card)
    if len(found) != 3:
        raise ValueError(f"有效纸卡候选为 {len(found)}，需恰好三张。")
    found.sort(key=lambda card: card["x"])
    sizes = [card["side"] for card in found]
    if max(sizes) > 1.68*min(sizes) or np.ptp([c["y"] for c in found]) > .50*np.median(sizes):
        raise ValueError("三张纸卡的尺寸比例或高度差超限。")
    for a, b in zip(found, found[1:]):
        if cv2.intersectConvexConvex(a["box"], b["box"])[0] > 0:
            raise ValueError("纸卡相互遮挡。")
    # Compare prints to each other, without looking up the generator's texture.
    for card in found:
        corr = []
        for other in found:
            if other is not card:
                cc = cv2.matchTemplate(other["smooth"], card["smooth"][5:-5, 5:-5],
                                       cv2.TM_CCOEFF_NORMED)
                corr.append(float(cc.max()))
        card["match"] = min(corr)
        if card["match"] < .55:
            raise ValueError("候选纸卡的内部图案不一致。")
    return found


def _score(gray, card):
    """Native pixel Sobel energy. Normalize exposure by the frame, not the chart."""
    corners = card["box"]
    x, y, w, h = cv2.boundingRect(corners)
    patch = gray[y:y+h, x:x+w]
    center = corners.mean(axis=0)
    mask = np.zeros_like(patch)
    # White gap from r=.8 to .925 of the outer frame. Use the middle for noise.
    for ratio, value in ((.89, 2), (.84, 0), (.70, 1)):
        pts = np.rint(center + ratio*(corners-center) - [x, y]).astype(np.int32)
        cv2.fillConvexPoly(mask, pts, value)
    roi = mask == 1
    lap = cv2.Laplacian(patch, cv2.CV_32F, ksize=1)
    diff = lap[mask == 2]
    noise = float(np.median(np.abs(diff - np.median(diff)))) / (20**.5*.67449)
    gx = cv2.Sobel(patch, cv2.CV_32F, 1, 0, ksize=3, scale=.125)
    gy = cv2.Sobel(patch, cv2.CV_32F, 0, 1, ksize=3, scale=.125)
    signal = float((gx[roi]**2+gy[roi]**2).mean(dtype=np.float64))
    span = card["frame_contrast"]
    gradient = (signal-.375*noise**2)/span**2
    laplacian = max(0., (float((lap[roi]**2).mean(dtype=np.float64))-20*noise**2)/span**2)
    interior = patch[roi]
    contrast = float(np.ptp(np.percentile(interior, [5, 95])))
    rms = float(interior.std())
    if gradient <= 0 or contrast < 12 or rms < max(4, 1.6*noise):
        raise ValueError("纹理信号不足，无法测量。")
    flags = []
    if card["edge"] < .62:
        flags.append("weak_frame")
    if card["white"] >= 253 or card["white"]-span <= 2:
        flags.append("clipping_risk")
    if span < 65 or card["white"] < 140:
        flags.append("low_contrast")
    if noise > .05*span or signal < 2*noise**2:
        flags.append("noise")
    if rms < .19*span:
        flags.append("weak_texture")
    if card["match"] < .75:
        flags.append("weak_match")
    if card["side"] < 120:
        flags.append("undersampled")
    result = {key: card[key] for key in ("x", "y", "side", "frame_contrast", "white", "edge", "match")}
    result.update(score=gradient*card["side"]/80, gradient=gradient, laplacian=laplacian,
                  contrast=contrast, texture_rms=rms, noise=noise, flags=flags)
    return result


def measure(gray: np.ndarray) -> list[dict]:
    """Return exactly three measurements in left-to-right order, or raise ValueError.

    Input is a single uint8 luminance image in display orientation. Compare scores
    against manual-focus references obtained individually at the same settings.
    """
    if (not isinstance(gray, np.ndarray) or gray.ndim != 2 or gray.dtype != np.uint8
            or min(gray.shape) < 96):
        raise ValueError("需要二维 uint8 灰度图，短边至少 96 像素。")
    gray = np.ascontiguousarray(gray)
    return [_score(gray, card) for card in _locate(gray)]
