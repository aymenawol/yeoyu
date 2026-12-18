"""Register every frame of a moving-camera clip to a reference frame.

For a drone panning at constant height, two frames differ by a similarity
transform (shift, small rotation and scale). ORB features are matched with a
ratio test, which drops ambiguous matches on repeating patterns such as zebra
stripes, and RANSAC fits the transform while rejecting moving people and cars.

Each frame is matched straight to the reference frame, so errors do not build
up. When too few matches survive (little overlap left), the frame is chained
through its neighbour instead.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

MIN_INLIERS = 40


def _features(gray, orb):
    return orb.detectAndCompute(gray, None)


def _fit(feat_src, feat_dst, ratio: float = 0.75) -> tuple[np.ndarray, int]:
    """3x3 similarity mapping src pixels to dst pixels, and the RANSAC inlier count."""
    import cv2

    (k1, d1), (k0, d0) = feat_src, feat_dst
    if d0 is None or d1 is None or len(k0) < 2 or len(k1) < 2:
        return np.eye(3), 0
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(d1, d0, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < ratio * p[1].distance]
    if len(good) < 8:
        return np.eye(3), 0
    src = np.float32([k1[m.queryIdx].pt for m in good])
    dst = np.float32([k0[m.trainIdx].pt for m in good])
    m, inliers = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=2.0)
    if m is None:
        return np.eye(3), 0
    return np.vstack([m, [0, 0, 1]]), int(inliers.sum())


def pair_transform(prev_gray: np.ndarray, gray: np.ndarray, orb=None) -> tuple[np.ndarray, int]:
    """3x3 similarity mapping ``gray`` pixels to ``prev_gray`` pixels, and the inlier count."""
    import cv2

    orb = orb or cv2.ORB_create(4000)
    return _fit(_features(gray, orb), _features(prev_gray, orb))


def to_reference(pairwise: list[np.ndarray], ref: int) -> np.ndarray:
    """From pairwise[k] (frame k -> frame k-1; pairwise[0] unused) to frame k -> frame ``ref``."""
    n = len(pairwise)
    to0 = [np.eye(3)]
    for k in range(1, n):
        to0.append(to0[-1] @ pairwise[k])
    ref_inv = np.linalg.inv(to0[ref])
    return np.stack([ref_inv @ m for m in to0])


def fill_chained(direct: list, pair_to_prev: list[np.ndarray]) -> np.ndarray:
    """Fill frames with no direct match (None) by chaining from the nearest matched neighbour.

    ``pair_to_prev[k]`` maps frame k to frame k-1.
    """
    out = list(direct)
    n = len(out)
    for k in range(1, n):            # forwards: frame k -> k-1 -> ref
        if out[k] is None and out[k - 1] is not None:
            out[k] = out[k - 1] @ pair_to_prev[k]
    for k in range(n - 2, -1, -1):   # backwards: frame k -> k+1 -> ref
        if out[k] is None and out[k + 1] is not None:
            out[k] = out[k + 1] @ np.linalg.inv(pair_to_prev[k + 1])
    if any(m is None for m in out):
        raise ValueError("no frame matched the reference")
    return np.stack(out)


def camera_motion(video: Path, ref: int, scale: float = 0.5, max_frames: int | None = None) -> tuple[np.ndarray, list[int]]:
    """Per-frame 3x3 frame->reference matrices for ``video`` and the direct inlier counts (0 = chained)."""
    import cv2

    cap = cv2.VideoCapture(str(video))
    orb = cv2.ORB_create(6000)
    s, s_inv = np.diag([scale, scale, 1.0]), np.diag([1 / scale, 1 / scale, 1.0])

    def gray_at(img):
        return cv2.cvtColor(cv2.resize(img, None, fx=scale, fy=scale), cv2.COLOR_BGR2GRAY)

    cap.set(cv2.CAP_PROP_POS_FRAMES, ref)
    ok, img = cap.read()
    if not ok:
        raise ValueError(f"cannot read frame {ref} of {video}")
    ref_feat = _features(gray_at(img), orb)
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

    # Always read up to the reference frame, or the corners (given in it) cannot be placed.
    limit = max(max_frames, ref + 1) if max_frames else None
    direct, inliers, pair_to_prev, prev_feat = [], [], [], None
    while not (limit and len(direct) >= limit):
        ok, img = cap.read()
        if not ok:
            break
        feat = _features(gray_at(img), orb)
        m, n_in = _fit(feat, ref_feat)
        ok_direct = n_in >= MIN_INLIERS
        direct.append(s_inv @ m @ s if ok_direct else None)
        inliers.append(n_in if ok_direct else 0)
        if prev_feat is None:
            pair_to_prev.append(np.eye(3))
        else:
            pm, _ = _fit(feat, prev_feat)
            pair_to_prev.append(s_inv @ pm @ s)
        prev_feat = feat
    cap.release()
    if not direct:
        raise ValueError(f"cannot read {video}")
    return fill_chained(direct, pair_to_prev), inliers
