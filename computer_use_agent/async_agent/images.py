"""One wire representation for current frames, history and file uploads."""


def mime(image: str) -> str:
    # FF D8 FF in base64. Earlier archives and PNG controls stay byte-identical.
    return "image/jpeg" if image.startswith("/9j/") else "image/png"


def image_url(image: str) -> str:
    return f"data:{mime(image)};base64," + image


def image_usage(messages):
    """Count actual base64 payload bytes, excluding the data-URL header."""
    files = current = fallbacks = extra = 0
    for index, message in enumerate(messages):
        parts = message.get("content")
        if not isinstance(parts, list):
            continue
        for part in parts:
            if part["type"] == "file":
                files += 1
            elif part["type"] == "image_url":
                url = part["image_url"].get("url", "")
                if not url.startswith("data:"):
                    continue
                size = len(url) - url.index(",") - 1
                if index == len(messages) - 1:
                    current += size
                else:
                    fallbacks += 1
                    extra += size
    return {
        "current_bytes": current,
        "history_files": files,
        "history_inline": fallbacks,
        "history_inline_bytes": extra,
    }
