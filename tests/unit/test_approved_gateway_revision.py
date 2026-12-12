"""The caller's approved revision must survive the publisher's fresh reads."""
import pytest
import requests

from src.services.actonet_wp import ActoNetSession


@pytest.fixture
def session(monkeypatch):
    monkeypatch.setenv("ACTONET_URL", "https://gateway.example")
    monkeypatch.setenv("ACTONET_MODEL_TOKEN", "fixture")
    monkeypatch.setenv("PICTOVA_ACTONET_SITE", "yoldaolmak_prod")
    wp = ActoNetSession("https://yoldaolmak.com")
    state = {"version": "a" * 64, "calls": [], "client": "reviewer"}

    def call(name, **kwargs):
        state["calls"].append((name, kwargs))
        if name == "gateway_status":
            return {"ok": True, "photos_bridge": {"caller_client": state["client"]}}
        if name == "wp_read":
            return {"ok": True, "post": {"ID": 7, "post_type": "post"}, "version": state["version"]}
        if kwargs["expected_version"] != state["version"]:
            return {"ok": False, "error_code": "VERSION_CONFLICT"}
        state["version"] = "c" * 64
        return {"ok": True, "post_id": 7}

    monkeypatch.setattr(wp, "_call", call)
    return wp, state


def bind(wp):
    wp.bind_approved_revision(7, "a" * 64, "https://gateway.example/mcp#reviewer@yoldaolmak_prod")


def test_fresh_read_cannot_rebase_approval(session):
    wp, state = session
    bind(wp)
    url = wp.base_url + "/wp-json/wp/v2/posts/7"
    assert wp.get(url + "?context=edit").json()["actonet_version"] == "a" * 64
    state["version"] = "b" * 64
    with pytest.raises(requests.exceptions.RequestException):
        wp.get(url + "?context=edit")
    assert wp.post(url, json={"content": "new"}).status_code == 409
    assert not any(name == "wp_content_write" for name, _ in state["calls"])


def test_race_after_last_read_uses_original_cas(session):
    wp, state = session
    bind(wp)
    url = wp.base_url + "/wp-json/wp/v2/posts/7"
    wp.get(url + "?context=edit")
    state["version"] = "b" * 64
    assert wp.post(url, json={"content": "new"}).json()["code"] == "VERSION_CONFLICT"
    assert state["calls"][-1][1]["expected_version"] == "a" * 64
    assert state["version"] == "b" * 64
    wp.get(url + "?context=edit")
    assert wp.post(url, json={"content": "retry"}).status_code == 409


def test_stable_approval_single_write_and_readback(session):
    wp, state = session
    bind(wp)
    url = wp.base_url + "/wp-json/wp/v2/posts/7"
    wp.get(url + "?context=edit")
    assert wp.post(url, json={"content": "new"}).status_code == 200
    assert wp.get(url + "?context=edit").json()["actonet_version"] == "c" * 64
    assert wp.post(url, json={"content": "again"}).status_code == 409
    assert sum(name == "wp_content_write" for name, _ in state["calls"]) == 1


def test_changed_principal_refused_before_post_read(session):
    wp, state = session
    state["client"] = "different"
    with pytest.raises(ValueError):
        bind(wp)
    assert [name for name, _ in state["calls"]] == ["gateway_status"]
