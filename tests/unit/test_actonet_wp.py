import pytest
import requests

from src.services import actonet_wp
from src.services.wordpress import YOWordPressUploader


@pytest.fixture()
def uploader(monkeypatch):
    monkeypatch.setenv("PICTOVA_WP_TRANSPORT", "actonet")
    monkeypatch.setenv("ACTONET_URL", "https://gateway.example")
    monkeypatch.setenv("ACTONET_MODEL_TOKEN", "test-token")
    monkeypatch.delenv("PICTOVA_ACTONET_CONFIRM_LIVE", raising=False)
    calls, reply = [], {"ok": True, "media_id": 9, "url": "https://x.test/a.webp"}

    def call(self, name, **arguments):
        calls.append((name, arguments))
        return reply

    monkeypatch.setattr(actonet_wp.ActoNetSession, "_call", call)
    return YOWordPressUploader("yoldaolmak"), calls, reply


def test_upload_and_delete_without_password(uploader, tmp_path):
    wp, calls, _ = uploader
    image = tmp_path / "Kapadokya gün doğumu.webp"
    image.write_bytes(b"RIFF0000WEBP")
    assert wp.upload_media(str(image), "t", "a")["media_id"] == 9
    assert calls[0][1]["filename"] == "Kapadokya-gun-dogumu.webp"
    assert [c[1]["operation"] for c in calls] == ["upload", "update"]
    assert calls[0][1]["confirm_live"] is False
    assert wp.delete_media(9)["success"]


def test_gateway_refusal_is_a_failure(uploader):
    wp, _, reply = uploader
    reply.clear()
    reply.update(ok=False, error_code="CONFIRM_LIVE_REQUIRED", error="confirm")
    assert not wp.delete_media(9)["success"]


def test_unlisted_calls_are_refused(uploader):
    wp, calls, _ = uploader
    with pytest.raises(ValueError):
        wp.session.post(wp.base_url + "/wp-json/wp/v2/posts/1", json={"status": "publish"})
    assert not calls


POST_ROW = {"ID": 7, "post_type": "post", "post_status": "draft", "post_name": "", "post_title": "T",
            "post_excerpt": "", "post_content": "<p>x</p>", "post_modified": "2026-11-29 15:56:35",
            "post_modified_gmt": "2026-11-29 12:56:35"}


def test_both_edit_context_forms_return_the_requested_post(uploader):
    wp, calls, reply = uploader
    reply.update(ok=True, post=POST_ROW)
    url = wp.base_url + "/wp-json/wp/v2/posts/7"
    for response in (wp.session.get(url + "?context=edit", timeout=30),
                     wp.session.get(url, params={"context": "edit"}, timeout=30, allow_redirects=False)):
        assert response.status_code == 200
        assert response.json()["id"] == 7 and response.json()["modified"] == "2026-11-29T15:56:35"
    assert [c[1]["post_id"] for c in calls] == [7, 7]


def test_wrong_post_context_or_site_is_refused(uploader):
    wp, _, reply = uploader
    reply.update(ok=True, post=POST_ROW)
    with pytest.raises(requests.exceptions.RequestException):
        wp.session.get(wp.base_url + "/wp-json/wp/v2/posts/8?context=edit")
    for url, params in ((wp.base_url + "/wp-json/wp/v2/posts/7", None),
                        (wp.base_url + "/wp-json/wp/v2/posts/7", {"context": "view"}),
                        ("https://elsewhere.example/wp-json/wp/v2/posts/7", {"context": "edit"})):
        with pytest.raises(ValueError):
            wp.session.get(url, params=params)


def test_target_must_serve_the_configured_site(uploader, monkeypatch):
    monkeypatch.setenv("PICTOVA_ACTONET_SITE", "yoldaolmak_staging")
    with pytest.raises(ValueError):
        YOWordPressUploader("yoldaolmak")


def test_principal_names_the_gateway_caller(uploader):
    wp, calls, reply = uploader
    reply.update(ok=True, photos_bridge={"caller_client": "product-pictovia"})
    assert wp.session.principal() == "https://gateway.example/mcp#product-pictovia@yoldaolmak_prod"
    assert wp.session.principal() and [c[0] for c in calls] == ["gateway_status"]


ORIGINALS = [
    "<!-- wp:paragraph --><p>a</p><!-- /wp:paragraph -->",
    "<!-- wp:paragraph --><p>a</p><!-- /wp:paragraph -->\n",
    '<!-- wp:heading -->\n<h2>One</h2>\n<!-- /wp:heading -->\n<!-- wp:paragraph --><p>a</p><!-- /wp:paragraph -->',
    '  \n<!-- wp:paragraph --><p>a</p><!-- /wp:paragraph -->\n\n<!-- wp:heading -->\n<h2>One</h2>\n<!-- /wp:heading -->\n\n\n<p>b</p>\n\n',
    '<!-- wp:heading -->\n<h2>One</h2>\n<!-- /wp:heading -->',
]


@pytest.mark.parametrize("original", ORIGINALS)
@pytest.mark.parametrize("heading", ["", "One"])
@pytest.mark.parametrize("count", [1, 2])
def test_insert_then_remove_restores_the_exact_content(uploader, original, heading, count):
    wp, _, _ = uploader
    if heading and "<h2>One</h2>" not in original:
        pytest.skip("no heading to anchor to")
    committed = {}
    wp.fetch_post_context = lambda post_id: {"content_raw": original, "modified": "v1"}
    wp._commit_post_content = lambda **kw: committed.update(kw) or {"success": True}
    items = [{"media_id": n, "url": f"https://x.test/{n}.webp", "heading": heading, "heading_level": 2 if heading else 0}
             for n in range(1, count + 1)]
    assert wp.append_media_to_post_content(7, items)["success"]
    placed = committed["new_content"]
    restored, removed = wp._remove_managed_media_blocks(placed, {n for n in range(1, count + 1)})
    assert removed == count and restored == original


def test_content_write_carries_the_version_of_the_last_read_once(uploader):
    wp, calls, reply = uploader
    url = wp.base_url + "/wp-json/wp/v2/posts/7"
    assert wp.session.post(url, json={"content": "new"}).json()["code"] == "VERSION_REQUIRED"
    assert not calls
    reply.update(ok=True, post=POST_ROW, version="a" * 64, post_id=7)
    wp.session.get(url + "?context=edit")
    assert wp.session.post(url, json={"content": "new"}).status_code == 200
    assert calls[-1][0] == "wp_content_write" and calls[-1][1]["expected_version"] == "a" * 64
    assert wp.session.post(url, json={"content": "again"}).status_code == 400
    assert len(calls) == 2
