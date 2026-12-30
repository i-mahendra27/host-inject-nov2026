"""Import hosts entries from a remote URL (HTTPS only).

Fetches a hosts-style file over HTTPS and converts it into queue entries.
Pure logic, no Qt dependency.
"""
import urllib.error
import urllib.request
from urllib.parse import urlparse

from core.validator import validate_domain, validate_ip

DEFAULT_TIMEOUT = 30

# Hosts files used for adblocking map domains to these addresses
BLOCKED_IPS = ("0.0.0.0", "127.0.0.1")


class UrlImportError(Exception):
    """Raised when a URL cannot be validated, fetched, or parsed."""


def is_http_url(url: str) -> bool:
    """True if URL uses plain HTTP (rejected - HTTPS required)."""
    return urlparse((url or "").strip()).scheme.lower() == "http"


def validate_url(url: str) -> tuple[bool, str]:
    """
    Validate URL format and scheme.
    Returns (ok, message) - message is empty when ok.
    """
    url = (url or "").strip()
    if not url:
        return False, "URL is empty"

    parsed = urlparse(url)
    scheme = parsed.scheme.lower()

    if scheme == "http":
        return False, "HTTP is rejected - use HTTPS"
    if scheme != "https":
        return False, "Invalid URL - must start with https://"
    if not parsed.netloc:
        return False, "Invalid URL - missing host"

    return True, ""


def parse_hosts_content(content: str) -> list[dict]:
    """
    Parse hosts file content into entry dicts.
    Handles StevenBlack style files: "0.0.0.0 domain.com" / "127.0.0.1 domain.com".
    Comments, blank lines and unrelated addresses are skipped.
    """
    entries: list[dict] = []
    seen: set[tuple[str, str]] = set()

    for raw_line in content.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue

        parts = line.split()
        if len(parts) < 2:
            continue

        ip = parts[0]
        if ip not in BLOCKED_IPS or not validate_ip(ip):
            continue

        for domain in parts[1:]:
            domain = domain.strip().lower()
            if not validate_domain(domain):
                continue
            key = (ip, domain)
            if key in seen:
                continue
            seen.add(key)
            entries.append({
                "ip": ip,
                "domain": domain,
                "command": False,
                "tag": None,
            })

    return entries


def fetch_hosts_from_url(url: str, timeout: int = DEFAULT_TIMEOUT) -> list[dict]:
    """
    Download a hosts file and return parsed entries.
    Redirects (HTTP 301/302) are followed by urllib's default handler.
    Raises UrlImportError on any validation, network, or HTTP failure.
    """
    ok, message = validate_url(url)
    if not ok:
        raise UrlImportError(message)

    request = urllib.request.Request(
        (url or "").strip(),
        headers={"User-Agent": "HostInject/1.0"},
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            content = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        raise UrlImportError(f"Server returned HTTP {e.code}") from e
    except urllib.error.URLError as e:
        if isinstance(e.reason, TimeoutError):
            raise UrlImportError(f"Timeout after {timeout}s") from e
        raise UrlImportError(f"Network error: {e.reason}") from e
    except TimeoutError as e:
        raise UrlImportError(f"Timeout after {timeout}s") from e
    except OSError as e:
        raise UrlImportError(f"Network error: {e}") from e

    return parse_hosts_content(content)
