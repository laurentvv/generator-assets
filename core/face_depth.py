# -*- coding: utf-8 -*-
"""Face3D depth-pass generation from a single reference portrait (CPU only).

Technique ported from the ComfyUI-Yedp-Face3D node (MIT, technique validated
by the user on 2026-11-29, MEMORY_BANK 1.7z): a mediapipe FaceLandmarker
detects the 478 canonical facial landmarks on the input image, the canonical
face mesh (852 triangles) is fitted on them, and depth / normal passes are
rasterized for use as ControlNet conditioning images (sd-cli
``--control-type depth|normal`` with the ControlNet++ Union SDXL ProMax).

Typical use: lock face pose + framing of a character portrait before
regenerating it with a different style/prompt (novel2video "small faces
melt", sprite-sheet face drift). Zero PyTorch: mediapipe runs TFLite on CPU.
"""

import json
import logging
import os
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from core.config import (
    DEFAULT_FACE3D_DIR,
    FACE3D_CANONICAL_URL,
    FACE3D_LANDMARKER_URL,
)

logger = logging.getLogger(__name__)

_LANDMARKER_FILE = "face_landmarker.task"
_CANONICAL_FILE = "canonical_face.json"


def ensure_face3d_assets(face3d_dir: str = DEFAULT_FACE3D_DIR) -> Tuple[str, str]:
    """Download the mediapipe FaceLandmarker task and canonical mesh if missing.

    Returns (landmarker_path, canonical_path).
    """
    os.makedirs(face3d_dir, exist_ok=True)
    landmarker_path = os.path.join(face3d_dir, _LANDMARKER_FILE)
    canonical_path = os.path.join(face3d_dir, _CANONICAL_FILE)
    import requests

    for path, url in (
        (landmarker_path, FACE3D_LANDMARKER_URL),
        (canonical_path, FACE3D_CANONICAL_URL),
    ):
        if not os.path.exists(path):
            logger.info("Downloading Face3D asset %s -> %s", url, path)
            response = requests.get(url, timeout=120)
            response.raise_for_status()
            with open(path, "wb") as handle:
                handle.write(response.content)
    return landmarker_path, canonical_path


def load_canonical_mesh(canonical_path: str) -> Tuple[np.ndarray, np.ndarray]:
    """Read the canonical face mesh: (478, 3) positions + (852, 3) triangle indices."""
    with open(canonical_path, encoding="utf-8") as handle:
        canon = json.load(handle)
    positions = np.array(canon["positions"], np.float32).reshape(-1, 3)
    indices = np.array(canon["indices"], np.int32).reshape(-1, 3)
    return positions, indices


def detect_landmarks(
    image_bgr: np.ndarray,
    landmarker_path: str,
    min_confidence: float = 0.5,
) -> Optional[np.ndarray]:
    """Detect 478 facial landmarks (x, y, z normalized). None if no face found.

    The mediapipe runtime is imported lazily to keep module import light.
    Confidence is lowered stepwise (0.5 -> 0.2 -> 0.05) before giving up.
    """
    from mediapipe import Image as MpImage
    from mediapipe import ImageFormat
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision

    rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    for confidence in (min_confidence, 0.2, 0.05):
        options = vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=landmarker_path),
            output_face_blendshapes=False,
            num_faces=1,
            min_face_detection_confidence=confidence,
        )
        detector = vision.FaceLandmarker.create_from_options(options)
        try:
            result = detector.detect(MpImage(image_format=ImageFormat.SRGB, data=rgb))
        finally:
            detector.close()
        if result.face_landmarks:
            landmarks = np.array(
                [[point.x, point.y, point.z] for point in result.face_landmarks[0]],
                np.float32,
            )
            logger.info("Face detected (478 landmarks, min_confidence=%.2f)", confidence)
            return landmarks
    logger.warning("No face detected at any confidence level")
    return None


def _face_depth_field(
    mesh_indices: np.ndarray,
    landmarks_xyz: np.ndarray,
    pixel_xy: np.ndarray,
    bounds: Tuple[int, int, int, int],
    canvas_wh: Tuple[int, int],
) -> np.ndarray:
    """Rasterize the canonical mesh into a local depth field (clipped to ±2 sigma).

    Brightness = closeness (nose brightest), matching the ControlNet depth
    convention. Ear/jaw landmarks jump behind the face plane: values are
    clipped to ±2 sigma before rasterization.
    """
    x0, y0, x1, y1 = bounds
    canvas_w, canvas_h = canvas_wh
    z = landmarks_xyz[:, 2].astype(np.float32)
    field = -(z - z.mean()) / (z.std() + 1e-6)
    field = np.clip(field, -2.0, 2.0)
    local = np.zeros((y1 - y0, x1 - x0), np.float32)
    for tri in mesh_indices:
        pts = (pixel_xy[tri] - (x0, y0)).astype(np.int32).reshape(1, 3, 2)
        cv2.fillPoly(local, pts, float(field[tri].mean()))
    holes = (local == 0).astype(np.uint8) * 255
    if holes.any():
        local = cv2.inpaint(local, holes, 5, cv2.INPAINT_NS)
    local = cv2.GaussianBlur(local, (0, 0), _blur_sigma(canvas_w, canvas_h))
    return local


def _blur_sigma(width: int, height: int) -> float:
    """Adaptive blur sigma: small faces keep their nose/eye structure."""
    return max(2.0, min(width, height) / 50.0)


def render_depth_frame(
    mesh_indices: np.ndarray,
    landmarks_xyz: np.ndarray,
    width: int,
    height: int,
) -> np.ndarray:
    """Full-frame depth pass (neutral 0.5 background, feathered face crop)."""
    pixel_xy = np.stack([landmarks_xyz[:, 0] * width, landmarks_xyz[:, 1] * height], axis=1)
    xs, ys = pixel_xy[:, 0], pixel_xy[:, 1]
    margin_x, margin_y = (xs.max() - xs.min()) * 0.15, (ys.max() - ys.min()) * 0.15
    bounds = (
        int(xs.min() - margin_x), int(ys.min() - margin_y),
        int(xs.max() + margin_x), int(ys.max() + margin_y),
    )
    local = _face_depth_field(mesh_indices, landmarks_xyz, pixel_xy, bounds, (width, height))
    x0, y0, x1, y1 = bounds
    depth = np.full((height, width), 0.5, np.float32)
    cx0, cy0, cx1, cy1 = max(x0, 0), max(y0, 0), min(x1, width), min(y1, height)
    crop = local[cy0 - y0: cy1 - y0, cx0 - x0: cx1 - x0]
    mask = np.ones_like(crop)
    edge = max(16, min(cx1 - cx0, cy1 - cy0) // 8)
    ramp = np.linspace(0, 1, edge).astype(np.float32)
    mask[:edge, :] *= ramp[:, None]
    mask[-edge:, :] *= ramp[::-1][:, None]
    mask[:, :edge] *= ramp[None, :]
    mask[:, -edge:] *= ramp[::-1][None, :]
    depth[cy0:cy1, cx0:cx1] = depth[cy0:cy1, cx0:cx1] * (1 - mask) + crop * mask
    return depth


def render_depth_closeup(
    mesh_indices: np.ndarray,
    landmarks_xyz: np.ndarray,
    out_size: int = 1024,
    face_frac: float = 0.7,
) -> np.ndarray:
    """Face re-rendered at ``face_frac`` of a square canvas (full-frame face).

    This is the framing that fixes the "small faces melt" failure mode: the
    generated portrait re-frames the face large, the way the reference
    portrait framing rule (frame >= half the frame height) wants it.
    """
    px = landmarks_xyz[:, :2]
    xs, ys = px[:, 0], px[:, 1]
    face_w, face_h = xs.max() - xs.min(), ys.max() - ys.min()
    scale = out_size * face_frac / max(face_w, face_h)
    center_x, center_y = (xs.max() + xs.min()) / 2, (ys.max() + ys.min()) / 2
    qx = (px[:, 0] - center_x) * scale + out_size / 2
    qy = (px[:, 1] - center_y) * scale + out_size / 2
    pixel_xy = np.stack([qx, qy], axis=1)
    local = _face_depth_field(
        mesh_indices, landmarks_xyz, pixel_xy, (0, 0, out_size, out_size), (out_size, out_size)
    )
    edge = out_size // 12
    ramp = np.linspace(0, 0.5, edge).astype(np.float32)
    canvas = local.copy()
    canvas[:edge, :] = np.maximum(canvas[:edge, :], ramp[:, None])
    canvas[-edge:, :] = np.maximum(canvas[-edge:, :], ramp[::-1][:, None])
    canvas[:, :edge] = np.maximum(canvas[:, :edge], ramp[None, :])
    canvas[:, -edge:] = np.maximum(canvas[:, -edge:], ramp[::-1][None, :])
    return canvas


def depth_to_normal(depth: np.ndarray, strength: float = 2.0) -> np.ndarray:
    """Cheap depth -> normal map via Sobel gradients (bas-relief convention)."""
    grad_x = cv2.Sobel(depth, cv2.CV_32F, 1, 0, ksize=3)
    grad_y = cv2.Sobel(depth, cv2.CV_32F, 0, 1, ksize=3)
    nx, ny, nz = -grad_x * strength, -grad_y * strength, np.ones_like(depth)
    norm = np.sqrt(nx ** 2 + ny ** 2 + nz ** 2) + 1e-6
    normal = np.stack([nx / norm, ny / norm, nz / norm], axis=-1)
    image = ((normal * 0.5 + 0.5) * 255).astype(np.uint8)
    return image[..., ::-1]  # RGB -> BGR so cv2.imwrite keeps nx in the Red channel


def _to_uint8_grayscale(field: np.ndarray) -> np.ndarray:
    return cv2.normalize(field, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)


def generate_face_passes(
    input_path: str,
    output_dir: str,
    face3d_dir: str = DEFAULT_FACE3D_DIR,
    closeup_size: int = 1024,
    face_frac: float = 0.7,
) -> Optional[Dict[str, str]]:
    """Full CPU stage: detect + render depth/normal passes for one portrait.

    Writes ``<name>_depth.png`` / ``<name>_normal.png`` (frame-relative) and
    ``<name>_closeup_depth.png`` / ``<name>_closeup_normal.png`` (full-frame
    face) plus an ``<name>_overlay.png`` landmark check image into
    ``output_dir``. Returns the written paths, or None if no face was found.
    All PNGs are saved BGR 3-channel (sd-cli refuses 1-channel control images).
    """
    landmarker_path, canonical_path = ensure_face3d_assets(face3d_dir)
    _, mesh_indices = load_canonical_mesh(canonical_path)

    image = cv2.imread(input_path)
    if image is None:
        raise FileNotFoundError(f"Unreadable input image: {input_path}")
    height, width = image.shape[:2]
    landmarks = detect_landmarks(image, landmarker_path)
    if landmarks is None:
        return None

    os.makedirs(output_dir, exist_ok=True)
    name = os.path.splitext(os.path.basename(input_path))[0]
    written: Dict[str, str] = {}

    depth_frame = render_depth_frame(mesh_indices, landmarks, width, height)
    depth_frame_u8 = _to_uint8_grayscale(depth_frame)
    normal_frame = depth_to_normal(depth_frame_u8.astype(np.float32) / 255.0)
    closeup = render_depth_closeup(mesh_indices, landmarks, closeup_size, face_frac)
    closeup_u8 = _to_uint8_grayscale(closeup)
    normal_closeup = depth_to_normal(closeup_u8.astype(np.float32) / 255.0)

    for suffix, data in (
        ("_depth.png", depth_frame_u8),
        ("_normal.png", normal_frame),
        ("_closeup_depth.png", closeup_u8),
        ("_closeup_normal.png", normal_closeup),
    ):
        if data.ndim == 2:  # depth fields are grayscale, normal maps already 3-channel
            data = cv2.cvtColor(data, cv2.COLOR_GRAY2BGR)
        path = os.path.join(output_dir, f"{name}{suffix}")
        cv2.imwrite(path, data)
        written[suffix[1:-4]] = path  # "_depth.png" -> "depth"


    overlay = image.copy()
    px = np.stack([landmarks[:, 0] * width, landmarks[:, 1] * height], axis=1)
    for x, y in px.astype(int):
        cv2.circle(overlay, (x, y), max(1, width // 700), (0, 255, 0), -1)
    overlay_path = os.path.join(output_dir, f"{name}_overlay.png")
    cv2.imwrite(overlay_path, overlay)
    written["overlay"] = overlay_path

    face_w = px[:, 0].max() - px[:, 0].min()
    logger.info(
        "Face passes written: face ~%.0fpx (%.0f%% of width), %d files -> %s",
        face_w, 100 * face_w / width, len(written), output_dir,
    )
    if face_w < width * 0.2:
        logger.warning(
            "Small face (%.0f%% of frame width): prefer the closeup passes "
            "(frame the face at >= half the frame height).", 100 * face_w / width,
        )
    return written


def assemble_ab_sheet(
    reference_path: str,
    conditioned_path: str,
    baseline_path: Optional[str] = None,
    output_path: str = "",
) -> str:
    """Side-by-side A/B sheet: reference | depth-conditioned [| prompt-only baseline]."""
    panels: List[np.ndarray] = []
    for path in (reference_path, conditioned_path, baseline_path):
        if not path or not os.path.exists(path):
            continue
        image = cv2.imread(path)
        if image is None:
            continue
        height, width = image.shape[:2]
        target_h = 512
        panels.append(cv2.resize(image, (int(width * target_h / height), target_h)))
    sheet = np.hstack(panels)
    cv2.imwrite(output_path, sheet)
    return output_path
