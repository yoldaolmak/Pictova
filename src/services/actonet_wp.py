"""Passwordless WordPress transport through the ActoNet gateway.

Opt in with PICTOVA_WP_TRANSPORT=actonet plus ACTONET_URL and ACTONET_MODEL_TOKEN.
Translates only the REST calls the uploader makes; anything else is refused.
Live production writes also need PICTOVA_ACTONET_CONFIRM_LIVE=1.
"""

from __future__ import annotations

import base64
import json
import re
import unicodedata
from pathlib import Path

import requests

from src.utils.config import env_str

SITE = "yoldaolmak"


def enabled(site: str) -> bool:
    return site == SITE and env_str("PICTOVA_WP_TRANSPORT", "") == "actonet"


def missing_settings() -> list[str]:
    return [name for name in ("ACTONET_URL", "ACTONET_MODEL_TOKEN") if not env_str(name, "")]


def safe_filename(name: str) -> str:
    stem, suffix = Path(name).stem, Path(name).suffix.lower()
    stem = unicodedata.normalize("NFKD", stem.replace("ı", "i")).encode("ascii", "ignore").decode()
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", stem).strip("-_")[:80] or "image"
    return stem + suffix


def _response(url: str, status: int, body: dict) -> requests.Response:
    response = requests.Response()
    response.url, response.status_code, response.encoding = url, status, "utf-8"
    response._content = json.dumps(body).encode()
    return response


class ActoNetSession:
    def __init__(self) -> None:
        url = env_str("ACTONET_URL", "").rstrip("/")
        self.url = url if url.endswith("/mcp") else url + "/mcp"
        self.token = env_str("ACTONET_MODEL_TOKEN", "")
        self.site = env_str("PICTOVA_ACTONET_SITE", "yoldaolmak_prod")
        self.confirm_live = env_str("PICTOVA_ACTONET_CONFIRM_LIVE", "") == "1"
        self.http = requests.Session()

    def _call(self, name: str, **arguments) -> dict:
        reply = self.http.post(
            self.url,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                  "params": {"name": name, "arguments": {"site": self.site, **arguments}}},
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json, text/event-stream"},
            timeout=180,
            allow_redirects=False,
        )
        reply.raise_for_status()
        try:
            result = reply.json()["result"]["structuredContent"]
        except (ValueError, KeyError, TypeError):
            raise requests.exceptions.InvalidJSONError("ActoNet returned no tool result") from None
        return result

    def _translate(self, url: str, name: str, body, **arguments) -> requests.Response:
        result = self._call(name, **arguments)
        if not result.get("ok"):
            code = str(result.get("error_code", "ACTONET_FAILED"))
            return _response(url, 400, {"code": code, "message": str(result.get("error", code))})
        return _response(url, 200, body(result))

    def verify(self) -> dict:
        try:
            result = self._call("wp_read", action="list_posts", limit=1)
        except requests.exceptions.RequestException:
            return {"status": "unreachable"}
        return {"status": "ready" if result.get("ok") else "rejected", "transport": "actonet"}

    def get(self, url: str, **kwargs) -> requests.Response:
        match = re.search(r"/wp-json/wp/v2/posts/(\d+)\?context=edit$", url)
        if match:
            def post(result: dict) -> dict:
                row = result["post"]
                return {
                    "status": row.get("post_status", ""),
                    "slug": row.get("post_name", ""),
                    "modified": str(row.get("post_modified", "")).replace(" ", "T"),
                    "modified_gmt": str(row.get("post_modified_gmt", "")).replace(" ", "T"),
                    "title": {"raw": row.get("post_title", ""), "rendered": row.get("post_title", "")},
                    "excerpt": {"raw": row.get("post_excerpt", "")},
                    "content": {"raw": row.get("post_content", "")},
                }
            return self._translate(url, "wp_read", post, action="get_post", post_id=int(match[1]))
        if "/wp-json/" not in url:
            return requests.get(url, **kwargs)  # public image check, no credential
        raise ValueError("Unsupported WordPress read through ActoNet")

    def post(self, url: str, data: bytes | None = None, json: dict | None = None,
             headers: dict | None = None, **_kwargs) -> requests.Response:
        live = {"confirm_live": self.confirm_live}
        if url.endswith("/wp-json/wp/v2/media") and data is not None:
            name = re.search(r'filename="([^"]+)"', (headers or {}).get("Content-Disposition", ""))
            return self._translate(
                url, "wp_media", lambda r: {"id": r["media_id"], "source_url": r["url"]},
                operation="upload", filename=safe_filename(name[1] if name else "image.webp"),
                data_base64=base64.b64encode(data).decode(), **live)
        media = re.search(r"/wp-json/wp/v2/media/(\d+)$", url)
        if media and json is not None and set(json) <= {"title", "alt_text", "caption", "description", "post"}:
            fields = {("post_id" if key == "post" else key): value for key, value in json.items()}
            return self._translate(url, "wp_media", lambda r: {"id": r["media_id"]},
                                   operation="update", media_id=int(media[1]), **fields, **live)
        post = re.search(r"/wp-json/wp/v2/posts/(\d+)$", url)
        if post and json is not None and set(json) == {"content"}:
            return self._translate(url, "wp_content_write", lambda r: {"id": r["post_id"]},
                                   post_id=int(post[1]), content=json["content"], **live)
        raise ValueError("Unsupported WordPress write through ActoNet")

    def delete(self, url: str, **_kwargs) -> requests.Response:
        media = re.search(r"/wp-json/wp/v2/media/(\d+)$", url)
        if not media:
            raise ValueError("Unsupported WordPress delete through ActoNet")
        return self._translate(url, "wp_media", lambda r: {"deleted": True},
                               operation="delete", media_id=int(media[1]), confirm_live=self.confirm_live)
