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
TARGETS = {
    "yoldaolmak_prod": "https://yoldaolmak.com",
    "yoldaolmak_staging": "https://staging.yoldaolmak.com",
}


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
    def __init__(self, base_url: str) -> None:
        url = env_str("ACTONET_URL", "").rstrip("/")
        self.url = url if url.endswith("/mcp") else url + "/mcp"
        self.token = env_str("ACTONET_MODEL_TOKEN", "")
        self.site = env_str("PICTOVA_ACTONET_SITE", "yoldaolmak_prod")
        self.confirm_live = env_str("PICTOVA_ACTONET_CONFIRM_LIVE", "") == "1"
        self.base_url = str(base_url or "").rstrip("/")
        if TARGETS.get(self.site) != self.base_url:
            raise ValueError(f"ActoNet target {self.site!r} does not serve {self.base_url!r}")
        self.http = requests.Session()
        self._principal = ""
        self._versions: dict[int, str] = {}  # post id -> version of the last content read
        self._approved_revision: tuple[int, str] | None = None
        self._approved_write_attempted = False

    def bind_approved_revision(self, post_id: int, version: str, principal: str) -> None:
        """Pin the reviewed gateway revision; later reads cannot rebase its authority."""
        if (
            type(post_id) is not int
            or post_id <= 0
            or not isinstance(version, str)
            or not re.fullmatch(r"[a-f0-9]{64}", version)
            or not principal
            or self.principal() != principal
            or self._approved_revision is not None
        ):
            raise ValueError("Invalid or changed approved gateway revision/principal")
        self._approved_revision = (post_id, version)

    def _call(self, name: str, **arguments) -> dict:
        if name != "gateway_status":
            arguments = {"site": self.site, **arguments}
        reply = self.http.post(
            self.url,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}},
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
            message = str(result.get("error", code))
            if result.get("receipt_id"):
                message += f" (ActoNet receipt {result['receipt_id']})"
            return _response(url, 400, {"code": code, "message": message})
        payload = body(result)
        if result.get("receipt_id"):
            payload["actonet_receipt"] = result["receipt_id"]
        return _response(url, 200, payload)

    def principal(self) -> str:
        """Gateway, authenticated client and target this session acts as. No secret."""
        if not self._principal:
            result = self._call("gateway_status")
            client = str((result.get("photos_bridge") or {}).get("caller_client") or "")
            if not result.get("ok") or not client:
                raise ValueError("ActoNet did not identify the caller")
            self._principal = f"{self.url}#{client}@{self.site}"
        return self._principal

    def _route(self, url: str, pattern: str) -> re.Match[str] | None:
        """Match a REST path on this session's own site only."""
        return re.fullmatch(re.escape(self.base_url) + "/wp-json/wp/v2/" + pattern, url)

    def verify(self) -> dict:
        try:
            result = self._call("wp_read", action="list_posts", limit=1)
        except requests.exceptions.RequestException:
            return {"status": "unreachable"}
        return {"status": "ready" if result.get("ok") else "rejected", "transport": "actonet"}

    def get(self, url: str, params: dict | None = None, **kwargs) -> requests.Response:
        match = self._route(url, r"posts/(\d+)(\?context=edit)?")
        # The edit context may arrive in the URL or as a parameter, never both or neither.
        if match and (not params if match[2] else params == {"context": "edit"}):
            wanted = int(match[1])

            def post(result: dict) -> dict:
                row = result["post"]
                if int(row.get("ID") or 0) != wanted or row.get("post_type") != "post":
                    raise requests.exceptions.InvalidJSONError("ActoNet returned a different post")
                observed = str(result.get("version") or "")
                if (
                    self._approved_revision is not None
                    and not self._approved_write_attempted
                    and (wanted, observed) != self._approved_revision
                ):
                    self._versions.pop(wanted, None)
                    raise requests.exceptions.InvalidJSONError("Post differs from the approved gateway revision")
                self._versions[wanted] = observed
                return {
                    "id": wanted,
                    "actonet_version": observed,
                    "status": row.get("post_status", ""),
                    "slug": row.get("post_name", ""),
                    "modified": str(row.get("post_modified", "")).replace(" ", "T"),
                    "modified_gmt": str(row.get("post_modified_gmt", "")).replace(" ", "T"),
                    "title": {"raw": row.get("post_title", ""), "rendered": row.get("post_title", "")},
                    "excerpt": {"raw": row.get("post_excerpt", "")},
                    "content": {"raw": row.get("post_content", "")},
                }

            return self._translate(url, "wp_read", post, action="get_post", post_id=wanted)
        if "/wp-json/" not in url:
            return requests.get(url, params=params, **kwargs)  # public image check, no credential
        raise ValueError("Unsupported WordPress read through ActoNet")

    def post(
        self, url: str, data: bytes | None = None, json: dict | None = None, headers: dict | None = None, **_kwargs
    ) -> requests.Response:
        live = {"confirm_live": self.confirm_live}
        if self._route(url, "media") and data is not None:
            name = re.search(r'filename="([^"]+)"', (headers or {}).get("Content-Disposition", ""))
            return self._translate(
                url,
                "wp_media",
                lambda r: {"id": r["media_id"], "source_url": r["url"]},
                operation="upload",
                filename=safe_filename(name[1] if name else "image.webp"),
                data_base64=base64.b64encode(data).decode(),
                **live,
            )
        media = self._route(url, r"media/(\d+)")
        if media and json is not None and set(json) <= {"title", "alt_text", "caption", "description", "post"}:
            fields = {("post_id" if key == "post" else key): value for key, value in json.items()}
            return self._translate(
                url,
                "wp_media",
                lambda r: {"id": r["media_id"]},
                operation="update",
                media_id=int(media[1]),
                **fields,
                **live,
            )
        post = self._route(url, r"posts/(\d+)")
        if post and json is not None and set(json) == {"content"}:
            # The gateway writes only over the exact state this session last read, once.
            version = self._versions.pop(int(post[1]), "")
            if self._approved_revision is not None:
                if self._approved_write_attempted or (int(post[1]), version) != self._approved_revision:
                    return _response(
                        url,
                        409,
                        {
                            "code": "APPROVED_REVISION_CONFLICT",
                            "message": "Approved revision unavailable or already consumed",
                        },
                    )
                # Consume before the request: a timeout cannot authorize a second write.
                self._approved_write_attempted = True
            if not version:
                message = "Read the post through this session before writing it"
                return _response(url, 400, {"code": "VERSION_REQUIRED", "message": message})
            return self._translate(
                url,
                "wp_content_write",
                lambda r: {"id": r["post_id"]},
                post_id=int(post[1]),
                content=json["content"],
                expected_version=version,
                **live,
            )
        raise ValueError("Unsupported WordPress write through ActoNet")

    def delete(self, url: str, **_kwargs) -> requests.Response:
        media = self._route(url, r"media/(\d+)")
        if not media:
            raise ValueError("Unsupported WordPress delete through ActoNet")
        return self._translate(
            url,
            "wp_media",
            lambda r: {"deleted": True},
            operation="delete",
            media_id=int(media[1]),
            confirm_live=self.confirm_live,
        )
