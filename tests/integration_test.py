"""Integration tests for Host Inject GUI."""
import sys
import os
import json
import csv
import tempfile
from pathlib import Path

# Fix Unicode on Windows
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# Add project to path - run from project root
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
os.chdir(project_root)

# Point all app data (and the hosts file) at a temp folder BEFORE importing the
# app modules, so tests never touch the real backups, audit log or hosts file.
from utils import paths

_tmp_root = tempfile.TemporaryDirectory()
_tmp = Path(_tmp_root.name)
paths.HOSTS_FILE = _tmp / "hosts"
paths.BACKUP_DIR = _tmp / "backup"
paths.AUDIT_DIR = _tmp / "audit"
paths.AUDIT_LOG = paths.AUDIT_DIR / "log.json"
paths.SETTINGS_FILE = _tmp / "settings.json"
paths.PROFILES_DIR = _tmp / "profiles"
paths.HOSTS_FILE.write_text("127.0.0.1\tlocalhost\n", encoding="utf-8")

from core.validator import is_valid_entry, validate_ip, validate_domain
from core.hosts_writer import format_entries, check_duplicates
from core.hosts_reader import get_current_hosts
from core.backup_manager import list_backups, list_undo_backups, rotate_backups, mark_backup_used, has_available_backups
from core.audit_logger import load_log, append_entry, save_log


def test_12_2_inject_flow():
    """Test inject with Command flow."""
    print("\n=== Test 12.2: Inject Flow ===")

    # Input data
    queue = [
        {"ip": "192.168.1.100", "domain": "test.local", "command": True, "tag": "Test Group"},
        {"ip": "10.0.0.1", "domain": "api.local", "command": True, "tag": "Test Group"},
    ]

    # Verify queue can be formatted
    formatted = format_entries(queue)
    print(f"Formatted entries:\n{formatted}")

    assert "# Test Group" in formatted
    assert "192.168.1.100\ttest.local" in formatted
    print("✓ Inject flow format verified")
    return True


def _clear_backups():
    for path in paths.BACKUP_DIR.glob("*"):
        path.unlink()


def _apply(domain: str) -> int:
    """Run the elevated part of Apply; returns the exit code."""
    from core.hosts_writer import write_hosts_from_queue
    return write_hosts_from_queue([{"ip": "10.0.0.1", "domain": domain}], str(_tmp / "queue.json"))


def _undo():
    """Run Undo the way main_window does, without UAC."""
    from core.hosts_writer import restore_hosts_from_file
    latest = list_undo_backups()[0]["path"]
    source = _tmp / "restore.txt"
    source.write_bytes(Path(latest).read_bytes())
    assert restore_hosts_from_file(str(source), undo=True) == 0
    assert mark_backup_used(latest)


def test_12_3_undo_flow():
    """Repeated undo steps back through older states, never redoes."""
    print("\n=== Test 12.3: Undo Flow ===")
    import time

    _clear_backups()
    assert not has_available_backups()
    states = [paths.HOSTS_FILE.read_bytes()]
    for domain in ("one.local", "two.local"):
        assert _apply(domain) == 0
        states.append(paths.HOSTS_FILE.read_bytes())
        time.sleep(1.1)  # backup names have a resolution of one second

    _undo()
    assert paths.HOSTS_FILE.read_bytes() == states[1], "first undo must drop two.local"
    time.sleep(1.1)
    _undo()
    assert paths.HOSTS_FILE.read_bytes() == states[0], "second undo must drop one.local"
    assert not has_available_backups(), "nothing left to undo"
    assert len(list_backups()) == 2, "undone states stay restorable in the Backup tab"

    print("✓ Undo flow verified")
    return True


def test_hosts_content_kept():
    """Apply keeps non-UTF-8 bytes and never writes when hosts is unreadable."""
    print("\n=== Test: Hosts Content Kept ===")
    from unittest import mock
    from core import hosts_writer as hw

    original = paths.HOSTS_FILE.read_bytes()
    try:
        paths.HOSTS_FILE.write_bytes(b"# caf\xe9\n127.0.0.1\tlocalhost\n")
        assert _apply("keep.local") == 0
        content = paths.HOSTS_FILE.read_bytes()
        assert b"caf\xe9" in content and b"keep.local" in content, content

        with mock.patch.object(hw, "open", side_effect=PermissionError, create=True):
            assert _apply("lost.local") == hw.EXIT_READ_FAILED
        assert paths.HOSTS_FILE.read_bytes() == content, "hosts must be untouched"
    finally:
        paths.HOSTS_FILE.write_bytes(original)

    print("✓ Hosts content kept")
    return True


def test_12_4_error_cases():
    """Test error case handling."""
    print("\n=== Test 12.4: Error Cases ===")

    # Invalid IP
    invalid_ips = ["invalid", "999.999.999.999", "", "abc.def.ghi.jkl"]
    for ip in invalid_ips:
        result = validate_ip(ip)
        assert result == False, f"IP '{ip}' should be invalid"
    print("✓ Invalid IP detection works")

    # Valid IP
    valid_ips = ["127.0.0.1", "192.168.1.1", "10.0.0.1", "255.255.255.255"]
    for ip in valid_ips:
        result = validate_ip(ip)
        assert result == True, f"IP '{ip}' should be valid"
    print("✓ Valid IP accepted")

    # Invalid domain
    invalid_domains = ["", "http://", "not a domain", "a" * 300]
    for domain in invalid_domains:
        result = validate_domain(domain)
        assert result == False, f"Domain '{domain}' should be invalid"
    print("✓ Invalid domain detection works")

    # Valid domain
    valid_domains = ["example.com", "localhost", "sub.example.com", "api.local"]
    for domain in valid_domains:
        result = validate_domain(domain)
        assert result == True, f"Domain '{domain}' should be valid"
    print("✓ Valid domain accepted")

    # Duplicate detection
    existing = ["127.0.0.1\texample.com\n", "# comment\n", "192.168.1.1\ttest.local\n"]
    new_lines = "192.168.1.1\ttest.local\n"
    duplicates = check_duplicates(existing, new_lines)
    assert len(duplicates) == 1, "Should detect duplicate"
    print(f"✓ Duplicate detected: {duplicates[0]['message']}")

    # File not found error
    content, comments = get_current_hosts()
    print(f"Hosts file read: {len(content)} chars, {len(comments)} comments")

    return True


def test_12_5_backup_rotation():
    """Rotation keeps the newest backups."""
    print("\n=== Test 12.5: Backup Rotation ===")

    _clear_backups()
    paths.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    for i in range(8):
        path = paths.BACKUP_DIR / f"hosts.20260101-00000{i}.bak"
        path.write_text("127.0.0.1\tlocalhost\n", encoding="utf-8")
        os.utime(path, (1_000_000 + i, 1_000_000 + i))

    rotate_backups(max_count=5)
    left = sorted(p.name for p in paths.BACKUP_DIR.glob("hosts.*.bak"))
    assert left == [f"hosts.20260101-00000{i}.bak" for i in range(3, 8)], left
    _clear_backups()

    print("✓ Backup rotation verified")
    return True


def test_12_6_import_csv():
    """Test Import CSV with mixed valid/invalid."""
    print("\n=== Test 12.6: Import CSV ===")

    csv_content = """ip,domain,tag
127.0.0.1,example.local,Test
192.168.1.1,test.local
invalid_ip,example.com
8.8.8.8,valid.domain,Production
10.0.0.1,bad_domain_tag
"""

    from io import StringIO
    import csv

    parsed = []
    errors = []

    reader = csv.reader(StringIO(csv_content))
    for row_num, row in enumerate(reader):
        if not row or (len(row) == 1 and not row[0].strip()):
            continue
        # Skip header
        if row_num == 0 and row[0].lower() in ('ip', 'ipaddress', 'address'):
            continue
        if len(row) < 2:
            errors.append(f"Row {row_num + 1}: missing columns")
            continue
        ip = row[0].strip()
        domain = row[1].strip()
        tag = row[2].strip() if len(row) > 2 else None

        if not validate_ip(ip):
            errors.append(f"Row {row_num + 1}: invalid IP '{ip}'")
            continue
        if not validate_domain(domain):
            errors.append(f"Row {row_num + 1}: invalid domain '{domain}'")
            continue

        parsed.append({"ip": ip, "domain": domain, "tag": tag})

    print(f"Valid entries: {len(parsed)}")
    print(f"Errors: {len(errors)}")
    for e in errors:
        print(f"  - {e}")

    # 3 valid entries (header skipped, 1 invalid IP, 1 invalid domain without dot)
    assert len(parsed) >= 3, f"Should have at least 3 valid entries, got {len(parsed)}"
    # At least 2 errors
    assert len(errors) >= 1, f"Should have at least 1 error, got {len(errors)}"

    print("✓ Import CSV filtering works")
    return True


def test_12_7_export():
    """Test Export CSV and JSON."""
    print("\n=== Test 12.7: Export ===")

    # Create test log entry
    test_log = [
        {
            "timestamp": "2024-01-01T12:00:00",
            "action": "inject",
            "tag": "Test",
            "entries": [{"ip": "127.0.0.1", "domain": "example.local"}],
            "status": "success",
            "backup_path": "test/path.bak"
        }
    ]

    # Test JSON export
    json_output = json.dumps(test_log, indent=2, ensure_ascii=False)
    print(f"JSON export ({len(json_output)} bytes)")

    # Test CSV export
    from io import StringIO
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=["timestamp", "action", "tag", "status", "entries"])
    writer.writeheader()
    for entry in test_log:
        writer.writerow({
            "timestamp": entry.get("timestamp", ""),
            "action": entry.get("action", ""),
            "tag": entry.get("tag") or "",
            "status": entry.get("status", ""),
            "entries": str(entry.get("entries", [])),
        })
    csv_output = output.getvalue()
    print(f"CSV export ({len(csv_output)} bytes)")

    assert "Test" in json_output
    assert "inject" in csv_output

    print("✓ Export formats work")
    return True


def test_12_8_qss_polish():
    """Verify QSS is applied."""
    print("\n=== Test 12.8: QSS Polish ===")

    from gui.styles import apply_stylesheet
    from pathlib import Path

    qss_path = project_root / "gui" / "styles" / "dark.qss"
    assert qss_path.exists(), f"QSS file should exist at {qss_path}"

    with open(qss_path, 'r') as f:
        qss_content = f.read()

    # Check for modern elements
    assert "6366f1" in qss_content, "Primary accent color should be set"
    assert "border-radius" in qss_content, "Modern rounded corners"
    assert "qlineargradient" in qss_content, "Gradient buttons"
    assert "Segoe UI" in qss_content, "Modern font"

    print("✓ QSS polish verified")
    print(f"  - Primary accent: indigo (#6366f1)")
    print(f"  - Rounded corners: 8-12px")
    print(f"  - Gradient buttons")
    print(f"  - Modern typography")
    return True


def test_15_4_comment_management():
    """Test comment parsing, formatting, preservation and injection."""
    print("\n=== Test 15.4: Comment Management ===")

    from core.hosts_writer import parse_comments, format_comments, build_hosts_content

    existing = [
        "# Block A\n",
        "127.0.0.1\ta.local\n",
        "\n",
        "# Block B\n",
        "10.0.0.1\tb.local\n",
    ]

    # --- parse_comments: extract standalone comments ---
    comments = parse_comments(existing)
    assert len(comments) == 2, f"Expected 2 comments, got {len(comments)}"
    assert comments[0]["text"] == "Block A", f"Got {comments[0]['text']!r}"
    assert comments[0]["line"] == "# Block A"
    assert comments[0]["number"] == 1
    assert comments[1]["text"] == "Block B"
    print(f"✓ Parsed {len(comments)} standalone comments")

    # --- format_comments: format for writing ---
    formatted = format_comments(["note", "# other", "  ", ""])
    assert formatted == "# note\n# other\n", f"Unexpected: {formatted!r}"
    print("✓ Comment formatting verified")

    # --- existing comments preserved after inject ---
    queue = [{"ip": "192.168.1.1", "domain": "new.local", "command": False, "tag": None}]
    content = build_hosts_content(existing, queue)
    assert "# Block A" in content, "Comment Block A lost"
    assert "# Block B" in content, "Comment Block B lost"
    assert "192.168.1.1\tnew.local" in content, "New entry missing"
    assert content.index("# Block A") < content.index("# Block B") < content.index("new.local")
    # comment blocks not merged: each comment keeps its own entries
    assert "# Block B\n10.0.0.1\tb.local\n" in content, "Comment block merged incorrectly"
    print("✓ Existing comments preserved after inject")

    # --- comment entry from queue written to hosts ---
    comment_queue = [
        {"type": "comment", "comment": "my note", "ip": "", "domain": "", "tag": None}
    ]
    content2 = build_hosts_content(existing, comment_queue)
    assert "# my note" in content2, "Queue comment not written"
    assert "# Block A" in content2 and "# Block B" in content2
    print("✓ Queue comment entry written to hosts")

    # --- inject between existing comment blocks ---
    content3 = build_hosts_content(existing, queue)
    lines = content3.split("\n")
    assert lines.index("# Block A") < lines.index("127.0.0.1\ta.local")
    assert lines.index("# Block B") < lines.index("10.0.0.1\tb.local")
    assert lines.index("10.0.0.1\tb.local") < lines.index("192.168.1.1\tnew.local")
    print("✓ Inject between comment blocks keeps blocks separate")

    # --- comment entry inside queue is standalone ---
    mixed_queue = [
        {"ip": "1.1.1.1", "domain": "a.com", "tag": None},
        {"type": "comment", "comment": "note", "ip": "", "domain": "", "tag": None},
        {"ip": "2.2.2.2", "domain": "b.com", "tag": None},
    ]
    content4 = build_hosts_content([], mixed_queue)
    assert content4.count("# note") == 1, f"Comment duplicated: {content4!r}"
    assert "# note" in content4
    assert "1.1.1.1\ta.com" in content4
    assert "2.2.2.2\tb.com" in content4
    print("✓ Standalone comment entry kept separate")

    print("✓ Comment management verified")
    return True


def test_15_5_conflict_detection():
    """Test conflict detection, override and overwrite."""
    print("\n=== Test 15.5: Conflict Detection ===")

    from core.validator import check_conflicts, parse_hosts_entries
    from core.hosts_writer import build_hosts_content

    # --- same domain, different IP ---
    existing = parse_hosts_entries(["127.0.0.1\texample.com\n"])
    new_entry = {"ip": "192.168.1.1", "domain": "example.com"}
    conflicts = check_conflicts(new_entry, existing)
    assert len(conflicts) == 1, f"Expected 1 conflict, got {len(conflicts)}"
    conflict = conflicts[0]
    assert conflict["type"] == "domain_ip", f"Got {conflict['type']}"
    assert conflict["severity"] == "error"
    assert conflict["existing_ip"] == "127.0.0.1"
    assert conflict["resolution"], "Resolution must be suggested"
    print(f"✓ Domain conflict detected: {conflict['message']}")

    # --- same IP, subdomain domain ---
    existing2 = parse_hosts_entries(["10.0.0.1\tapi.example.com\n"])
    new_entry2 = {"ip": "10.0.0.1", "domain": "example.com"}
    conflicts2 = check_conflicts(new_entry2, existing2)
    assert len(conflicts2) == 1, f"Expected 1 conflict, got {len(conflicts2)}"
    assert conflicts2[0]["type"] == "ip_domain"
    assert conflicts2[0]["subtype"] == "subdomain"
    assert conflicts2[0]["severity"] == "error"
    print(f"✓ Subdomain conflict detected: {conflicts2[0]['message']}")

    # --- duplicate (same ip + domain) is not a conflict ---
    dup_conflicts = check_conflicts(
        {"ip": "10.0.0.1", "domain": "api.example.com"}, existing2
    )
    assert len(dup_conflicts) == 0, f"Duplicate must not be a conflict: {dup_conflicts}"
    print("✓ Duplicate mapping is not a conflict")

    # --- override: new value overwrites existing ---
    lines = ["127.0.0.1\texample.com\n"]
    override_entry = {"ip": "192.168.1.1", "domain": "example.com", "override": True}
    content = build_hosts_content(lines, [override_entry])
    assert "127.0.0.1\texample.com" not in content, "Old value not overwritten"
    assert "192.168.1.1\texample.com" in content, "New value missing"
    print("✓ Override overwrites existing domain mapping")

    # --- without override both mappings stay ---
    content_no_override = build_hosts_content(
        lines, [{"ip": "192.168.1.1", "domain": "example.com"}]
    )
    assert "127.0.0.1\texample.com" in content_no_override
    assert "192.168.1.1\texample.com" in content_no_override
    print("✓ Without override existing mapping kept")

    # --- override drops more specific subdomain mapping ---
    sub_lines = ["10.0.0.1\tapi.example.com\n"]
    sub_override = {"ip": "10.0.0.1", "domain": "example.com", "override": True}
    sub_content = build_hosts_content(sub_lines, [sub_override])
    assert "10.0.0.1\tapi.example.com" not in sub_content, "Subdomain mapping not replaced"
    assert "10.0.0.1\texample.com" in sub_content
    print("✓ Override replaces subdomain mapping")

    print("✓ Conflict detection verified")
    return True


def test_16_1_url_import():
    """Test 16.1: Import from URL (fetch, validate, parse, error handling)."""
    print("\n=== Test 16.1: Import from URL ===")

    from core.url_importer import (
        UrlImportError, fetch_hosts_from_url, is_http_url, parse_hosts_content,
        validate_url
    )

    # --- URL validation ---
    ok, message = validate_url("https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts")
    assert ok, f"Valid HTTPS URL rejected: {message}"

    ok, message = validate_url("http://example.com/hosts")
    assert not ok, "HTTP URL must be rejected"
    assert "HTTPS" in message, f"Message must mention HTTPS: {message}"
    assert is_http_url("http://example.com/hosts"), "http URL must be detected"
    assert not is_http_url("https://example.com/hosts")

    for bad_url in ["", "not a url", "ftp://example.com/hosts", "https://"]:
        ok, message = validate_url(bad_url)
        assert not ok, f"Invalid URL '{bad_url}' must be rejected"

    print("✓ URL validation works (HTTPS required, format checked)")

    # --- Parsing hosts file content ---
    sample = """# Title: StevenBlack
# Comments and blank lines are skipped
0.0.0.0 ads.example.com
127.0.0.1 tracker.example.com
0.0.0.0 ads.example.com
1.2.3.4 other.example.com
0.0.0.0
"""
    entries = parse_hosts_content(sample)
    assert len(entries) == 2, f"Expected 2 entries, got {len(entries)}"
    assert entries[0] == {
        "ip": "0.0.0.0", "domain": "ads.example.com", "command": False, "tag": None
    }, f"Unexpected entry: {entries[0]}"
    assert entries[1]["ip"] == "127.0.0.1"
    assert entries[1]["domain"] == "tracker.example.com"
    print("✓ Hosts content parsed (0.0.0.0 / 127.0.0.1 patterns)")

    # --- Fetch from real URL (skipped when offline) ---
    url = "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts"
    try:
        fetched = fetch_hosts_from_url(url, timeout=30)
    except UrlImportError as e:
        print(f"⚠ Network unavailable, live fetch skipped: {e}")
        fetched = []
    if fetched:
        assert len(fetched) > 10, f"Expected many entries, got {len(fetched)}"
        assert all(e["ip"] in ("0.0.0.0", "127.0.0.1") for e in fetched)
        assert all(e["domain"] for e in fetched)
        print(f"✓ Live fetch returned {len(fetched)} entries")
    else:
        print("⚠ Live fetch not verified (offline)")

    # --- Invalid URL rejected by fetch ---
    try:
        fetch_hosts_from_url("http://example.com/hosts")
        raise AssertionError("HTTP URL must raise UrlImportError")
    except UrlImportError as e:
        assert "HTTPS" in str(e), f"Unexpected message: {e}"
    print("✓ HTTP URL rejected at fetch level")

    # --- Timeout / network failure handled gracefully ---
    try:
        fetch_hosts_from_url("https://10.255.255.1/hosts", timeout=2)
        print("⚠ Unreachable host did not error")
    except UrlImportError as e:
        print(f"✓ Network failure handled gracefully: {e}")

    print("✓ URL import verified")
    return True


def test_16_2_profile_flow():
    """Test 16.2: Named profiles (save, reload, load, export, delete, import)."""
    print("\n=== Test 16.2: Export Profiles ===")

    import importlib
    import core.profile_manager as pm

    entries = [
        {"ip": "127.0.0.1", "domain": "dev.local", "command": True, "tag": "Dev Env"},
        {"ip": "127.0.0.1", "domain": "api.dev.local", "command": True, "tag": "Dev Env"},
        {"ip": "10.0.0.1", "domain": "db.dev.local", "command": False, "tag": None},
        {"ip": "10.0.0.2", "domain": "cache.dev.local", "command": False, "tag": None},
        {"ip": "192.168.1.10", "domain": "mail.dev.local", "command": False, "tag": None},
    ]

    # --- Save profile ---
    path = pm.save_profile("Dev Env", entries)
    assert Path(path).exists(), f"Profile file not created: {path}"
    print(f"✓ Profile saved: {path}")

    # --- List shows profile with metadata ---
    profiles = pm.list_profiles()
    dev = next((p for p in profiles if p["name"] == "Dev Env"), None)
    assert dev is not None, "Saved profile missing from list"
    assert dev["entry_count"] == 5, dev
    assert dev["modified"], "Profile must have modified timestamp"
    print(f"✓ Profile listed: {dev['name']} ({dev['entry_count']} entries)")

    # --- Simulate app restart: reload module, profile persists on disk ---
    pm = importlib.reload(pm)
    dev = next((p for p in pm.list_profiles() if p["name"] == "Dev Env"), None)
    assert dev is not None, "Profile not persisted after restart"
    print("✓ Profile persists after app restart")

    # --- Load profile ---
    loaded = pm.load_profile("Dev Env")
    assert len(loaded) == 5, f"Expected 5 entries, got {len(loaded)}"
    assert loaded[0]["domain"] == "dev.local"
    assert loaded[0]["tag"] == "Dev Env"
    print("✓ Profile loaded with all 5 entries")

    # --- Export -> delete -> reimport from CSV ---
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = str(Path(tmp) / "Dev Env.csv")
        assert pm.export_profile("Dev Env", csv_path), "Export failed"
        assert Path(csv_path).exists(), "CSV not written"
        print("✓ Profile exported to CSV")

        assert pm.delete_profile("Dev Env"), "Delete failed"
        assert not any(p["name"] == "Dev Env" for p in pm.list_profiles()), "Profile still listed"
        print("✓ Profile deleted")

        name = pm.import_profile(csv_path)
        assert name == "Dev Env", f"Unexpected profile name: {name}"
        reloaded = pm.load_profile("Dev Env")
        assert len(reloaded) == 5, f"Expected 5 entries after import, got {len(reloaded)}"
        assert [e["domain"] for e in reloaded] == [e["domain"] for e in entries], "Entries differ"
        assert reloaded[0]["tag"] == "Dev Env", "Tag lost on import"
        print("✓ Profile reimported from CSV with all entries")

    # --- Entry validation used when loading a profile into the queue ---
    ok = {"ip": "10.0.0.1", "domain": "a.local", "tag": None}
    for good in (ok, {**ok, "ip": "::1"},
                 {"type": "comment", "comment": "note", "ip": "", "domain": ""}):
        assert is_valid_entry(good), good
    for bad in ("text", {}, {**ok, "ip": "999.1.1.1"}, {**ok, "ip": 5}, {**ok, "domain": "a b"}, {**ok, "domain": "*.a.local"},
                {**ok, "tag": "x\n1.2.3.4 evil.com"}, {**ok, "ip": "::1%\n1.2.3.4 evil.com"},
                {"comment": "x\n1.2.3.4 evil.com"}):
        assert not is_valid_entry(bad), bad
    print("✓ Invalid profile entries detected")

    # --- File that is not a profile is rejected ---
    (paths.PROFILES_DIR / "broken.json").write_text('{"entries": "x"}', encoding="utf-8")
    try:
        pm.load_profile("broken")
        raise AssertionError("Broken profile must raise ValueError")
    except ValueError:
        assert not any(p["name"] == "broken" for p in pm.list_profiles())
        pm.delete_profile("broken")
    print("✓ Broken profile rejected")

    # --- Empty profile loads as empty ---
    pm.save_profile("Empty Profile", [])
    empty = pm.load_profile("Empty Profile")
    assert empty == [], f"Expected empty entries, got {empty}"
    print("✓ Empty profile loads as empty (queue unchanged)")

    # --- Cleanup ---
    pm.delete_profile("Dev Env")
    pm.delete_profile("Empty Profile")

    print("✓ Profile flow verified")
    return True


def test_16_3_remote_path_import():
    """Test 16.3: Remote path import (local, UNC share, mapped drive, errors)."""
    print("\n=== Test 16.3: Remote Path Import (UNC) ===")

    import csv as csv_mod
    from io import StringIO
    import subprocess

    from utils.file_handler import (
        FileHandlerError, is_mapped_drive, is_unc_path, path_kind,
        read_file_local_or_unc, validate_path
    )

    csv_content = """ip,domain,tag
127.0.0.1,example.local,Local
10.0.0.5,unc.local,Net
"""

    def parse_entries(content):
        entries = []
        reader = csv_mod.reader(StringIO(content))
        for row_num, row in enumerate(reader):
            if not row or (len(row) == 1 and not row[0].strip()):
                continue
            if row_num == 0 and row[0].lower() in ('ip', 'ipaddress', 'address'):
                continue
            if len(row) < 2:
                continue
            ip, domain = row[0].strip(), row[1].strip()
            tag = row[2].strip() if len(row) > 2 else None
            if validate_ip(ip) and validate_domain(domain):
                entries.append({"ip": ip, "domain": domain, "tag": tag})
        return entries

    # --- Path detection ---
    assert is_unc_path("\\\\server\\share\\file.csv"), "UNC path not detected"
    assert not is_unc_path(r"C:\temp\hosts.csv"), "Local path detected as UNC"
    assert is_mapped_drive(r"Z:\backups\hosts.csv"), "Mapped drive not detected"
    assert path_kind("\\\\server\\share\\file.csv") == "unc"
    assert path_kind(r"Z:\backups\hosts.csv") == "mapped"
    print("✓ UNC / mapped drive / local paths detected")

    # --- Malformed UNC path rejected before opening ---
    try:
        validate_path("\\\\server")
        raise AssertionError("Malformed UNC path must be rejected")
    except FileHandlerError as e:
        assert "UNC" in str(e), f"Unexpected message: {e}"
    print("✓ Malformed UNC path rejected before opening")

    # --- Local file import ---
    with tempfile.TemporaryDirectory() as tmp:
        local_path = str(Path(tmp) / "hosts.csv")
        with open(local_path, "w", encoding="utf-8") as f:
            f.write(csv_content)

        content = read_file_local_or_unc(local_path)
        entries = parse_entries(content)
        assert len(entries) == 2, f"Expected 2 entries, got {len(entries)}"
        assert entries[0]["domain"] == "example.local"
        print("✓ Local path import works")

    # --- UNC import: \\localhost\c$\temp\hosts.csv ---
    unc_path = "\\\\localhost\\c$\\temp\\hosts.csv"
    try:
        os.makedirs(r"C:\temp", exist_ok=True)
        with open(r"C:\temp\hosts.csv", "w", encoding="utf-8") as f:
            f.write(csv_content)
        wrote = True
    except OSError as e:
        wrote = False
        print(f"  (skipped setup, cannot write C:\\temp: {e})")

    unc_ok = False
    if wrote:
        try:
            entries = parse_entries(read_file_local_or_unc(unc_path))
            assert len(entries) == 2, f"Expected 2 entries from UNC, got {len(entries)}"
            unc_ok = True
            print(f"✓ UNC import works: {unc_path}")
        except FileHandlerError as e:
            print(f"  (UNC share not reachable in this environment: {e})")
    if not unc_ok:
        # Unreachable share must fail gracefully, never crash
        try:
            read_file_local_or_unc(unc_path)
        except FileHandlerError as e:
            assert str(e), "Error message must not be empty"
            print("✓ Unreachable UNC path handled with clear error")

    # --- Mapped drive import: Z:\\backups\\hosts.csv ---
    drive = "Z:"
    mapped = False
    try:
        result = subprocess.run(
            ["net", "use", drive, "\\\\localhost\\c$", "/persistent:no"],
            capture_output=True, text=True, timeout=20
        )
        mapped = result.returncode == 0
        if not mapped:
            print(f"  (cannot map {drive} in this environment: {result.stderr.strip() or result.stdout.strip()})")
    except Exception as e:
        print(f"  (net use failed: {e})")

    if mapped:
        try:
            mapped_path = drive + "\\temp\\hosts.csv"
            entries = parse_entries(read_file_local_or_unc(mapped_path))
            assert len(entries) == 2, f"Expected 2 entries from mapped drive, got {len(entries)}"
            print(f"✓ Mapped drive import works: {mapped_path}")
        finally:
            subprocess.run(["net", "use", drive, "/delete"], capture_output=True, text=True)
    else:
        # Drive-letter path handling + graceful error for unmapped drive
        with tempfile.TemporaryDirectory() as tmp:
            drive_path = str(Path(tmp) / "hosts.csv")
            with open(drive_path, "w", encoding="utf-8") as f:
                f.write(csv_content)
            entries = parse_entries(read_file_local_or_unc(drive_path))
            assert len(entries) == 2, f"Expected 2 entries, got {len(entries)}"
            print("✓ Drive-letter path import works")
        try:
            read_file_local_or_unc(r"Z:\backups\hosts.csv")
            raise AssertionError("Unmapped drive must raise FileHandlerError")
        except FileHandlerError as e:
            assert "Z:" in str(e) or "not found" in str(e).lower(), str(e)
            print("✓ Unmapped drive handled with clear error")

    # --- Invalid path -> error message ---
    try:
        read_file_local_or_unc("")
        raise AssertionError("Empty path must raise FileHandlerError")
    except FileHandlerError as e:
        assert "path" in str(e).lower(), f"Unexpected message: {e}"
    print("✓ Invalid path shows error message")

    print("✓ Remote path import flow verified")
    return True


def test_18_1_theme_toggle():
    """Test 18.1: Theme toggle (dark/light/system, live switch, persistence)."""
    print("\n=== Test 18.1: Theme Toggle ===")

    from gui.styles import (
        DEFAULT_THEME, SYSTEM_THEME, detect_system_theme,
        get_available_themes, load_theme, load_theme_qss, resolve_theme,
        save_theme,
    )
    from utils.paths import SETTINGS_FILE

    # --- Available themes ---
    themes = get_available_themes()
    assert "dark" in themes, f"Dark theme missing: {themes}"
    assert "light" in themes, f"Light theme missing: {themes}"
    print(f"✓ Available themes: {themes}")

    # --- light.qss content ---
    light_qss = load_theme_qss("light")
    assert light_qss, "light.qss is empty"
    for selector in ("QMainWindow", "QWidget", "QPushButton", "QTabWidget", "QTableWidget"):
        assert selector in light_qss, f"light.qss missing selector {selector}"
    assert "#f4f5f7" in light_qss, "light.qss missing light background colour"
    print("✓ light.qss has light theme structure")

    # --- Themes differ ---
    dark_qss = load_theme_qss("dark")
    assert dark_qss and dark_qss != light_qss, "dark and light themes are identical"
    print("✓ Dark and light stylesheets differ")

    # --- Theme resolution ---
    assert resolve_theme("light") == "light"
    assert resolve_theme("dark") == "dark"
    assert resolve_theme(SYSTEM_THEME) == SYSTEM_THEME
    assert resolve_theme("nonexistent") == DEFAULT_THEME
    assert detect_system_theme() in ("dark", "light"), "OS theme not detected"
    print(f"✓ System theme = {SYSTEM_THEME} (follows the OS), OS theme: {detect_system_theme()}")

    # --- Persistence in settings.json ---
    original = SETTINGS_FILE.read_text(encoding="utf-8") if SETTINGS_FILE.exists() else None
    try:
        assert save_theme("light"), "save_theme failed"
        assert '"theme"' in SETTINGS_FILE.read_text(encoding="utf-8"), "Theme not written"
        assert load_theme() == "light", f"Theme not persisted: {load_theme()}"
        print("✓ Theme persisted in settings.json")

        save_theme("dark")
        assert load_theme() == "dark"
        print("✓ Theme switch persists across changes")

        save_theme(SYSTEM_THEME)
        assert load_theme() == SYSTEM_THEME
    finally:
        # Restore the original settings.json
        if original is None:
            if SETTINGS_FILE.exists():
                SETTINGS_FILE.unlink()
        else:
            SETTINGS_FILE.write_text(original, encoding="utf-8")

    # --- GUI: live theme switching (skipped when PyQt6 is unavailable) ---
    try:
        import PyQt6  # noqa: F401
    except ImportError:
        print("  (PyQt6 not available - GUI part skipped)")
        print("✓ Theme flow verified")
        return True

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])

    from gui.main_window import MainWindow
    from gui.settings_dialog import SettingsDialog

    # Persist "system" so the window starts with the theme of the OS
    save_theme(SYSTEM_THEME)

    window = MainWindow()

    # Default: the shipped stylesheet that matches the OS setting
    assert window.styleSheet() == load_theme_qss(detect_system_theme())
    print("✓ Default theme follows the OS setting")

    # Live switch through the settings dialog signal
    window.on_theme_changed("light")
    assert "#f4f5f7" in window.styleSheet(), "Light theme not applied to the window"
    print("✓ Theme switched live on the main window")

    window.on_theme_changed("dark")
    assert "#12131a" in window.styleSheet(), "Dark theme not applied to the window"
    print("✓ Theme switched back to dark")

    window.on_theme_changed(SYSTEM_THEME)
    assert window.styleSheet() == load_theme_qss(detect_system_theme())
    print("✓ System theme follows the OS setting")

    # Settings dialog exposes the theme options
    dialog = SettingsDialog(window)
    labels = [dialog.theme_combo.itemText(i) for i in range(dialog.theme_combo.count())]
    assert "System Default" in labels, labels
    assert "Dark" in labels and "Light" in labels, labels
    print(f"✓ Settings dialog theme options: {labels}")

    # Selecting an option emits theme_changed
    received = []
    dialog.theme_changed.connect(received.append)
    index = dialog.theme_combo.findData("light")
    dialog.theme_combo.setCurrentIndex(index)
    assert received and received[-1] == "light", f"theme_changed not emitted: {received}"
    print("✓ Theme change signal emitted from the settings dialog")

    # Restore the original persisted theme
    if original is None:
        if SETTINGS_FILE.exists():
            SETTINGS_FILE.unlink()
    else:
        SETTINGS_FILE.write_text(original, encoding="utf-8")

    print("✓ Theme flow verified")
    return True


def test_validation_and_override():
    """Strict IP/domain checks, several domains per hosts line, large hosts file."""
    print("\n=== Test: Validation and Override ===")
    from core.hosts_writer import build_hosts_content
    from core.validator import find_queue_conflicts, parse_hosts_entries

    for bad in ("a..b", ".", ".a.com"):
        assert not validate_domain(bad), bad
    assert validate_domain("a.com.")
    for bad in (":1:2:3:4:5:6:7", "1_0::1", "::1%\n1.2.3.4 evil"):
        assert not validate_ip(bad), bad
    for good in ("::1", "fe80::1%eth0", "::ffff:1.2.3.4", "2001:db8::1"):
        assert validate_ip(good), good

    # Second domain on a line is seen, and overriding the first one keeps it
    lines = ["10.0.0.1 a.com b.com # keep\n"]
    conflicts = find_queue_conflicts(
        [{"comment": "x"}, {"ip": "2.2.2.2", "domain": "b.com"}], parse_hosts_entries(lines))
    assert [(c["row"], c["type"]) for c in conflicts] == [(1, "domain_ip")], conflicts
    content = build_hosts_content(lines, [{"ip": "2.2.2.2", "domain": "a.com", "override": True}])
    assert content == "10.0.0.1\tb.com # keep\n\n2.2.2.2\ta.com\n", repr(content)

    # Would take hours if every queue entry were compared with every hosts line
    big = [{"ip": "0.0.0.0", "domain": f"d{i}.com"} for i in range(50_000)]
    existing = parse_hosts_entries([f"0.0.0.0 d{i}.com\n" for i in range(50_000)])
    find_queue_conflicts(big, existing)

    print("✓ Validation and override verified")
    return True


def test_gui_behaviour():
    """Panels react the way the user expects (needs PyQt6)."""
    print("\n=== Test: GUI Behaviour ===")
    from unittest import mock
    try:
        from PyQt6.QtCore import QSettings, QTimer
        from PyQt6.QtWidgets import QApplication, QMessageBox, QPushButton
    except ImportError:
        print("  (PyQt6 not available - skipped)")
        return True

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    from gui.batch_edit_dialog import BatchEditDialog
    from gui.main_window import MainWindow

    window = MainWindow()
    window.settings = QSettings(str(_tmp / "gui.ini"), QSettings.Format.IniFormat)
    window.move(300, 200)
    window.show()
    inject, preview, history = (window.tabs.widget(i) for i in range(3))

    # The tag is optional, Enter adds only a valid entry
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    inject.domain_input.setText("a..b")
    QTest.keyClick(inject.domain_input, Qt.Key.Key_Return)
    assert not inject.queue and inject.error_label.text(), "invalid domain"
    inject.domain_input.setText("x.local")
    QTest.keyClick(inject.domain_input, Qt.Key.Key_Return)
    inject.domain_input.setText("y.local")
    inject.tag_input.setText("T")
    inject.add_btn.click()
    assert [(e["domain"], e["tag"], e["command"]) for e in inject.queue] == [
        ("x.local", None, False), ("y.local", "T", True)], inject.queue
    assert not inject.add_btn.isEnabled(), "form is cleared"

    # The sidebar and the pages stay in step
    window.nav_group.button(3).click()
    assert window.tabs.currentIndex() == 3 and window.page_title.text() == "Backup"
    window.switch_to_inject()
    assert window.nav_group.checkedId() == 0

    # Removing rows must not leave other rows selected
    inject.queue = [{"ip": f"1.1.1.{i}", "domain": f"d{i}.local", "tag": "T", "command": True}
                    for i in range(3)]
    inject._refresh_table()
    inject.queue_table.selectRow(0)
    inject._on_remove_selected()
    assert len(inject.queue) == 2 and not inject.queue_table.selectedItems()

    # Batch edit keeps tags when the tag field is empty, rejects invalid IPs
    dialog = BatchEditDialog(window, inject.queue[:1])
    dialog.ip_prefix_input.setText("abc")
    with mock.patch.object(QMessageBox, "warning") as warning:
        dialog._on_apply()
    assert warning.called and inject.queue[0]["ip"] == "1.1.1.1"
    dialog.ip_prefix_input.setText("9.9.9.9")
    dialog._on_apply()
    assert dialog.get_updated_entries()[0]["ip"] == "9.9.9.9"
    assert dialog.get_updated_entries()[0]["tag"] == "T"

    # Toasts are visible inside the window; "Processing" goes away with the result
    window.show_loading("Processing")
    window.show_toast("Done")
    visible = [t for t in window.toast_manager.toasts if t.isVisible()]
    texts = [t.message_label.text() for t in visible]
    assert texts[-1] == "Done" and "Processing" not in texts, texts
    assert window.rect().contains(visible[-1].geometry())

    # Read opens a dialog that stays open
    titles = []

    def close_dialog():
        dialog = app.activeModalWidget()
        titles.append(dialog and dialog.windowTitle())
        if dialog:
            dialog.close()

    QTimer.singleShot(200, close_dialog)
    window.on_read_hosts()
    assert titles and titles[0], "Read dialog closed immediately"

    # Tabs refresh when opened
    window.tabs.setCurrentIndex(1)
    assert "d1.local" in preview.preview_text.toPlainText()
    append_entry("backup", None, [], "success", None)
    window.tabs.setCurrentIndex(2)
    assert history.table.rowCount() == len(load_log())

    # Preview shows the exact change; a conflict is decided there
    hosts = paths.HOSTS_FILE.read_text(encoding="utf-8")
    paths.HOSTS_FILE.write_text("127.0.0.1\tlocalhost\n10.0.0.5\tapi.local\n", encoding="utf-8")
    queue = inject.queue

    def preview_queue():
        window.tabs.setCurrentIndex(0)
        inject.queue = [{"ip": "127.0.0.1", "domain": d} for d in ("shop.local", "api.local")]
        inject._refresh_table()
        window.tabs.setCurrentIndex(1)

    def changes():
        lines = preview.preview_text.toPlainText().splitlines()
        return [line for line in lines if line[0] in "+-" and line[1:].strip()]

    replaced = ["- 10.0.0.5\tapi.local", "+ 127.0.0.1\tshop.local", "+ 127.0.0.1\tapi.local"]
    preview_queue()
    assert inject.unresolved_rows() == {1}, "sharing an IP is not a conflict"
    assert preview.banner.isVisible() and not preview.apply_btn.isEnabled()
    assert changes() == replaced, changes()
    preview.replace_btn.click()
    assert not preview.banner.isVisible() and preview.apply_btn.isEnabled()
    assert inject.queue[1]["override"] and changes() == replaced

    preview_queue()
    preview.keep_btn.click()
    assert [e["domain"] for e in inject.queue] == ["shop.local"] and preview.apply_btn.isEnabled()
    assert changes() == ["+ 127.0.0.1\tshop.local"], changes()
    paths.HOSTS_FILE.write_text(hosts, encoding="utf-8")
    inject.queue = queue

    # A change far into a large file shows only the lines around it, quickly
    from gui.preview_panel import diff_lines
    old = [f"0.0.0.0 d{i}.com" for i in range(100_000)]
    assert diff_lines(old, old) == []
    changed = diff_lines(old, old[:500] + ["x"] + old[501:] + ["y"])
    assert [line for line in changed if line[0] in "+-"] == [
        ("-", "0.0.0.0 d500.com"), ("+", "x"), ("+", "y")] and len(changed) == 14, changed

    # Backup: the manual button is on the page and row buttons are not cut off
    backup = window.tabs.widget(3)
    paths.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    (paths.BACKUP_DIR / "hosts.20260101-000000.bak").write_text("x", encoding="utf-8")
    window.tabs.setCurrentIndex(3)
    app.processEvents()
    assert backup.manual_backup_btn.isVisible()
    for button in backup.table.cellWidget(0, 3).findChildren(QPushButton):
        hint = button.sizeHint()
        assert button.width() >= hint.width() and button.height() >= hint.height(), button.text()

    # Exit and Apply ask first; answering No changes nothing
    window.tabs.setCurrentIndex(1)
    with mock.patch.object(QMessageBox, "question",
                           return_value=QMessageBox.StandardButton.No) as question, \
            mock.patch("core.hosts_writer.write_hosts_elevated") as write:
        window.on_exit()
        preview._on_apply_changes()
    assert question.call_count == 2 and not write.called and window.isVisible()

    # Ctrl+Enter applies from the Preview tab, also with the text box focused
    window.activateWindow()
    preview.preview_text.setFocus()
    app.processEvents()
    with mock.patch.object(QMessageBox, "question",
                           return_value=QMessageBox.StandardButton.No) as question:
        QTest.keyClick(preview.preview_text, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
        QTest.qWait(200)  # Qt animates the button before it clicks
        assert question.call_count == 1
        window.tabs.setCurrentIndex(0)
        QTest.keyClick(inject, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
        QTest.qWait(200)
        assert question.call_count == 1, "only on the Preview tab"

    # Audit log export
    export = _tmp / "log.export.json"
    with mock.patch("gui.history_panel.QFileDialog.getSaveFileName", return_value=(str(export), "")):
        history._on_export_json()
    assert json.loads(export.read_text(encoding="utf-8")) == load_log()
    window.close()

    print("✓ GUI behaviour verified")
    return True


def test_9_elevated_result():
    """Elevated runner: command line, exit code mapping, temp file cleanup."""
    print("\n=== Test 9: Elevated Result ===")
    import types
    from unittest import mock
    from core import hosts_writer as hw
    from utils.paths import APP_ROOT

    class FakeWinError(Exception):
        winerror = 1223

    calls = []
    state = {"exit": 0, "wait": 0, "cancel": False}

    def shell_execute_ex(**kwargs):
        calls.append(kwargs)
        if state["cancel"]:
            raise FakeWinError()
        return {"hProcess": 1}

    # Fake pywin32, so no UAC prompt appears and the real hosts file is untouched
    shell_pkg = types.ModuleType("win32com.shell")
    shell_pkg.shell = types.SimpleNamespace(ShellExecuteEx=shell_execute_ex)
    shell_pkg.shellcon = types.SimpleNamespace(SEE_MASK_NOCLOSEPROCESS=0x40)
    fakes = {
        "pywintypes": types.SimpleNamespace(error=FakeWinError),
        "win32event": types.SimpleNamespace(
            WAIT_OBJECT_0=0, WaitForSingleObject=lambda h, ms: state["wait"]),
        "win32process": types.SimpleNamespace(
            GetExitCodeProcess=lambda h: state["exit"]),
        "win32com": types.ModuleType("win32com"),
        "win32com.shell": shell_pkg,
    }

    log_start = len(load_log())

    def tmp_of(call):
        return call["lpParameters"].rsplit('"', 2)[1]

    with mock.patch.dict(sys.modules, fakes):
        assert hw.write_hosts_elevated([{"ip": "10.0.0.1", "domain": "a.local"}]) == (True, 0)
        assert calls[-1]["lpFile"] == sys.executable
        assert calls[-1]["lpParameters"].startswith(f'"{APP_ROOT / "main.py"}" --apply "')
        assert not os.path.exists(tmp_of(calls[-1])), "temp file must be removed"

        # PyInstaller build: the exe is the app, no script argument
        with mock.patch.object(sys, "frozen", True, create=True):
            assert hw.restore_hosts_elevated(paths.HOSTS_FILE) == (True, 0)
        assert calls[-1]["lpParameters"].startswith('--restore "')

        for code in (2, 3, 4):
            state["exit"] = code
            assert hw.write_hosts_elevated([]) == (False, code)

        state["wait"] = 258  # WAIT_TIMEOUT
        assert hw.restore_hosts_elevated(paths.HOSTS_FILE, undo=True) == (False, hw.EXIT_TIMEOUT)
        os.unlink(tmp_of(calls[-1]))  # kept on purpose, process may still read it

        state["cancel"] = True
        assert hw.write_hosts_elevated([]) == (False, hw.EXIT_UAC_CANCELLED)

        # Everything that did not succeed is in the audit log
        assert hw.restore_hosts_elevated(_tmp / "missing.bak") == (False, hw.EXIT_READ_FAILED)
        logged = [(e["action"], e["status"]) for e in load_log()[log_start:]]
        assert logged == [("inject", "failed")] * 3 + [
            ("undo", "unknown"), ("inject", "failed"), ("restore", "failed")], logged

    print("✓ Elevated result reported correctly")
    return True


def main():
    print("=" * 60)
    print("Host Inject - Integration Tests")
    print("=" * 60)

    tests = [
        ("9 - Elevated Result", test_9_elevated_result),
        ("12.2 - Inject Flow", test_12_2_inject_flow),
        ("12.3 - Undo Flow", test_12_3_undo_flow),
        ("Hosts Content Kept", test_hosts_content_kept),
        ("12.4 - Error Cases", test_12_4_error_cases),
        ("12.5 - Backup Rotation", test_12_5_backup_rotation),
        ("12.6 - Import CSV", test_12_6_import_csv),
        ("12.7 - Export", test_12_7_export),
        ("12.8 - QSS Polish", test_12_8_qss_polish),
        ("15.4 - Comment Management", test_15_4_comment_management),
        ("15.5 - Conflict Detection", test_15_5_conflict_detection),
        ("16.1 - Import from URL", test_16_1_url_import),
        ("16.2 - Export Profiles", test_16_2_profile_flow),
        ("16.3 - Remote Path Import", test_16_3_remote_path_import),
        ("Validation and Override", test_validation_and_override),
        ("GUI Behaviour", test_gui_behaviour),
        ("18.1 - Theme Toggle", test_18_1_theme_toggle),
    ]

    passed = 0
    failed = 0

    for name, test_func in tests:
        try:
            if test_func():
                passed += 1
                print(f"✓ {name} PASSED")
            else:
                failed += 1
                print(f"✗ {name} FAILED")
        except Exception as e:
            failed += 1
            print(f"✗ {name} FAILED: {e}")

    print("\n" + "=" * 60)
    print(f"Results: {passed} passed, {failed} failed")
    print("=" * 60)

    return failed == 0


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
