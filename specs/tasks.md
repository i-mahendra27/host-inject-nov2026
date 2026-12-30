# Tasks — Host Inject GUI

## Phase 1: Project Setup

### 1.1 Struktur Direktori
- [x] 1.1. Buat semua direktori sesuai PRD §5.2: `main.py`, `gui/`, `core/`, `utils/`, `assets/`, `backup/`, `audit/`, `specs/`

### 1.2 Dependencies
- [x] 1.2. Buat `requirements.txt`: `PyQt6>=6.6`, `pywin32>=306`, `pyinstaller>=6.0`
- [x] 1.3. Verifikasi: `python -m venv .venv` aktif, `pip install -r requirements.txt` berjalan tanpa error

### 1.3 Path & Konfigurasi
- [x] 1.4. Buat `utils/paths.py` — fungsi helper untuk semua path absolut:
  - `HOSTS_FILE = r"C:\Windows\System32\drivers\etc\hosts"`
  - `BACKUP_DIR = <project_root>/backup/`
  - `AUDIT_DIR = <project_root>/audit/`
  - `AUDIT_LOG = <project_root>/audit/log.json`
  - `SETTINGS_FILE = <project_root>/settings.json`
- [x] 1.5. Buat `settings.json` kosong (`{}`) sebagai file konfigurasi awal

---

## Phase 2: Core Logic

### 2.1 Validator (`core/validator.py`)
- [x] 2.1. Fungsi `validate_ipv4(ip: str) -> bool` — cek IPv4 valid (4 oktet, 0-255 tiap oktet)
- [x] 2.2. Fungsi `validate_ipv6(ip: str) -> bool` — cek IPv6 valid (shorten notation, colon-separated)
- [x] 2.3. Fungsi `validate_domain(domain: str) -> bool` — validasi RFC 1123:
  - Hanya huruf, angka, strip (`-`)
  - Strip tidak boleh di awal/akhir label
  - Maks 63 karakter per label, total maks 253 karakter
- [x] 2.4. Fungsi `validate_ip(ip: str) -> bool` — gabungan IPv4 atau IPv6
- [x] 2.5. Fungsi `is_duplicate(entry, existing_hosts_lines) -> bool` — cek apakah baris `IP\tdomain` sudah ada di file hosts

### 2.2 Backup Manager (`core/backup_manager.py`)
- [x] 2.6. Fungsi `create_backup() -> str|None` — salin `HOSTS_FILE` ke `BACKUP_DIR/hosts.YYYYMMDD-HHmmss.bak`, kembalikan path backup atau `None` jika gagal (gagal = abort inject, tampilkan error toast)
- [x] 2.7. Fungsi `rotate_backups(max_count=50)` — hapus backup tertua jika jumlah > 50
- [x] 2.8. Fungsi `restore_backup(backup_path: str) -> bool` — copy backup → overwrite `HOSTS_FILE`
- [x] 2.9. Fungsi `list_backups() -> list[dict]` — return list dict `{filename, timestamp, size, line_count}` dari folder backup
- [x] 2.10. Fungsi `read_backup(backup_path: str) -> str` — baca isi file .bak sebagai string
- [x] 2.11. Fungsi `delete_backup(backup_path: str) -> bool` — hapus file .bak (return True/False)
- [x] 2.12. Fungsi `mark_backup_used(backup_path: str) -> None` — tandai backup sebagai sudah dipakai (undo/restore)

### 2.3 Audit Logger (`core/audit_logger.py`)
- [x] 2.13. Fungsi `load_log() -> list[dict]` — baca `AUDIT_LOG`, return array entri
- [x] 2.14. Fungsi `save_log(entries: list[dict]) -> None` — tulis ulang `AUDIT_LOG`
- [x] 2.15. Fungsi `append_entry(action: str, tag: str|None, entries: list[dict], status: str, backup_path: str|None) -> None` — tambahkan entri baru dengan timestamp otomatis, simpan ke file
- [x] 2.16. Struktur entri sesuai PRD §FR-05:
  ```json
  {"timestamp":"...","action":"inject|undo|restore|backup","tag":"...","entries":[],"status":"success|error","backup_path":"..."}
  ```

### 2.4 Hosts Writer (`core/hosts_writer.py`)
- [x] 2.17. Fungsi `read_hosts() -> list[str]` — baca semua baris file hosts (mode non-elevated)
- [x] 2.18. Fungsi `write_hosts_elevated(lines: list[str]) -> bool` — tulis ulang file hosts dengan UAC elevation via `pywin32 ShellExecute("runas")`
- [x] 2.19. Fungsi `format_entries(queue: list[dict]) -> str` — generate string hosts dari antrian:
  - Checkbox ON + tag terisi → `# <Tag>\n<IP>\t<domain>\n`
  - Checkbox OFF → `<IP>\t<domain>\n`
  - Entry tag sama digabung dalam satu block komentar
- [x] 2.20. Fungsi `check_duplicates(existing_lines: list[str], new_lines: str) -> list[dict]` — return daftar duplikat dengan info baris dan warning message

### 2.5 Hosts Reader (`core/hosts_reader.py`)
- [x] 2.21. Fungsi `get_current_hosts() -> str` — baca & return isi file hosts sebagai string (tanpa write permission)

---

## Phase 3: GUI — Main Window

### 3.1 Styles (`gui/styles/dark.qss`)
- [x] 3.1. Buat `dark.qss` — Qt Style Sheet untuk tema gelap modern:
  - Background gelap (#1e1e1e / #2d2d2d)
  - Widget border rounded
  - Custom palette untuk text, accent, button
  - QTableWidget alternating row colors
  - QProgressBar sesuai theme

### 3.2 Main Window (`gui/main_window.py`)
- [x] 3.2. Buat class `MainWindow(QMainWindow)`
- [x] 3.3. Set window title: `"Host Inject v1.0"`
- [x] 3.4. Load dan apply `dark.qss`
- [x] 3.5. Buat `QTabWidget` dengan 5 tab: **Inject**, **Preview**, **Riwayat**, **Backup**, **Import/Export**
- [x] 3.6. Toolbar di atas window dengan tombol: `[Baca] [Undo] [Settings] [Exit]`
- [x] 3.7. Integrasikan semua panel ke tab masing-masing
- [x] 3.8. Event handler untuk toolbar:
  - **Baca**: panggil `read_hosts()` → tampilkan di QTextEdit read-only
  - **Undo**: panggil flow undo (§9)
  - **Settings**: buka dialog pengaturan (placeholder untuk v1)
  - **Exit**: tutup aplikasi dengan konfirmasi jika ada antrian belum apply
- [x] 3.9. Signal-slot connection antara panel-panel untuk komunikasi data (queue, notifications)

---

## Phase 4: GUI — Inject Panel

### 4.1 Form Input (`gui/inject_panel.py`)
- [x] 4.1. Form layout (QVBoxLayout):
  - QLineEdit `ip_input` — placeholder `"127.0.0.1"`, validated on text change
  - QLineEdit `domain_input` — placeholder `"example.local"`, validated on text change
  - QCheckBox `command_checkbox` — label `"Command"`
  - QLineEdit `tag_input` — placeholder `"Touchpoint"`, disabled saat checkbox OFF, enabled saat checkbox ON
- [x] 4.2. Connect `command_checkbox.stateChanged` → slot `on_command_toggled(checked: bool)`:
  - ON: enable + show `tag_input`, set focus ke tag_input
  - OFF: disable + hide `tag_input`, clear isi tag_input
- [x] 4.3. Tombol **"Tambah ke Antrian"** — slot `on_add_to_queue()`:
  - Validate IP + Domain via `validator.py`
  - Jika checkbox ON → validate tag tidak kosong
  - Tambah ke internal queue list
  - Refresh table view
  - Clear form fields (IP, Domain, Tag)
  - Show success toast: `"Added to queue"`
- [x] 4.4. Real-time validation feedback:
  - IP invalid → disable tambah button, show red error text di bawah field
  - Domain invalid → disable tambah button, show red error text di bawah field
  - Tag kosong (checkbox ON) → disable tambah button, show red error text di bawah field

### 4.2 Queue Table (`gui/inject_panel.py`)
- [x] 4.5. QTableWidget dengan 4 kolom: `#`, `Command`, `IP`, `Domain`
- [x] 4.6. Column `Command` menampilkan `"Yes"` atau `"No"`
- [x] 4.7. Baris terakhir kosong sebagai input row (optional)
- [x] 4.8. Tombol **"Hapus"** per baris — slot `on_remove_row(index)`:
  - Hapus item dari queue list
  - Refresh table
- [x] 4.9. Tombol **"Preview"** — slot `on_show_preview()`:
  - Generate preview text dari queue
  - Switch ke tab Preview
  - Pass queue data ke preview panel
- [x] 4.10. Tombol **"Apply Whitelist"** — slot `on_apply()`:
  - Validasi queue tidak kosong
  - Panggil flow apply (§8)

---

## Phase 5: GUI — Preview Panel

### 5.1 Preview Diff (`gui/preview_panel.py`)
- [x] 5.1. QTextEdit read-only untuk menampilkan diff
- [x] 5.2. Label info: `"File target: C:\\Windows\\System32\\drivers\\etc\\hosts"`
- [x] 5.3. Slot `set_queue_data(queue: list[dict])` — generate preview text:
  - Format baris sesuai command mode (dengan/tanpa tag comment)
  - Tandai baris baru dengan prefix `+ `
- [x] 5.4. Deteksi duplikat → tampilkan warning baris kuning + teks `"⚠ N entri duplikat terdeteksi"`
- [x] 5.5. Tombol **"Apply Changes"** — slot `on_apply_changes()`:
  - Konfirmasi dialog: `"Terapkan N baris ke hosts?"`
  - Jika OK → panggil `on_apply_whitelist()` (flow §8)
  - Jika Cancel → return

---

## Phase 6: GUI — History Panel

### 6.1 Audit Log Viewer (`gui/history_panel.py`)
- [x] 6.1. QTableWidget dengan kolom: `#`, `Waktu`, `Aksi`, `Tag`, `Status`, `Baris`
- [x] 6.2. Slot `refresh_table()` — baca `audit/log.json`, render ke table
- [x] 6.3. Tombol **"Export CSV"** — slot `on_export_csv()`:
  - Save dialog → export audit log ke .csv
- [x] 6.4. Tombol **"Clear All"** — slot `on_clear_all()`:
  - Konfirmasi dialog: `"Hapus semua riwayat audit?"`
  - Jika OK → hapus `audit/log.json`, kosongkan table
- [x] 6.5. Table read-only, auto-refresh saat tab dibuka

---

## Phase 7: GUI — Backup Panel

### 7.1 Backup Manager (`gui/backup_panel.py`)
- [x] 7.1. Label folder: `"Folder: <install_dir>/backup"`
- [x] 7.2. Tombol **"Buat Backup Manual"** — slot `on_manual_backup()`:
  - Panggil `backup_manager.create_backup()`
  - Log action `"backup"` ke audit
  - Refresh table
  - Show success toast
- [x] 7.3. QTableWidget dengan kolom: `Nama File`, `Tanggal`, `Ukuran`, `Aksi`
- [x] 7.4. Tombol per baris: **Restore**, **Lihat**, **Hapus**
  - **Restore**: konfirmasi → UAC elevation → `backup_manager.restore_backup()` → log `"restore"` → refresh
  - **Lihat**: buka QTextEdit read-only menampilkan isi .bak
  - **Hapus**: konfirmasi dialog → `backup_manager.delete_backup()` → refresh table
- [x] 7.5. Auto-refresh table saat tab dibuka (panggil `refresh_table()`)

---

## Phase 8: GUI — Import/Export Panel

### 8.1 Import CSV (`gui/import_panel.py`)
- [x] 8.1. Tombol **"Pilih File CSV"** — Open dialog filter `*.csv`
- [x] 8.2. Format parsing: `ip,domain[,tag]` (header opsional)
- [x] 8.3. Tombol **"Import ke Antrian"** — slot `on_import()`:
  - Parse CSV baris per baris
  - Validasi tiap baris (IP + domain)
  - Tambah ke queue (sama seperti manual add)
  - Show toast: `"N entries imported"`
- [x] 8.4. Error handling: baris invalid dilewati dengan warning, baris valid tetap diproses

### 8.2 Export (`gui/import_panel.py`)
- [x] 8.5. Tombol **"Export Log CSV"** — slot `on_export_csv()`:
  - Save dialog → export `audit/log.json` ke .csv
- [x] 8.6. Tombol **"Export Log JSON"** — slot `on_export_json()`:
  - Save dialog → copy `audit/log.json` ke path tujuan

---

## Phase 9: UAC Elevation Flow

- [x] 9.1. Implementasi `hosts_writer.write_hosts_elevated()` menggunakan `win32api.ShellExecute(None, "runas", sys.executable, script_path, None, 1)`
- [x] 9.2. Spawn process baru dengan parameter: `--apply <queue_json>` atau pipe data via temp file
- [x] 9.3. Error handling:
  - UAC cancelled → toast: `"Elevasi dibatalkan. Jalankan sebagai administrator."`
  - Write failed → toast: `"Gagal menulis. Jalankan sebagai Administrator."`
  - File locked → toast: `"File sedang dipakai, coba lagi"`
- [x] 9.4. Di process elevated: panggil `backup_manager.create_backup()` sebelum write — jika backup gagal (return None), abort write dan kembalikan exit code error ke main process
- [x] 9.5. Setelah write berhasil → panggil `audit_logger.append_entry(action="inject", ...)`
- [x] 9.6. Return success/failure ke main process via exit code atau temp file
- [x] 9.7. Di main process: tampilkan success toast + clear queue + switch ke Inject tab

---

## Phase 10: Undo Flow

- [x] 10.1. Slot `on_undo()` di main window:
  - Cari backup terbaru yang belum di-mark used via `backup_manager`
  - Jika tidak ada → toast: `"Tidak ada undo tersimpan"`
  - Jika ada → spawn elevated process untuk restore
  - Set `backup_manager.mark_backup_used(backup_path)`
  - Log action `"undo"` ke audit
  - Show success toast: `"Undo berhasil — hosts dikembalikan ke backup terakhir"`
- [x] 10.2. Tombol Undo di toolbar hanya aktif jika ada backup yang tersedia

---

## Phase 11: Read Mode Flow

- [x] 11.1. Slot `on_read_hosts()` di main window:
  - Panggil `hosts_reader.get_current_hosts()`
  - Tampilkan di QTextEdit read-only (bisa di panel preview atau dialog terpisah)
  - Error handling: file not found → toast error
- [x] 11.2. Tombol "Baca" di toolbar memanggil slot ini

---

## Phase 12: Integration & Polish

- [x] 12.1. Integrasikan semua panel ke `main_window.py` — pastikan signal-slot berjalan
- [x] 12.2. Test end-to-end flow §13 (Inject dengan Command):
  - Input IP + Domain + Command ON + Tag → queue → preview → apply → verify hosts file → check audit log
- [x] 12.3. Test end-to-end flow §14 (Undo):
  - Apply → Undo → verify hosts file restored → check audit log
- [x] 12.4. Test error cases:
  - Invalid IP → verified disabled
  - Invalid domain → verified disabled
  - UAC cancelled → verified toast message
  - Duplicate entry → verified yellow warning in preview
  - Backup full → verified oldest deleted
  - File locked → verified toast message
- [x] 12.5. Test backup rotation: create 51 backups → verify oldest removed
- [x] 12.6. Test Import CSV: valid + invalid mixed → verify only valid imported
- [x] 12.7. Test Export: CSV + JSON → verify file content matches audit log
- [x] 12.8. Polish QSS: verify dark theme applied consistently across all widgets

---

## Phase 13: Packaging

- [ ] 13.1. Buat `build.spec` untuk PyInstaller:
  - One-file mode (`--onefile`)
  - Icon: `assets/host-inject.png`
  - Hidden imports: `win32api`, `win32con`, `win32gui`
  - Exclude: `tkinter`, `unittest` (tidak dipakai)
- [ ] 13.2. Build: `pyinstaller build.spec`
- [ ] 13.3. Verify `.exe` output:
  - Double-click → app runs
  - All 5 tabs functional
  - Apply works with UAC
  - Backup/restore/export works
- [ ] 13.4. Final check: size ~80-120 MB (due to Qt runtime)

---

## Phase 14: Documentation

- [ ] 14.1. Update `README.md` — deskripsi project, install, usage, screenshot
- [ ] 14.2. Verify `requirements.md` masih faithful ke PRD v1.1
- [ ] 14.3. Verify `flow.md` masih faithful ke PRD v1.1
- [ ] 14.4. Commit semua file ke version control (jika repo ada)

---

*Tasks v1.1 — Numbered format (X.Y), generated from PRD v1.1 + requirements.md + flow.md, 2026-09-29*

---

## Phase 15: Core Feature Enhancements

### 15.1 IPv6 Full Support

- [x] 15.1.1. Update `core/validator.py`:
  - Enhance `validate_ipv6()` — support full, compressed, and mixed notation
  - Add `normalize_ipv6()` — expand shortened IPv6 to full form for comparison
  - Handle `::1` (localhost), `::` (unspecified), link-local prefixes
- [x] 15.1.2. Update `gui/inject_panel.py`:
  - Add IP type indicator (IPv4/IPv6 badge)
  - Auto-detect IP type from input format
  - Update placeholder text: IPv6 example `::1` or `fe80::1`
- [x] 15.1.3. Update `core/hosts_writer.py`:
  - `check_duplicates()` must handle both IPv4 and IPv6 entries
  - Normalize IPv6 for duplicate detection
- [x] 15.1.4. E2E Test 15.1:
  - Input IPv6 `::1 example.local` → validate → queue → preview → apply → verify in hosts file
  - Input IPv6 `2001:db8::1 example.com` → validate → apply → verify normalized form
  - Input mixed IPv4 + IPv6 in same queue → apply both → verify

### 15.2 Domain Wildcards Support

> Dihapus 2026-12-30: file hosts Windows tidak mendukung wildcard (`*.domain`).

- [x] 15.2.1. Update `core/validator.py`:
  - Add `validate_wildcard_domain(domain: str) -> bool`
  - Support `*.example.com` pattern (single asterisk prefix)
  - Validate the non-wildcard part as valid domain
  - Document: wildcard creates entries for all subdomains
- [x] 15.2.2. Update `gui/inject_panel.py`:
  - Add checkbox/button "Wildcard" next to domain input
  - When enabled, prepend `*` to domain validation
  - Show helper text: "Creates entries for all subdomains"
- [x] 15.2.3. Update `core/hosts_writer.py`:
  - `format_entries()` must preserve wildcard format in output
  - `check_duplicates()` must compare normalized domain patterns
- [x] 15.2.4. E2E Test 15.2:
  - Input `127.0.0.1 *.example.com` → validate → apply → verify `127.0.0.1 *.example.com` in hosts
  - Input wildcard + regular entry → apply both → verify separate entries
  - Validate `*invalid.com` (asterisk not at start) → must reject

### 15.3 Batch Edit (Multi-Select Operations)

- [x] 15.3.1. Update `gui/inject_panel.py`:
  - Enable multi-row selection (`QTableWidget.SelectionMode.MultiSelection`)
  - Add batch action toolbar when rows selected:
    - "Edit Selected" — opens multi-edit dialog
    - "Delete Selected" — removes selected rows
    - "Toggle Command" — flips command flag on selected
  - Show selection count badge
- [x] 15.3.2. Create `gui/batch_edit_dialog.py`:
  - Dialog for editing multiple entries simultaneously
  - Fields: IP prefix to add/replace, Domain suffix replace, Tag assignment
  - Preview of changes before applying
- [x] 15.3.3. E2E Test 15.3:
  - Add 10 entries → select 5 → batch edit IP prefix → verify only selected changed
  - Add entries with/without tags → select mixed → assign tag → verify all tagged
  - Select non-contiguous rows → batch delete → verify correct rows removed

### 15.4 Comment Management

- [x] 15.4.1. Update `core/hosts_writer.py`:
  - Add `parse_comments(lines: list[str]) -> list[dict]` — extract standalone comments
  - Add `format_comments(comments: list[str]) -> str` — format for writing
  - Preserve comments during inject (don't overwrite existing comments)
- [x] 15.4.2. Update `gui/inject_panel.py`:
  - Add "Add Comment" button in queue toolbar
  - Allow standalone comment entries in queue
  - Visual distinction: comments have lighter text, no IP column
- [x] 15.4.3. Update `core/hosts_reader.py`:
  - `get_current_hosts()` returns comments parsed separately
  - Add comment rendering in preview panel
- [x] 15.4.4. E2E Test 15.4:
  - Read hosts with existing comments → verify comments preserved after inject
  - Add comment entry to queue → apply → verify comment in hosts file
  - Inject between existing comment blocks → verify comments not merged incorrectly

### 15.5 Conflict Detection

- [x] 15.5.1. Update `core/validator.py`:
  - Add `check_conflicts(new_entry: dict, existing: list[dict]) -> list[dict]`
  - Conflict types: same domain → different IP, IP → domain mismatch
  - Return conflict info with suggested resolution
- [x] 15.5.2. Update `gui/inject_panel.py`:
  - Show warning indicator on conflicting entries (amber border)
  - Add "Conflicts" tab in queue group showing detected issues
  - Allow override with confirmation
- [x] 15.5.3. Update `gui/preview_panel.py`:
  - Show conflict summary in preview
  - Highlight conflicting lines in red
  - Block apply unless conflicts resolved or override confirmed
- [x] 15.5.4. E2E Test 15.5:
  - Existing `127.0.0.1 example.com` → add `192.168.1.1 example.com` → detect conflict
  - Existing `10.0.0.1 api.example.com` → add `10.0.0.1 example.com` → detect subdomain conflict
  - Conflict override → apply → verify new value overwrites

---

## Phase 16: Import/Export Enhancements

### 16.1 Import from URL

- [x] 16.1.1. Create `core/url_importer.py`:
  - `fetch_hosts_from_url(url: str) -> list[dict]` — download and parse
  - Support common hosts file formats (StevenBlack adblock raw, etc.)
  - Handle redirects (HTTP 301/302)
  - Timeout: 30 seconds
  - Parse patterns: `0.0.0.0 domain.com`, `127.0.0.1 domain.com`
- [x] 16.1.2. Update `gui/import_panel.py`:
  - Add "Import from URL" section above CSV import
  - QLineEdit for URL input
  - QPushButton "Fetch & Preview"
  - Show fetched entries count + preview table
  - "Import to Queue" button
- [x] 16.1.3. Add URL validation:
  - Must be HTTPS (HTTP rejected with warning)
  - Validate URL format before fetch
  - Show error toast if fetch fails
- [x] 16.1.4. E2E Test 16.1:
  - Input `https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts` → fetch → preview → import
  - Input invalid URL → verify rejection
  - Input HTTP (non-HTTPS) → verify warning message
  - Network timeout → verify graceful error handling

### 16.2 Export Profiles (Named Configurations)

- [x] 16.2.1. Create `core/profile_manager.py`:
  - `save_profile(name: str, entries: list[dict]) -> str` — save to JSON in profiles/
  - `load_profile(name: str) -> list[dict]` — load from file
  - `list_profiles() -> list[dict]` — return all profiles with metadata
  - `delete_profile(name: str) -> bool`
  - `export_profile(name: str, path: str) -> bool` — export to CSV
  - `import_profile(path: str) -> str` — import from CSV, return profile name
- [x] 16.2.2. Update `gui/import_panel.py`:
  - Add "Profiles" section
  - QTableWidget showing saved profiles
  - Buttons: "Save Current Queue as Profile", "Load Profile", "Export", "Delete"
  - Profile name input dialog on save
- [x] 16.2.3. E2E Test 16.2:
  - Queue 5 entries → save as "Dev Env" profile → close app → reopen → load "Dev Env" → verify entries restored
  - Export profile → delete → reimport from CSV → verify all entries
  - Load empty profile → verify queue unchanged

### 16.3 Remote Path Import (UNC Support)

- [x] 16.3.1. Update `gui/import_panel.py`:
  - Modify CSV import to accept UNC paths (`\\server\share\file.csv`)
  - Validate UNC path format before opening
  - Handle network share authentication (prompt if needed)
- [x] 16.3.2. Create `utils/file_handler.py`:
  - `read_file_local_or_unc(path: str) -> str` — handle both local and UNC
  - Detect UNC path via `\\` prefix
  - Use `os.path` operations for UNC compatibility
- [x] 16.3.3. E2E Test 16.3:
  - Import CSV from `\\localhost\c$\temp\hosts.csv` → verify works
  - Import from mapped drive `Z:\backups\hosts.csv` → verify works
  - Invalid path → verify error message

---

## Phase 18: UX Enhancements

### 18.1 Theme Toggle (Dark/Light)

- [x] 18.1.1. Create `gui/styles/light.qss`:
  - Light theme with white backgrounds, dark text
  - Similar structure to `dark.qss`
  - Maintain consistent widget spacing and styling
- [x] 18.1.2. Update `gui/main_window.py`:
  - Add theme toggle in Settings dialog
  - Option: "System Default", "Dark", "Light"
  - Persist theme preference in `settings.json`
  - Real-time theme switching without restart
- [x] 18.1.3. Create `gui/styles/__init__.py`:
  - `apply_theme(window, theme_name: str)` — apply selected theme
  - `get_available_themes() -> list[str]`
- [x] 18.1.4. E2E Test 18.1:
  - Switch to Light theme → verify all widgets update
  - Restart app → verify theme persisted
  - System Default → verify follows OS setting

### 18.2 Search in Hosts

- [ ] 18.2.1. Update `gui/inject_panel.py`:
  - Add search bar above queue table
  - Real-time filter as user types
  - Search in IP and domain columns
  - Highlight matching text
  - Show "X of Y entries" count
- [ ] 18.2.2. Create `gui/search_delegate.py`:
  - `SearchHighlighter` class for highlighting matches
  - Case-insensitive search
  - Support regex toggle option
- [ ] 18.2.3. E2E Test 18.2:
  - Queue 50 entries → type search term → verify filtering instant
  - Clear search → verify all entries shown
  - Search with regex toggle → verify pattern matching works

### 18.3 Quick Toggle (Enable/Disable Entries)

- [ ] 18.3.1. Update `core/hosts_writer.py`:
  - Add `format_entries_with_toggle(queue: list[dict])` — support disabled entries
  - Disabled entry format: `# DISABLED: <IP>\t<domain>`
  - `parse_enabled_entries(lines: list[str]) -> list[dict]` — extract only enabled
- [ ] 18.3.2. Update `gui/inject_panel.py`:
  - Add toggle checkbox per row in queue table
  - Visual: disabled rows have strikethrough + grayed out
  - Toggle button: "Disable Selected", "Enable Selected"
- [ ] 18.3.3. E2E Test 18.3:
  - Add 5 entries → disable 2 → apply → verify 2 entries commented in hosts
  - Re-import hosts → verify disabled state preserved
  - Enable disabled entry → apply → verify uncommented

### 18.4 Statistics Dashboard

- [ ] 18.4.1. Create `gui/stats_panel.py`:
  - New tab: "📊 Stats" between Preview and Riwayat
  - Display:
    - Total entries in hosts file
    - Entries added today/week/month
    - Top 10 most used tags
    - Backup frequency chart (if matplotlib available, else table)
    - Success/failure ratio pie chart
- [ ] 18.4.2. Create `core/stats.py`:
  - `get_hosts_stats() -> dict` — aggregate statistics
  - `get_activity_timeline(days: int) -> list[dict]` — for charts
  - `get_tag_usage() -> list[dict]` — sorted by frequency
- [ ] 18.4.3. E2E Test 18.4:
  - Apply several entries → switch to Stats tab → verify counts update
  - Export audit log → verify stats reflect historical data
  - Empty state → verify dashboard shows zeros, not errors

---

## Phase 19: Maintenance & Polish

### 19.1 Backup Rotation (Auto-Cleanup)

- [ ] 19.1.1. Update `core/backup_manager.py`:
  - Add `cleanup_old_backups(max_age_days: int = 30, max_count: int = 50)` — configurable cleanup
  - Add settings in `settings.json`: `backup_retention_days`, `backup_max_count`
  - Run cleanup on app startup
  - Log cleanup actions to audit
- [ ] 19.1.2. Update `gui/backup_panel.py`:
  - Add settings section: "Auto-cleanup after X days", "Keep max Y backups"
  - Show "Last cleanup" timestamp
  - Manual "Run Cleanup Now" button
- [ ] 19.1.3. E2E Test 19.1:
  - Create 60 backups → restart app → verify trimmed to 50
  - Set retention to 7 days → create old backup manually → restart → verify deleted
  - Run cleanup → verify audit log shows cleanup action

### 19.2 Auto-Update Check

- [ ] 19.2.1. Create `core/updater.py`:
  - `check_for_updates() -> dict` — returns `{has_update: bool, version: str, url: str}`
  - Compare current version against remote manifest
  - Support GitHub releases API
  - Timeout: 10 seconds
- [ ] 19.2.2. Update `gui/settings_dialog.py`:
  - Add "Check for Updates" button
  - Show current version label
  - Checkbox: "Auto-check on startup"
  - When update available: show link to download page
- [ ] 19.2.3. E2E Test 19.2:
  - With update available → verify notification shown
  - With no update → verify "You're up to date" message
  - Offline → verify graceful handling, no error popup

### 19.3 Portable Mode

- [ ] 19.3.1. Update `utils/paths.py`:
  - Detect portable mode via `portable.txt` marker file
  - Portable mode: all data stored alongside exe
  - Normal mode: data in `%APPDATA%\HostInject`
  - `get_data_dir() -> Path` — return appropriate data directory
- [ ] 19.3.2. Create portable mode setup:
  - Create `portable.txt` template (empty marker)
  - Update README with portable mode instructions
  - Detect and warn if portable marker conflicts with existing data
- [ ] 19.3.3. E2E Test 19.3:
  - Create `portable.txt` in exe directory → run → verify data in exe dir
  - Remove `portable.txt` → run → verify data in AppData
  - Migrate data from portable to installed mode → verify history preserved

### 19.4 Portable Config (settings.json alongside exe)

- [ ] 19.4.1. Update `utils/paths.py`:
  - `get_settings_path() -> Path` — return portable or normal settings path
  - Check for `settings.json` in exe directory first
  - Fall back to `%APPDATA%`
- [ ] 19.4.2. Update all modules to use `get_settings_path()`
- [ ] 19.4.3. E2E Test 19.4:
  - Create `settings.json` in exe dir → set theme → restart → verify setting loaded
  - Create settings in AppData → delete exe dir settings → verify fallback works

### 19.5 Logging & Debug Mode

- [ ] 19.5.1. Create `utils/logger.py`:
  - `setup_logging(level: str, log_file: Path)` — configure Python logging
  - Log levels: DEBUG, INFO, WARNING, ERROR
  - Rotate log file at 5MB, keep 3 backups
- [ ] 19.5.2. Update `main.py`:
  - Add `--debug` flag for verbose logging
  - Add `--log-file <path>` flag
- [ ] 19.5.3. Update `settings.json` schema:
  - Add `"log_level": "INFO"` setting
  - Add `"debug_mode": false` setting
- [ ] 19.5.4. E2E Test 19.5:
  - Run with `--debug` → verify DEBUG logs in console
  - Run normally → verify only INFO+ logged
  - Log rotation → verify old logs archived

### 19.6 Error Reporting & Crash Handler

- [ ] 19.6.1. Create `utils/crash_handler.py`:
  - `setup_excepthook()` — capture unhandled exceptions
  - Generate crash report in `crash_<timestamp>.json`
  - Include: Python version, PyQt version, traceback, recent log entries
- [ ] 19.6.2. Update `main.py`:
  - Call `setup_excepthook()` on startup
  - Show user-friendly error dialog on crash
  - Offer to open crash report location
- [ ] 19.6.3. E2E Test 19.6:
  - Simulate exception → verify crash report created
  - Read crash report → verify contains relevant info
  - App restart after crash → verify clean state

---

## Phase 20: Performance & Security

### 20.1 Performance: Lazy Loading

- [ ] 20.1.1. Update `gui/main_window.py`:
  - Defer loading of Stats panel until tab selected
  - Defer loading of History panel on startup
- [ ] 20.1.2. Update `core/backup_manager.py`:
  - Add `list_backups_paginated(offset, limit)` for large backup lists
- [ ] 20.1.3. E2E Test 20.1:
  - App startup time → verify < 2 seconds
  - Open Stats tab first time → verify loads within 1 second

### 20.2 Security: Input Sanitization

- [ ] 20.2.1. Update `core/validator.py`:
  - Add `sanitize_entry(entry: dict) -> dict` — strip dangerous characters
  - Reject entries with shell metacharacters: `&`, `|`, `;`, `$`, `` ` ``, `>`, `<`
  - Validate domain doesn't contain path separators
- [ ] 20.2.2. E2E Test 20.2:
  - Input `127.0.0.1 example.com;rm -rf` → verify rejection
  - Input `127.0.0.1 example.com/../etc/passwd` → verify rejection
  - Valid entry with spaces → verify sanitized but accepted

### 20.3 Security: Hosts File Integrity Check

- [ ] 20.3.1. Create `core/integrity.py`:
  - `compute_hosts_hash() -> str` — MD5/SHA256 of hosts file
  - `verify_hosts_integrity(expected_hash: str) -> bool`
  - Store hash before each inject for verification
- [ ] 20.3.2. Update `gui/settings_dialog.py`:
  - Add "Hosts Integrity Monitoring" toggle
  - When enabled: show warning if hosts file changed externally
- [ ] 20.3.3. E2E Test 20.3:
  - External edit hosts file → restart app → verify integrity warning
  - Inject entry → verify hash updated
  - Disable monitoring → verify no warning

---

## Phase 21: Localization

### 21.1 Language Support

- [ ] 21.1.1. Create `locales/` directory structure:
  - `locales/en.json`, `locales/id.json` (English, Indonesian)
  - Key-based string storage
- [ ] 21.1.2. Create `utils/i18n.py`:
  - `load_locale(lang_code: str)` — load language file
  - `_(key: str) -> str` — translate function
  - `get_available_languages() -> list[dict]`
- [ ] 21.1.3. Update all UI strings to use `_()` function
- [ ] 21.1.4. E2E Test 21.1:
  - Switch to English → verify all UI text updated
  - Switch to Indonesian → verify all UI text updated
  - Restart → verify language persisted

---

## Phase 22: Testing & CI/CD

### 22.1 Unit Tests

- [ ] 22.1.1. Setup `tests/` directory:
  - `tests/test_validator.py`
  - `tests/test_backup_manager.py`
  - `tests/test_hosts_writer.py`
  - `tests/conftest.py` — pytest fixtures
- [ ] 22.1.2. Write tests for:
  - All validator functions (IPv4, IPv6, domain, wildcard)
  - Backup rotation logic
  - Entry formatting
  - Duplicate/conflict detection
- [ ] 22.1.3. CI: Add GitHub Actions workflow for running tests on PR

### 22.2 Integration Tests

- [ ] 22.2.1. Create `tests/integration/`:
  - `test_e2e_inject.py` — full inject flow test
  - `test_e2e_undo.py` — undo flow test
  - `test_e2e_import.py` — import/export flow test
- [ ] 22.2.2. Use temp directories for hosts file simulation
- [ ] 22.2.3. Mock UAC elevation for headless testing

### 22.3 UI Tests

- [ ] 22.3.1. Setup `tests/ui/`:
  - `test_main_window.py`
  - `test_inject_panel.py`
  - `test_import_export.py`
- [ ] 22.3.2. Use `pytest-qt` for PyQt testing
- [ ] 22.3.3. Test critical user flows without manual interaction

---

*Tasks v2.0 — Enhancement phases for Host Inject, organized by category, 2026-01-XX*
