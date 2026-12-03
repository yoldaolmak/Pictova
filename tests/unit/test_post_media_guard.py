import json
from unittest.mock import MagicMock

import pytest
import requests

from src.services.post_media_guard import (
    assess_post_media,
    load_post_media_manifest,
    media_items_from_content,
    save_post_media_manifest,
)
from src.services.wordpress import YOWordPressUploader


def test_media_items_from_content_keeps_nearest_heading():
    content = """
<h2>Karaburun Gezilecek Yerler</h2>
<!-- wp:gallery {"linkTo":"none"} -->
<figure class="wp-block-gallery has-nested-images">
<!-- wp:image {"id":11} -->
<figure class="wp-block-image"><img src="https://example.com/11.webp" alt="Koy" class="wp-image-11"/><figcaption>Kıyıda mola verdik.</figcaption></figure>
<!-- /wp:image -->
<!-- wp:image {"id":12} -->
<figure class="wp-block-image"><img src="https://example.com/12.webp" alt="Fener" class="wp-image-12"/></figure>
<!-- /wp:image -->
</figure>
<!-- /wp:gallery -->
"""

    items = media_items_from_content(content)

    assert [item["media_id"] for item in items] == [11, 12]
    assert all(item["heading"] == "Karaburun Gezilecek Yerler" for item in items)
    assert all(item["heading_level"] == 2 for item in items)
    assert items[0]["caption"] == "Kıyıda mola verdik."


def test_manifest_round_trip_merges_and_detects_drift(tmp_path, monkeypatch):
    monkeypatch.setenv("PICTOVA_POST_MANIFEST_DIR", str(tmp_path))
    first_content = (
        '<h2>Koy</h2><!-- wp:image {"id":11} -->'
        '<figure><img src="https://example.com/11.webp" class="wp-image-11"/></figure>'
        "<!-- /wp:image -->"
    )
    second_content = first_content + (
        '<h2>Fener</h2><!-- wp:image {"id":12} -->'
        '<figure><img src="https://example.com/12.webp" class="wp-image-12"/></figure>'
        "<!-- /wp:image -->"
    )

    save_post_media_manifest(
        site="yoldaolmak",
        post_id=267970,
        media_items=[{"media_id": 11, "url": "https://example.com/11.webp", "heading": "Koy", "heading_level": 2}],
        content_raw=first_content,
    )
    saved = save_post_media_manifest(
        site="yoldaolmak",
        post_id=267970,
        media_items=[{"media_id": 12, "url": "https://example.com/12.webp", "heading": "Fener", "heading_level": 2}],
        content_raw=second_content,
    )

    loaded = load_post_media_manifest("yoldaolmak", 267970)
    assert loaded is not None
    assert loaded["expected_media_ids"] == [11, 12]
    assert saved["manifest_path"].endswith("yoldaolmak-267970.json")
    assert json.loads((tmp_path / "yoldaolmak-267970.json").read_text())["version"] == 1

    healthy = assess_post_media(loaded, second_content)
    drift = assess_post_media(loaded, first_content)
    assert healthy["state"] == "healthy"
    assert drift["state"] == "drift"
    assert drift["missing_media_ids"] == [12]


def test_manifest_replaces_unanchored_auto_region_items(tmp_path, monkeypatch):
    monkeypatch.setenv("PICTOVA_POST_MANIFEST_DIR", str(tmp_path))
    both = '<i class="wp-image-1"></i><i class="wp-image-2"></i>'
    save_post_media_manifest(
        site="yoldaolmak",
        post_id=1,
        media_items=[{"media_id": 1, "url": "https://example.com/1.webp"}],
        content_raw=both,
    )
    saved = save_post_media_manifest(
        site="yoldaolmak",
        post_id=1,
        media_items=[{"media_id": 2, "url": "https://example.com/2.webp"}],
        content_raw=both,
    )

    assert saved["expected_media_ids"] == [2]


def test_remove_empty_image_blocks_strips_placeholders():
    uploader = object.__new__(YOWordPressUploader)
    uploader.site = "gezievreni"

    content = (
        '<!-- wp:image --><figure class="wp-block-image"><img alt=""/></figure><!-- /wp:image -->\n'
        "<p>Korunan metin</p>\n"
    )

    cleaned, removed = uploader._remove_empty_image_blocks(content)

    assert removed == 1
    assert "wp:image" not in cleaned
    assert "<p>Korunan metin</p>" in cleaned


def test_guard_repairs_manifest_drift(tmp_path, monkeypatch):
    monkeypatch.setenv("PICTOVA_POST_MANIFEST_DIR", str(tmp_path))
    first = (
        '<h2>Koy</h2><!-- wp:image {"id":1} -->'
        '<figure><img src="https://example.com/1.webp" class="wp-image-1"/></figure>'
        "<!-- /wp:image -->"
    )
    second = (
        '<h2>Fener</h2><!-- wp:image {"id":2} -->'
        '<figure><img src="https://example.com/2.webp" class="wp-image-2"/></figure>'
        "<!-- /wp:image -->"
    )
    healthy_content = first + second
    drifted_content = first
    save_post_media_manifest(
        site="yoldaolmak",
        post_id=99,
        media_items=[
            {"media_id": 1, "url": "https://example.com/1.webp", "heading": "Koy", "heading_level": 2},
            {"media_id": 2, "url": "https://example.com/2.webp", "heading": "Fener", "heading_level": 2},
        ],
        content_raw=healthy_content,
    )

    uploader = object.__new__(YOWordPressUploader)
    uploader.site = "yoldaolmak"
    uploader.fetch_post_context = MagicMock(
        side_effect=[
            {"content_raw": drifted_content},
            {"content_raw": healthy_content},
        ]
    )
    uploader.append_media_to_post_content = MagicMock(return_value={"success": True})

    result = uploader.guard_post_media(99, repair=True)

    assert result["status"] == "success"
    assert result["state"] == "healthy"
    assert result["repaired"] is True
    uploader.append_media_to_post_content.assert_called_once()
    assert uploader.append_media_to_post_content.call_args.kwargs["allow_manifest_repair"] is True


def test_commit_aborts_when_post_changed_concurrently():
    uploader = object.__new__(YOWordPressUploader)
    uploader.site = "yoldaolmak"
    uploader.base_url = "https://example.com"
    uploader.session = MagicMock()
    uploader.fetch_post_context = MagicMock(
        return_value={
            "content_raw": "new editor content",
            "modified": "2026-06-28T16:10:00",
        }
    )

    result = uploader._commit_post_content(
        post_id=99,
        original_content="old editor content",
        original_modified="2026-06-28T16:00:00",
        new_content="old editor content plus image",
        media_items=[{"media_id": 1, "url": "https://example.com/1.webp"}],
        inserted=1,
        removed_broken=0,
    )

    assert result["success"] is False
    assert result["code"] == "post_content_conflict"
    uploader.session.post.assert_not_called()


def test_remove_managed_media_items_keeps_retained_manifest_items(tmp_path, monkeypatch):
    monkeypatch.setenv("PICTOVA_POST_MANIFEST_DIR", str(tmp_path))
    content = (
        '<!-- wp:image {"id":1} --><img class="wp-image-1"/><!-- /wp:image -->\n'
        '<!-- wp:image {"id":2} --><img class="wp-image-2"/><!-- /wp:image -->'
    )
    save_post_media_manifest(
        site="yoldaolmak",
        post_id=99,
        media_items=[
            {"media_id": 1, "url": "https://example.com/1.webp", "file": "one.webp", "heading": "One"},
            {"media_id": 2, "url": "https://example.com/2.webp", "file": "two.webp", "heading": "Two"},
        ],
        content_raw=content,
    )
    uploader = object.__new__(YOWordPressUploader)
    uploader.site = "yoldaolmak"
    uploader.fetch_post_context = MagicMock(return_value={"content_raw": content, "modified": "2026-08-05"})
    uploader._commit_post_content = MagicMock(return_value={"success": True})
    uploader.delete_media = MagicMock(return_value={"success": True})

    result = uploader.remove_managed_media_items(99, [2])

    assert result["success"] is True
    assert result["removed_media_ids"] == [2]
    assert result["deleted_media_ids"] == [2]
    new_content = uploader._commit_post_content.call_args.kwargs["new_content"]
    remaining = uploader._commit_post_content.call_args.kwargs["media_items"]
    assert "wp-image-1" in new_content and "wp-image-2" not in new_content
    assert [item["media_id"] for item in remaining] == [1]
    uploader.delete_media.assert_called_once_with(2)


def test_removing_the_last_item_empties_the_manifest_and_keeps_failed_deletion(tmp_path, monkeypatch):
    monkeypatch.setenv("PICTOVA_POST_MANIFEST_DIR", str(tmp_path))
    content = '<!-- wp:image {"id":2} --><img class="wp-image-2"/><!-- /wp:image -->'
    save_post_media_manifest(
        site="yoldaolmak",
        post_id=99,
        media_items=[{"media_id": 2, "url": "https://example.com/2.webp", "file": "two.webp", "heading": "Two"}],
        content_raw=content,
    )
    uploader = object.__new__(YOWordPressUploader)
    uploader.site = "yoldaolmak"
    uploader.base_url = "https://example.com"
    state = {"content_raw": content, "modified": "v1"}
    uploader.fetch_post_context = lambda post_id: dict(state)
    uploader.session = MagicMock()
    uploader.session.post.side_effect = lambda url, **kw: state.update(content_raw=kw["json"]["content"]) or MagicMock()
    uploader.delete_media = MagicMock(return_value={"success": False, "media_id": 2, "error": "MEDIA_IN_USE"})

    result = uploader.remove_managed_media_items(99, [2])

    assert result["success"] is False and result["status"] == "partial"
    assert result["pending_delete_media_ids"] == [2]
    manifest = load_post_media_manifest("yoldaolmak", 99)
    assert manifest["expected_media_ids"] == [] and manifest["pending_delete_media_ids"] == [2]

    uploader.delete_media = MagicMock(return_value={"success": True, "media_id": 2})
    retried = uploader.remove_managed_media_items(99, [2])

    assert retried["success"] is True and retried["deleted_media_ids"] == [2]
    assert "pending_delete_media_ids" not in load_post_media_manifest("yoldaolmak", 99)
    uploader.session.post.assert_called_once()


def _two_image_post(tmp_path, monkeypatch):
    monkeypatch.setenv("PICTOVA_POST_MANIFEST_DIR", str(tmp_path))
    content = (
        '<!-- wp:image {"id":1} --><img class="wp-image-1"/><!-- /wp:image -->\n'
        '<!-- wp:image {"id":2} --><img class="wp-image-2"/><!-- /wp:image -->'
    )
    save_post_media_manifest(
        site="yoldaolmak",
        post_id=99,
        media_items=[
            {"media_id": 1, "url": "https://example.com/1.webp", "heading": "One"},
            {"media_id": 2, "url": "https://example.com/2.webp", "heading": "Two"},
        ],
        content_raw=content,
    )
    uploader = object.__new__(YOWordPressUploader)
    uploader.site = "yoldaolmak"
    uploader.base_url = "https://example.com"
    uploader.session = MagicMock()
    uploader.delete_media = MagicMock(return_value={"success": True})
    state = {"content_raw": content, "modified": "v1"}
    uploader.fetch_post_context = lambda post_id: dict(state)
    return uploader, state


def test_different_readback_is_not_success_and_deletes_nothing(tmp_path, monkeypatch):
    uploader, state = _two_image_post(tmp_path, monkeypatch)
    uploader.session.post.side_effect = lambda url, **kw: (
        state.update(content_raw=kw["json"]["content"] + " altered") or MagicMock()
    )

    result = uploader.remove_managed_media_items(99, [2])

    assert result["success"] is False and result["content_update"]["code"] == "post_update_verification_failed"
    uploader.delete_media.assert_not_called()
    assert load_post_media_manifest("yoldaolmak", 99)["pending_delete_media_ids"] == [2]


def test_interrupted_removal_keeps_the_intent_and_finishes_later(tmp_path, monkeypatch):
    uploader, state = _two_image_post(tmp_path, monkeypatch)

    def crash(url, **kwargs):
        assert load_post_media_manifest("yoldaolmak", 99)["pending_delete_media_ids"] == [2]
        state.update(content_raw=kwargs["json"]["content"])
        raise KeyboardInterrupt

    uploader.session.post.side_effect = crash
    with pytest.raises(KeyboardInterrupt):
        uploader.remove_managed_media_items(99, [2])

    result = uploader.remove_managed_media_items(99, [2])

    assert result["success"] is True and result["deleted_media_ids"] == [2]
    manifest = load_post_media_manifest("yoldaolmak", 99)
    assert manifest["expected_media_ids"] == [1] and "pending_delete_media_ids" not in manifest
    uploader.session.post.assert_called_once()


def test_already_absent_attachment_counts_as_deleted():
    response = requests.Response()
    response.status_code, response._content = 404, b'{"code": "rest_post_invalid_id"}'
    uploader = object.__new__(YOWordPressUploader)
    uploader.base_url = "https://example.com"
    uploader.session = MagicMock()
    uploader.session.delete.return_value = response

    assert uploader.delete_media(2) == {"success": True, "media_id": 2, "already_absent": True}


def test_retry_refuses_deletion_when_pending_media_is_reintroduced_in_content(tmp_path, monkeypatch):
    monkeypatch.setenv("PICTOVA_POST_MANIFEST_DIR", str(tmp_path))
    initial_content = '<!-- wp:image {"id":2} --><img class="wp-image-2"/><!-- /wp:image -->'
    save_post_media_manifest(
        site="yoldaolmak",
        post_id=99,
        media_items=[{"media_id": 2, "url": "https://example.com/2.webp", "file": "two.webp", "heading": "Two"}],
        content_raw=initial_content,
    )
    uploader = object.__new__(YOWordPressUploader)
    uploader.site = "yoldaolmak"
    uploader.base_url = "https://example.com"
    state = {"content_raw": initial_content, "modified": "v1"}
    uploader.fetch_post_context = lambda post_id: dict(state)
    uploader.session = MagicMock()
    uploader.session.post.side_effect = lambda url, **kw: state.update(content_raw=kw["json"]["content"]) or MagicMock()
    uploader.delete_media = MagicMock(return_value={"success": False, "media_id": 2, "error": "MEDIA_IN_USE"})

    first = uploader.remove_managed_media_items(99, [2], delete_attachments=True)
    assert first["success"] is False and first["pending_delete_media_ids"] == [2]

    # Reintroduce media ID 2 into post content while manifest still has managed_ids=set() and pending={2}.
    state["content_raw"] = '<!-- wp:image {"id":2} --><img class="wp-image-2"/><!-- /wp:image -->'
    uploader.delete_media = MagicMock(return_value={"success": True, "media_id": 2})

    retried = uploader.remove_managed_media_items(99, [2], delete_attachments=True)

    assert retried["success"] is False
    assert retried["code"] == "media_still_referenced"
    assert retried["media_ids"] == [2]
    uploader.delete_media.assert_not_called()
    uploader.session.delete.assert_not_called()
    uploader.session.post.assert_called_once()
    manifest = load_post_media_manifest("yoldaolmak", 99)
    assert manifest["expected_media_ids"] == []
    assert manifest["pending_delete_media_ids"] == [2]
