"""Publishing exports."""

from __future__ import annotations

from typing import Any, Dict, List

from src.services.wordpress import fetch_post_context, upload_images_batch


def publish_processed_images(
    *,
    site: str,
    post_id: int,
    processed_images: List[str],
    metadata_dict: Dict[str, Dict[str, Any]],
    approved_gateway_revision: tuple[str, str] | None = None,
) -> Dict[str, Any]:
    approval = ({"approved_gateway_revision": approved_gateway_revision}
                if approved_gateway_revision is not None else {})
    return upload_images_batch(
        image_files=processed_images,
        metadata_dict=metadata_dict,
        post_id=post_id,
        site=site,
        **approval,
    )


__all__ = ["fetch_post_context", "publish_processed_images", "upload_images_batch"]
