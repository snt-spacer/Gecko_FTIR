
import cv2
import numpy as np
from dataclasses import dataclass


# ============================================================
# GECKO MATERIAL - PATCH AND CONTACT DETECTION
# Adapted from the validated OpenCV test
# ============================================================

PIXEL_PER_MM_X = 10.82
PIXEL_PER_MM_Y = 10.76

PIXEL_AREA_MM2 = 1.0 / (
    PIXEL_PER_MM_X * PIXEL_PER_MM_Y
)


@dataclass
class Config:

    # Orange detection HSV
    h_min: int = 10
    h_max: int = 16
    s_min: int = 125
    v_min: int = 120
    min_area: int = 0

    # X-Pro filter
    intensity: int = 0
    contrast: int = 143
    saturation: int = 188

    # Patch detection
    patch_inset_ratio: float = 0.05
    min_width: int = 250
    max_width: int = 750
    min_height: int = 250
    max_height: int = 750
    min_aspect_ratio: float = 0.75
    max_aspect_ratio: float = 1.30

    orange_close_size: int = 21
    orange_open_size: int = 3

    # Interior / ROI
    black_patch_close_size: int = 7
    patch_1_left_correction: int = 5

    # Contact
    contact_max_saturation: int = 76
    contact_min_brightness: int = 92

    # Engagement
    engagement_max_saturation: int = 76
    engagement_min_brightness: int = 208

    # Morphology
    contact_open_size: int = 3
    contact_close_size: int = 5


# ============================================================
# X-PRO FILTER
# ============================================================

def apply_xpro_filter(frame, intensity, contrast, saturation):

    intensity = intensity / 100.0
    contrast = contrast / 100.0
    saturation = saturation / 100.0

    contrast_image = cv2.convertScaleAbs(
        frame,
        alpha=contrast,
        beta=5
    )

    hsv = cv2.cvtColor(
        contrast_image,
        cv2.COLOR_BGR2HSV
    )

    h, s, v = cv2.split(hsv)

    s = cv2.convertScaleAbs(
        s,
        alpha=saturation
    )

    hsv = cv2.merge([h, s, v])

    filtered_image = cv2.cvtColor(
        hsv,
        cv2.COLOR_HSV2BGR
    )

    result = cv2.addWeighted(
        frame,
        1.0 - intensity,
        filtered_image,
        intensity,
        0
    )

    return result


# ============================================================
# ORANGE PATCH DETECTION
# ============================================================

def detect_patches(frame, cfg):

    enhanced = apply_xpro_filter(
        frame,
        cfg.intensity,
        cfg.contrast,
        cfg.saturation
    )

    hsv = cv2.cvtColor(
        enhanced,
        cv2.COLOR_BGR2HSV
    )

    orange_mask = cv2.inRange(
        hsv,
        np.array(
            [cfg.h_min, cfg.s_min, cfg.v_min],
            dtype=np.uint8
        ),
        np.array(
            [cfg.h_max, 255, 255],
            dtype=np.uint8
        )
    )

    kernel_close = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (cfg.orange_close_size, cfg.orange_close_size)
    )

    kernel_open = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (cfg.orange_open_size, cfg.orange_open_size)
    )

    orange_mask = cv2.morphologyEx(
        orange_mask,
        cv2.MORPH_CLOSE,
        kernel_close
    )

    orange_mask = cv2.morphologyEx(
        orange_mask,
        cv2.MORPH_OPEN,
        kernel_open
    )

    contours, _ = cv2.findContours(
        orange_mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    candidates = []

    for contour in contours:

        area = cv2.contourArea(contour)

        if area < cfg.min_area:
            continue

        x, y, w, h = cv2.boundingRect(contour)

        aspect_ratio = w / float(h)

        if not (
            cfg.min_aspect_ratio
            <= aspect_ratio
            <= cfg.max_aspect_ratio
        ):
            continue

        if not (
            cfg.min_width <= w <= cfg.max_width
            and cfg.min_height <= h <= cfg.max_height
        ):
            continue

        candidates.append({
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "area": area,
            "contour": contour.copy()
        })

    # Select the two largest orange candidates.
    candidates = sorted(
        candidates,
        key=lambda item: item["area"],
        reverse=True
    )[:2]

    # Sort from left to right.
    candidates = sorted(
        candidates,
        key=lambda item: item["x"]
    )

    patch_masks = []

    for patch in candidates:

        x = patch["x"]
        y = patch["y"]
        w = patch["w"]
        h = patch["h"]

        inset_x = int(w * cfg.patch_inset_ratio)
        inset_y = int(h * cfg.patch_inset_ratio)

        x1 = x + inset_x
        y1 = y + inset_y
        x2 = x + w - inset_x
        y2 = y + h - inset_y

        mask = np.zeros(
            frame.shape[:2],
            dtype=np.uint8
        )

        cv2.rectangle(
            mask,
            (x1, y1),
            (x2, y2),
            255,
            -1
        )

        patch_masks.append(mask)

    return candidates, orange_mask, patch_masks, enhanced


# ============================================================
# INTERIOR / ROI DETECTION
# ============================================================

def detect_black_patches(
    candidates,
    orange_mask,
    patch_masks,
    cfg
):

    height, width = orange_mask.shape[:2]

    non_orange_mask = cv2.bitwise_not(
        orange_mask
    )

    kernel = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE,
        (
            cfg.black_patch_close_size,
            cfg.black_patch_close_size
        )
    )

    results = []

    if len(patch_masks) != len(candidates):
        return results

    for index, patch in enumerate(candidates):

        filled_region = patch_masks[index].copy()

        # Preserve the original Patch 1 correction.
        if index == 0:

            x = patch["x"]
            w = patch["w"]

            inset_x = int(w * cfg.patch_inset_ratio)

            left_boundary = x + inset_x

            correction = cfg.patch_1_left_correction

            filled_region[
                :,
                left_boundary:left_boundary + correction
            ] = 0

        # Remove orange pixels.
        interior_mask = cv2.bitwise_and(
            filled_region,
            non_orange_mask
        )

        # Close small gaps.
        interior_mask = cv2.morphologyEx(
            interior_mask,
            cv2.MORPH_CLOSE,
            kernel
        )

        interior_mask = cv2.bitwise_and(
            interior_mask,
            filled_region
        )

        interior_mask = cv2.bitwise_and(
            interior_mask,
            non_orange_mask
        )

        if cv2.countNonZero(interior_mask) == 0:
            continue

        contours, _ = cv2.findContours(
            interior_mask,
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE
        )

        if not contours:
            continue

        interior_contour = max(
            contours,
            key=cv2.contourArea
        )

        area = cv2.contourArea(
            interior_contour
        )

        if area <= 0:
            continue

        x, y, w, h = cv2.boundingRect(
            interior_contour
        )

        aspect_ratio = w / float(h)

        if not (
            cfg.min_aspect_ratio
            <= aspect_ratio
            <= cfg.max_aspect_ratio
        ):
            continue

        final_mask = np.zeros(
            (height, width),
            dtype=np.uint8
        )

        cv2.drawContours(
            final_mask,
            [interior_contour],
            -1,
            255,
            -1
        )

        final_mask = cv2.bitwise_and(
            final_mask,
            filled_region
        )

        # Keep orange pixels excluded from the final ROI.
        final_mask = cv2.bitwise_and(
            final_mask,
            non_orange_mask
        )

        if cv2.countNonZero(final_mask) == 0:
            continue

        results.append({
            "patch_id": index + 1,
            "roi_mask": final_mask,
            "bbox": (x, y, w, h),
            "contour": interior_contour,
            "width_px": w,
            "height_px": h,
            "width_mm": w / PIXEL_PER_MM_X,
            "height_mm": h / PIXEL_PER_MM_Y
        })

    return results


# ============================================================
# CONTACT / ENGAGEMENT SEGMENTATION
# ============================================================

def segment_bright_regions(
    hsv,
    roi_mask,
    max_saturation,
    min_brightness,
    cfg
):

    white_mask = cv2.inRange(
        hsv,
        np.array(
            [0, 0, min_brightness],
            dtype=np.uint8
        ),
        np.array(
            [179, max_saturation, 255],
            dtype=np.uint8
        )
    )

    kernel_open = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE,
        (
            cfg.contact_open_size,
            cfg.contact_open_size
        )
    )

    kernel_close = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE,
        (
            cfg.contact_close_size,
            cfg.contact_close_size
        )
    )

    white_mask = cv2.morphologyEx(
        white_mask,
        cv2.MORPH_OPEN,
        kernel_open
    )

    white_mask = cv2.morphologyEx(
        white_mask,
        cv2.MORPH_CLOSE,
        kernel_close
    )

    # Restrict the segmentation to the ROI.
    result = cv2.bitwise_and(
        white_mask,
        roi_mask
    )

    return result


# ============================================================
# MAIN ANALYSIS FUNCTION
# ============================================================

def analyze(frame, cfg=None, calibration=None):

    if frame is None:
        return []

    if cfg is None:
        cfg = Config()

    candidates, orange_mask, patch_masks, enhanced = (
        detect_patches(frame, cfg)
    )

    if len(candidates) == 0:
        return []

    patch_data = detect_black_patches(
        candidates,
        orange_mask,
        patch_masks,
        cfg
    )

    if not patch_data:
        return []

    hsv_original = cv2.cvtColor(
        frame,
        cv2.COLOR_BGR2HSV
    )

    results = []

    for patch in patch_data:

        roi_mask = patch["roi_mask"]

        contact_mask = segment_bright_regions(
            hsv_original,
            roi_mask,
            cfg.contact_max_saturation,
            cfg.contact_min_brightness,
            cfg
        )

        engagement_mask = segment_bright_regions(
            hsv_original,
            roi_mask,
            cfg.engagement_max_saturation,
            cfg.engagement_min_brightness,
            cfg
        )

        # Engagement must remain a subset of Contact.
        engagement_mask = cv2.bitwise_and(
            engagement_mask,
            contact_mask
        )

        contours, _ = cv2.findContours(
            contact_mask.copy(),
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE
        )

        regions = []

        for contour in contours:

            area = cv2.contourArea(contour)

            if area <= 0:
                continue

            moments = cv2.moments(contour)

            if moments["m00"] == 0:
                continue

            centroid = (
                int(moments["m10"] / moments["m00"]),
                int(moments["m01"] / moments["m00"])
            )

            regions.append({
                "area_px": int(area),
                "centroid": centroid,
                "contour": contour
            })

        results.append({
            "patch_id": patch["patch_id"],
            "roi_mask": roi_mask,
            "material_mask": roi_mask,
            "contact_mask": contact_mask,
            "engagement_mask": engagement_mask,
            "regions": regions,
            "bbox": patch["bbox"],
            "contour": patch["contour"],
            "width_px": patch["width_px"],
            "height_px": patch["height_px"],
            "width_mm": patch["width_mm"],
            "height_mm": patch["height_mm"]
        })

    return results
