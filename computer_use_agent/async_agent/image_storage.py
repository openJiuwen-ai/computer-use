"""Authenticated file transfers. Only provider-owned receipts can enter the deletion set."""

import asyncio
import re
from datetime import datetime
from time import time
from uuid import uuid4

import httpx

TTL = 3600
GEMINI = "https://generativelanguage.googleapis.com"
FILES = {
    "deepseek": "https://api.deepseek.com/files",
    "openai": "https://api.openai.com/v1/files",
    "ark": "https://ark.cn-beijing.volces.com/api/v3/files",
    "anthropic": "https://api.anthropic.com/v1/files",
    "gemini": GEMINI + "/v1beta/files",
}

# DashScope signs a private form for the selected model and region. The policy
# is authoritative for the object path, never for an arbitrary destination.
OSS = {
    "dashscope.aliyuncs.com": "https://dashscope-file-mgr.oss-cn-beijing.aliyuncs.com",
    "dashscope-intl.aliyuncs.com": "https://dashscope-file-mgr.oss-ap-southeast-1.aliyuncs.com",
}


def _checked(response, attempt, field="status"):
    attempt[field] = response.status_code
    if field == "status":
        attempt["request_bytes"] = int(response.request.headers.get("Content-Length", 0))
    response.raise_for_status()
    return response


async def _signed_post(http, url, attempt, **kwargs):
    # Construct a fresh request, bypassing all default model headers and cookies.
    request = httpx.Request("POST", url, **kwargs)
    response = await http.send(request, auth=None, follow_redirects=False)
    return _checked(response, attempt)


async def _dashscope(http, provider, raw, attempt):
    host = httpx.URL(provider.endpoint).host
    destination = OSS[host]
    response = await http.get(
        f"https://{host}/api/v1/uploads",
        params={"action": "getPolicy", "model": provider.model},
        headers={"Content-Type": "application/json"},
    )
    policy = _checked(response, attempt, "policy_status").json()["data"]
    folder = policy["upload_dir"].rstrip("/")
    trusted_path = policy["upload_host"].rstrip("/") == destination and re.fullmatch(
        r"dashscope-instant(?:/[a-zA-Z0-9_-]+)+", folder
    )
    if not trusted_path or policy["x_oss_object_acl"] != "private" or policy["x_oss_forbid_overwrite"] != "true":
        raise ValueError("Untrusted temporary storage policy")
    name = uuid4().hex + ".jpeg"
    key = folder + "/" + name
    await _signed_post(
        http,
        destination + "/",
        attempt,
        data={
            "OSSAccessKeyId": policy["oss_access_key_id"],
            "Signature": policy["signature"],
            "policy": policy["policy"],
            "x-oss-object-acl": "private",
            "x-oss-forbid-overwrite": "true",
            "key": key,
            "success_action_status": "200",
        },
        files={"file": (name, raw, "image/jpeg")},
    )
    # The URL expires after 48h. These objects have no Files API deletion ID.
    return "oss://" + key, int(time()) + 48 * 3600


async def _gemini(http, raw, attempt):
    start = GEMINI + "/upload/v1beta/files"
    response = await http.post(
        start,
        json={"file": {"display_name": "screen.jpeg"}},
        headers={
            "X-Goog-Upload-Protocol": "resumable",
            "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(len(raw)),
            "X-Goog-Upload-Header-Content-Type": "image/jpeg",
        },
    )
    url = _checked(response, attempt, "start_status").headers["x-goog-upload-url"]
    if not url.startswith(start + "?") or not httpx.URL(url).params.get("upload_id"):
        raise ValueError("Untrusted resumable session")
    response = await _signed_post(
        http,
        url,
        attempt,
        content=raw,
        headers={"X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize"},
    )
    return response.json()["file"]


def _timestamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("Missing expiry timezone")
    return int(stamp.timestamp())


def _id(backend, info):
    if backend == "gemini":
        name = info["name"]
        if not re.fullmatch(r"files/[a-z0-9-]+", name):
            raise ValueError("Unexpected file name")
        return name[6:]
    fid = info["id"]
    prefix = {"deepseek": "file-api-", "anthropic": "file_"}.get(backend, "file-")
    if not re.fullmatch(prefix + r"[a-zA-Z0-9_-]+", fid):
        raise ValueError("Unexpected file identifier")
    return fid


async def _active(http, backend, fid, info, attempt):
    field = "state" if backend == "gemini" else "status"
    for delay in (0.15, 0.3, 0.6, 1.2):
        if info[field].lower() != "processing":
            break
        await asyncio.sleep(delay)
        response = await http.get(f"{FILES[backend]}/{fid}")
        info = _checked(response, attempt, "poll_status").json()
        if _id(backend, info) != fid:
            raise ValueError("Changed file identifier")
    if info[field].lower() != "active":
        raise ValueError("File not ready")
    return info


async def upload(http, provider, backend, raw, attempt, owned):
    """Return a verified reference and its absolute expiry. May run off the request path."""
    if backend == "dashscope":
        return await _dashscope(http, provider, raw, attempt)
    purpose = "vision" if backend == "openai" else "user_data"
    if backend == "gemini":
        info = await _gemini(http, raw, attempt)
    else:
        if backend == "anthropic":
            data = {"expires_in_seconds": str(TTL)}
        elif backend == "ark":
            # Minimum 24 hours from server receipt, plus a minute for transit.
            data = {"purpose": purpose, "expire_at": str(int(time()) + 86460)}
        else:
            data = {"purpose": purpose, "expires_after[anchor]": "created_at", "expires_after[seconds]": str(TTL)}
        response = await http.post(FILES[backend], data=data, files={"file": ("screen.jpeg", raw, "image/jpeg")})
        info = _checked(response, attempt).json()
    fid = _id(backend, info)
    if fid in owned:
        raise ValueError("Duplicate upload identifier")
    # Retain only the original upload receipt for cleanup even if a later status
    # check fails or the task is cancelled while the service processes the image.
    owned.add(fid)
    if backend in ("ark", "gemini"):
        info = await _active(http, backend, fid, info, attempt)
    if backend == "gemini":
        uri = FILES[backend] + "/" + fid
        if info["uri"] != uri or info["mimeType"] != "image/jpeg" or int(info["sizeBytes"]) != len(raw):
            raise ValueError("Unconfirmed Gemini image")
        return uri, _timestamp(info["expirationTime"])
    if backend == "anthropic":
        if info["size_bytes"] != len(raw) or info["mime_type"] != "image/jpeg":
            raise ValueError("Unconfirmed Anthropic image")
        created, expires = _timestamp(info["created_at"]), _timestamp(info["expires_at"])
    else:
        if info["purpose"] != purpose or info["bytes"] != len(raw) or info.get("status") == "error":
            raise ValueError("Unconfirmed screenshot metadata")
        created = info["created_at"]
        expires = info["expire_at" if backend == "ark" else "expires_at"]
        if not isinstance(created, int) or not isinstance(expires, int):
            raise ValueError("Missing file timestamps")
        attempt["purpose"] = purpose
    if backend != "ark" and expires - created != TTL:
        raise ValueError("Unexpected file lifetime")
    attempt["created_at"] = created
    return fid, expires


async def deleted(http, backend, fid):
    response = await http.delete(f"{FILES[backend]}/{fid}", timeout=3)
    if not response.is_success:
        return False
    if backend == "gemini":
        return True
    body = response.json()
    if backend == "anthropic":
        return body.get("id") == fid and body.get("type") == "file_deleted"
    return body.get("id", fid) == fid and body.get("deleted") is True
