"""IP and domain validation for Host Inject GUI."""
import re


def validate_ipv4(ip: str) -> bool:
    """Validate IPv4 address (0-255 per octet)."""
    pattern = r"^(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)$"
    return bool(re.match(pattern, ip.strip()))


def validate_ipv6(ip: str) -> bool:
    """
    Validate IPv6 address.
    Supports full, compressed, and mixed notation.
    Handles ::1 (localhost), :: (unspecified), link-local prefixes.
    """
    ip = ip.strip()
    if not ip:
        return False

    # Handle special cases
    if ip in ("::1", "::", "::0"):
        return True

    # Handle link-local and other prefixes with zone IDs (strip zone)
    if "%" in ip:
        ip = ip.split("%")[0]

    # Handle IPv4-mapped IPv6 (::ffff:192.168.1.1)
    if "::ffff:" in ip.lower():
        # Extract IPv4 part and validate it
        parts = ip.lower().split("::ffff:")
        if len(parts) == 2 and validate_ipv4(parts[1]):
            return True
        return False

    # Count colons
    colon_count = ip.count("::")
    if colon_count > 1:
        return False

    # Expand compressed form for validation
    if "::" in ip:
        parts = ip.split("::")
        if len(parts) == 2:
            left_parts = parts[0].split(":") if parts[0] else []
            right_parts = parts[1].split(":") if parts[1] else []

            # Total parts should be 8 or less
            if len(left_parts) + len(right_parts) > 8:
                return False

            # Fill missing parts with zeros
            missing = 8 - len(left_parts) - len(right_parts)
            expanded = left_parts + ["0"] * missing + right_parts
        else:
            return False
    else:
        expanded = ip.split(":")

    # Must have exactly 8 parts
    if len(expanded) != 8:
        return False

    # Validate each part
    for part in expanded:
        # Allow empty parts if they're part of valid compression
        if part == "":
            continue
        try:
            # Each part is 0-FFFF (0-65535)
            val = int(part, 16)
            if val < 0 or val > 0xFFFF:
                return False
        except ValueError:
            return False

    return True


def normalize_ipv6(ip: str) -> str:
    """
    Normalize IPv6 to full expanded form for comparison.
    ::1 -> 0000:0000:0000:0000:0000:0000:0000:0001
    2001:db8::1 -> 2001:0db8:0000:0000:0000:0000:0000:0001
    """
    ip = ip.strip()
    if not ip:
        return ""

    # Handle special cases
    if ip == "::":
        return "::"
    if ip == "::1":
        return "::1"

    # Handle zone ID (strip it for normalization)
    if "%" in ip:
        ip = ip.split("%")[0]

    # Expand compressed form
    if "::" in ip:
        parts = ip.split("::")
        if len(parts) == 2:
            left_parts = parts[0].split(":") if parts[0] else []
            right_parts = parts[1].split(":") if parts[1] else []
            missing = 8 - len(left_parts) - len(right_parts)
            expanded = left_parts + ["0"] * missing + right_parts
        else:
            return ip
    else:
        expanded = ip.split(":")

    # Normalize each part to 4 hex chars, lowercase
    normalized_parts = []
    for part in expanded:
        if part == "":
            normalized_parts.append("0000")
        else:
            normalized_parts.append(part.lower().zfill(4))

    return ":".join(normalized_parts)


def get_ip_type(ip: str) -> str:
    """
    Auto-detect IP type from format.
    Returns 'ipv4', 'ipv6', or 'unknown'.
    """
    ip = ip.strip()
    if not ip:
        return "unknown"
    if validate_ipv4(ip):
        return "ipv4"
    if validate_ipv6(ip):
        return "ipv6"
    return "unknown"


def validate_ip(ip: str) -> bool:
    """Validate IP address (IPv4 or IPv6)."""
    return validate_ipv4(ip) or validate_ipv6(ip)


def validate_domain(domain: str) -> bool:
    """
    Validate domain per RFC 1123.
    - Labels: letters, digits, hyphen
    - Hyphen cannot be at start/end of label
    - Max 63 chars per label, 253 total
    """
    domain = domain.strip()
    if not domain or len(domain) > 253:
        return False

    # Each label separated by dots
    labels = domain.split(".")
    for label in labels:
        if not label:
            continue  # Allow empty for leading/trailing dot
        if len(label) > 63:
            return False
        if not re.match(r"^[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?$", label):
            return False
    return True


def is_duplicate(entry: dict, existing_lines: list[str]) -> bool:
    """
    Check if IP\\tdomain already exists in hosts file.
    entry: {"ip": "127.0.0.1", "domain": "example.local"}
    """
    ip = entry.get("ip", "").strip()
    domain = entry.get("domain", "").strip().lower()
    target = f"{ip}\t{domain}".lower()

    for line in existing_lines:
        stripped = line.strip().lower()
        if stripped == target:
            return True
        # Also check without tab
        if stripped == f"{ip.lower()} {domain}":
            return True
    return False


def validate_wildcard_domain(domain: str) -> bool:
    """
    Validate wildcard domain pattern (single asterisk prefix).
    Supports *.example.com pattern.
    The non-wildcard part must be a valid domain.
    """
    domain = domain.strip()
    if not domain:
        return False

    # Must start with *.
    if not domain.startswith("*."):
        return False

    # Must be exactly one * prefix
    if domain.count("*") != 1:
        return False

    # Remove the * prefix and validate the rest
    base_domain = domain[1:]  # Keep the dot
    return validate_domain(base_domain)


def is_valid_entry(entry) -> bool:
    """
    Check a queue entry from an external source (e.g. a profile file).
    Line breaks are rejected: they would add extra lines to the hosts file.
    """
    if not isinstance(entry, dict):
        return False

    for key in ("comment", "tag"):
        text = entry.get(key) or ""
        if not isinstance(text, str) or len(text.splitlines()) > 1:
            return False
    if entry.get("comment"):
        return True

    ip, domain = entry.get("ip"), entry.get("domain")
    if not isinstance(ip, str) or not isinstance(domain, str):
        return False
    return (
        len(ip.split()) == 1 and validate_ip(ip)
        and (validate_domain(domain) or validate_wildcard_domain(domain))
    )


def normalize_domain(domain: str) -> str:
    """Lowercase domain and strip trailing dot."""
    return domain.strip().lower().rstrip(".")


def normalize_ip_for_compare(ip: str) -> str:
    """Normalize IP for comparison (IPv6 expanded form, lowercase)."""
    ip = ip.strip().lower()
    if not ip:
        return ""
    if ":" in ip:
        return normalize_ipv6(ip)
    return ip


def is_subdomain(child: str, parent: str) -> bool:
    """True if child domain is a strict subdomain of parent domain."""
    c = normalize_domain(child)
    p = normalize_domain(parent)
    if not c or not p or c == p:
        return False
    return c.endswith("." + p)


def parse_hosts_entries(lines: list[str]) -> list[dict]:
    """
    Parse hosts file lines into entry dicts.
    Each entry: {"ip": str, "domain": str, "line": str}
    Comment and blank lines are skipped.
    """
    entries = []

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) < 2:
            continue
        entries.append({
            "ip": parts[0],
            "domain": parts[1],
            "line": line,
        })

    return entries


def check_conflicts(new_entry: dict, existing: list[dict]) -> list[dict]:
    """
    Detect conflicts between a new entry and existing hosts entries.
    existing: list of dicts from parse_hosts_entries().

    Conflict types:
      - domain_ip: same domain, different IP (error severity)
      - ip_domain: same IP, different domain
          - subtype "subdomain": domains are in parent/child relation (error)
          - subtype "shared_ip": unrelated domains share the IP (info)

    Returns list of conflict dicts with message and suggested resolution.
    """
    conflicts = []

    new_ip = normalize_ip_for_compare(new_entry.get("ip") or "")
    new_domain = normalize_domain(new_entry.get("domain") or "")

    if not new_domain:
        return conflicts

    for entry in existing:
        ex_ip = normalize_ip_for_compare(entry.get("ip") or "")
        ex_domain = normalize_domain(entry.get("domain") or "")

        if not ex_domain:
            continue

        if ex_domain == new_domain:
            if ex_ip == new_ip:
                # Duplicate mapping, not a conflict (see check_duplicates)
                continue
            conflicts.append({
                "type": "domain_ip",
                "severity": "error",
                "existing_ip": ex_ip,
                "existing_domain": ex_domain,
                "new_ip": new_ip,
                "new_domain": new_domain,
                "message": f"{new_domain} already maps to {ex_ip}, new entry maps it to {new_ip}",
                "resolution": f"Replace existing {ex_ip} with {new_ip} for {new_domain}",
                "overwritable": True,
            })
        elif ex_ip == new_ip:
            if is_subdomain(ex_domain, new_domain):
                conflicts.append({
                    "type": "ip_domain",
                    "subtype": "subdomain",
                    "severity": "error",
                    "existing_ip": ex_ip,
                    "existing_domain": ex_domain,
                    "new_ip": new_ip,
                    "new_domain": new_domain,
                    "message": (
                        f"{ex_ip} used for both {ex_domain} and {new_domain} "
                        f"(subdomain conflict)"
                    ),
                    "resolution": f"Override: keep {new_domain}, drop more specific {ex_domain}",
                    "overwritable": True,
                })
            else:
                conflicts.append({
                    "type": "ip_domain",
                    "subtype": "shared_ip",
                    "severity": "info",
                    "existing_ip": ex_ip,
                    "existing_domain": ex_domain,
                    "new_ip": new_ip,
                    "new_domain": new_domain,
                    "message": f"IP {ex_ip} is already used by {ex_domain}",
                    "resolution": "Use a different IP or keep both mappings",
                    "overwritable": False,
                })

    return conflicts
