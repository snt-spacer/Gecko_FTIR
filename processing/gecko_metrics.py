
from processing.gecko_contact import PIXEL_AREA_MM2


def calculate_patch_metrics(patch):

    roi_area = int(patch["roi_mask"].astype(bool).sum())

    contact_area = int(
        patch["contact_mask"].astype(bool).sum()
    )

    engagement_area = int(
        patch["engagement_mask"].astype(bool).sum()
    )

    contact_area = min(contact_area, roi_area)
    engagement_area = min(engagement_area, contact_area)

    contact_percentage = (
        100.0 * contact_area / roi_area
        if roi_area > 0 else 0.0
    )

    engagement_percentage = (
        100.0 * engagement_area / roi_area
        if roi_area > 0 else 0.0
    )

    return {
        "patch_id": patch["patch_id"],

        "roi_area_px": roi_area,
        "contact_area_px": contact_area,
        "engagement_area_px": engagement_area,

        "roi_area_mm2": roi_area * PIXEL_AREA_MM2,
        "contact_area_mm2": contact_area * PIXEL_AREA_MM2,
        "engagement_area_mm2": engagement_area * PIXEL_AREA_MM2,

        "contact_percentage": contact_percentage,
        "engagement_percentage": engagement_percentage,

        "non_contact_percentage": 100.0 - contact_percentage,
        "non_engagement_percentage": 100.0 - engagement_percentage
    }


def calculate_global_metrics(patch_metrics):

    roi_area = sum(
        item["roi_area_px"] for item in patch_metrics
    )

    contact_area = sum(
        item["contact_area_px"] for item in patch_metrics
    )

    engagement_area = sum(
        item["engagement_area_px"] for item in patch_metrics
    )

    contact_percentage = (
        100.0 * contact_area / roi_area
        if roi_area > 0 else 0.0
    )

    engagement_percentage = (
        100.0 * engagement_area / roi_area
        if roi_area > 0 else 0.0
    )

    return {
        "roi_area_px": roi_area,
        "contact_area_px": contact_area,
        "engagement_area_px": engagement_area,

        "roi_area_mm2": roi_area * PIXEL_AREA_MM2,
        "contact_area_mm2": contact_area * PIXEL_AREA_MM2,
        "engagement_area_mm2": engagement_area * PIXEL_AREA_MM2,

        "contact_percentage": contact_percentage,
        "engagement_percentage": engagement_percentage,

        "non_contact_percentage": 100.0 - contact_percentage,
        "non_engagement_percentage": 100.0 - engagement_percentage
    }


def calculate_all_metrics(patches):

    individual_metrics = [
        calculate_patch_metrics(patch)
        for patch in patches
    ]

    global_metrics = calculate_global_metrics(
        individual_metrics
    )

    return {
        "patches": individual_metrics,
        "global": global_metrics
    }
