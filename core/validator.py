"""IP and domain validation for Host Inject GUI."""
import ipaddress
import re


def validate_ipv4(ip: str) -> bool:
    """Validate IPv4 address (0-255 per octet)."""
    pattern = r"^(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)$"
    return bool(re.match(pattern, ip.strip()))


def validate_ipv6(ip: str) -> bool:
    """
    Validate IPv6 address.
    Supports full, compressed, and mixed notation, and zone IDs (fe80::1%eth0).
    """
    ip = ip.strip()
    if "%" in ip and not re.fullmatch(r"[^%]+%[\w.~-]+", ip):
        return False
    try:
        ipaddress.IPv6Address(ip)
        return True
    except ValueError:
        return False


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

    # Each label separated by dots, one trailing dot allowed
    labels = domain.removesuffix(".").split(".")
    for label in labels:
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
    base_domain = domain[2:]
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
        validate_ip(ip)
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


def parent_domains(domain: str) -> list[str]:
    """Parents of a domain, nearest first: a.b.com -> [b.com, com]."""
    labels = domain.split(".")
    return [".".join(labels[i:]) for i in range(1, len(labels))]


def parse_hosts_entries(lines: list[str]) -> list[dict]:
    """
    Parse hosts file lines into entry dicts, one per domain
    (a hosts line may map several domains to one IP).
    Each entry: {"ip": str, "domain": str, "line": str}
    Comments (also after an entry) and blank lines are skipped.
    """
    entries = []

    for line in lines:
        parts = line.split("#", 1)[0].split()
        for domain in parts[1:]:
            entries.append({"ip": parts[0], "domain": domain, "line": line})

    return entries


def find_queue_conflicts(queue: list[dict], existing: list[dict]) -> list[dict]:
    """
    check_conflicts() for a whole queue; each conflict gets its queue "row".
    Existing entries are indexed, so large hosts files stay fast. For the same
    reason only one "shared_ip" info is reported per queue entry.
    """
    by_domain: dict[str, list[dict]] = {}
    by_parent: dict[str, list[dict]] = {}
    by_ip: dict[str, dict] = {}
    for ex in existing:
        domain = normalize_domain(ex["domain"])
        by_domain.setdefault(domain, []).append(ex)
        by_ip.setdefault(normalize_ip_for_compare(ex["ip"]), ex)
        for parent in parent_domains(domain):
            by_parent.setdefault(parent, []).append(ex)

    conflicts = []
    for row, entry in enumerate(queue):
        if entry.get("comment"):
            continue
        domain = normalize_domain(entry.get("domain") or "")
        candidates = by_domain.get(domain, []) + by_parent.get(domain, [])
        same_ip = by_ip.get(normalize_ip_for_compare(entry.get("ip") or ""))
        if same_ip and same_ip not in candidates:
            candidates.append(same_ip)
        for conflict in check_conflicts(entry, candidates):
            conflict["row"] = row
            conflicts.append(conflict)
    return conflicts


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
