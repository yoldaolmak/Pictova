import pytest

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
