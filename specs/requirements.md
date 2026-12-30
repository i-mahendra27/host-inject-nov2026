# Requirements — Host Inject GUI

## 1. Overview

### 1.1 Purpose
Membuat aplikasi GUI (Graphical User Interface) untuk menyuntikkan (inject) entri whitelist baru ke file hosts (`C:\Windows\System32\drivers\etc\hosts`) secara aman, terstruktur, dan auditabel.

### 1.2 Problem Statement
- Mengedit file hosts manual rentan human error (format salah, duplikat, typo).
- Tidak ada riwayat perubahan (no audit trail).
- Whitelist baru sering ditambahkan satu per satu tanpa validasi.

### 1.3 Solution
Aplikasi standalone (Python + PyQt6) dengan fitur:
- Tambah baris whitelist via form input.
- Preview diff sebelum apply.
- Auto-backup file hosts sebelum modifikasi.
- Riwayat inject (audit log).
- Undo satu langkah terakhir.

### 1.4 Target Platform
- Windows 10/11 (primary)
- Target file: `C:\Windows\System32\drivers\etc\hosts`

---

## 2. Users & Personas

| Persona | Role | Goal |
|---------|------|------|
| **Admin IT** | Primary user | Menambah whitelist domain/IP ke file hosts secara cepat & aman |
| **Developer** | Secondary | Menguji environment lokal (localhost aliases) |
| **End-user (non-tech)** | N/A | Aplikasi dirancang self-explanatory |

---

## 3. Functional Requirements

### FR-01: Tambah Whitelist Entri (Command Format)
- Form input terdiri dari:
  - **IP Address** (default `127.0.0.1`, validate: IPv4/IPv6 format)
  - **Domain/Hostname** (contoh: `registration-touchpoint-uat.api.tc.excelcom.co.id`)
  - **Checkbox "Command"** — ketika dicentang (aktif), textbox Command/tag muncul; ketika tidak dicentang (nonaktif), entry di-inject tanpa command/tag (format biasa).
  - **Textbox Command / Tag** (hanya aktif saat checkbox "Command" dicentang)
    - Contoh: `Touchpoint`, `Staging`, `Internal API`, dll.
    - Entry dengan tag sama digabung dalam satu block komentar.
- Tombol **"Tambah ke Antrian"** — simpan sementara di memory queue.
- Validasi client-side: IP valid, domain sesuai RFC 1123.
- Tidak langsung apply ke file — wajib review dulu.

#### Format Output di File Hosts

**Mode normal** (checkbox Command **nonaktif**):
```hosts
127.0.0.1    myapp.local
```

**Mode command** (checkbox Command **aktif**, tag diisi):
```hosts
# Touchpoint
10.51.32.45 registration-touchpoint-uat.api.tc.excelcom.co.id

# Staging
10.51.32.50 api.staging.corp
```

- Saat checkbox Command **nonaktif**, entry ditulis tanpa komentar, langsung baris `IP\tdomain`.
- Saat checkbox Command **aktif**, setiap tag baru membuat baris komentar `# <Tag>` sebelum entry.
- Entry dengan tag sama akan berada dalam satu block komentar yang sama.
- Jika checkbox Command nonaktif, kolom Tag di antrian & preview ditampilkan kosong.

### FR-02: Antrian & Preview
- Menampilkan daftar entri yang telah dimasukkan dalam list view.
- Setiap item punya tombol **"Hapus"** (remove dari antrian).
- Tombol **"Preview"** membuka panel yang menunjukkan:
  - Baris baru yang akan ditambahkan.
  - Apakah entri sudah ada (deteksi duplikat).
  - Lokasi file target.
- Tombol **"Apply"** → menulis ke file hosts (butuh UAC elevation).

### FR-03: UAC Elevation
- Aplikasi berjalan normal tanpa admin, tapi **"Apply"** memerlukanelevasi.
- Saat klik Apply, spawn process baru dengan `runas` verb (UAC prompt muncul).
- Jika user cancel UAC → tampilkan pesan error jelas.

### FR-04: Backup Otomatis
- Sebelum menulis, salin file hosts ke folder backup:
  ```
  <install_dir>/backup/hosts.YYYYMMDD-HHmmss.bak
  ```
- Nama backup mengikuti format timestamp: `hosts.YYYYMMDD-HHmmss.bak`
- Maksimum 50 backup terakhir (yang lama dihapus otomatis saat batas terlampaui).
- Backup dilakukan **sebelum** write operation — gagal backup = abort inject.

### FR-05: Audit Log
- Simpan semua operasi inject ke file JSON:
  ```
  <install_dir>/audit/log.json
  ```
- Folder `audit/` dibuat otomatis saat pertama kali dijalankan.
- Struktur per entry:
  ```json
  {
    "timestamp": "2026-09-29T10:30:00",
    "action": "inject",
    "tag": "Touchpoint",
    "entries": [
      {"ip": "10.51.32.45", "domain": "registration-touchpoint-uat.api.tc.excelcom.co.id"},
      {"ip": "10.51.32.50", "domain": "api.staging.corp"}
    ],
    "status": "success",
    "backup_path": "<install_dir>/backup/hosts.20260929-103000.bak"
  }
  ```
- **Undo** akan mencatat entry audit terpisah dengan `"action": "undo"`.
- Menu **"Riwayat"** menampilkan log dalam tabel read-only.

### FR-06: Undo
- Tombol **"Undo Last"** mengembalikan file hosts ke backup terakhir.
- Hanya aktif jika ada backup yang belum digunakan untuk undo.
- Setelah undo, tampilkan notifikasi berhasil.

### FR-07: Read Mode (Tanpa Elevasi)
- Tombol **"Baca File Hosts"** membaca isi file tanpa write permission.
- Menampilkan konten di text area read-only.
- Berguna untuk cek kondisi saat ini tanpa UAC.

### FR-08: Import dari File
- Tombol **"Import CSV"** memungkinkan import banyak entri sekaligus.
- Format CSV: `ip,domain` (header opsional).
- Parsing dan masuk ke antrian yang sama.

### FR-09: Ekspor
- Tombol **"Export Log"** mengekspor audit log ke CSV/JSON.

### FR-10: Backup Manager (Panel Backup)
- Panel **"Backup"** menampilkan daftar semua file backup di folder:
  ```
  <install_dir>/backup/
  ```
- Setiap item menampilkan: nama file (timestamp), ukuran, jumlah baris entry.
- Aksi per backup:
  - **"Restore"** — kembalikan file hosts dari backup terpilih (butuh UAC).
  - **"Lihat Isi"** — tampilkan isi backup di text area read-only.
  - **"Hapus"** — hapus file backup (dengan konfirmasi).
- Tombol **"Backup Manual"** — buat backup langsung tanpa inject (untuk snapshot kondisi saat ini).
- Restore juga dicatat di audit log dengan `"action": "restore"`.

---

## 4. Non-Functional Requirements

| ID | Requirement | Detail |
|----|-------------|--------|
| NFR-01 | Performa | UI tetap responsive, buka file hosts < 2s |
| NFR-02 | Keamanan | Tidak menyimpan password — hanya UAC elevation saat apply |
| NFR-03 | Reliability | Backup selalu dibuat sebelum write, rollback aman |
| NFR-04 | Usability | Self-explanatory, minimal 3 klik untuk inject satu domain |
| NFR-05 | Compatibility | Windows 10 & 11, Python 3.10+ |
| NFR-06 | Portability | Standalone executable (PyInstaller, ~80–120 MB karena Qt runtime) |

---

## 5. Technical Architecture

### 5.1 Tech Stack
- **Language**: Python 3.10+
- **GUI Framework**: **PyQt6** (modern look, native Windows feel, QSS stylesheet support)
- **UAC Elevation**: `pywin32` — `win32api.ShellExecute` dengan verb `runas`
- **Packaging**: PyInstaller → standalone `.exe` (~80–120 MB karena Qt runtime)
- **Config & Data Storage**: JSON files di folder install (bukan `%APPDATA%`):
  - `<install_dir>/audit/log.json` — audit log
  - `<install_dir>/settings.json` — pengaturan aplikasi (theme, default IP, default tag, dll)

### 5.1.1 Styling & Design
- **QSS (Qt Style Sheets)** — dark/modern theme, rounded widget, custom palette
- **Qt Icons** — `QtGui.QIcon` dari `assets/` atau built-in `qtawesome`/`fontawesome`
- **Font**: Segoe UI (native Windows) atau Roboto via QSS
- **Layout**: QVBoxLayout / QHBoxLayout + QGridLayout untuk form, QTabWidget untuk navigasi utama

### 5.2 Directory Structure
```
host-inject/
├── main.py                  # Entry point
├── gui/
│   ├── __init__.py
│   ├── main_window.py       # QMainWindow utama + tab navigation
│   ├── inject_panel.py      # Form input + queue list (QTableWidget)
│   ├── preview_panel.py     # Preview diff (QTextEdit read-only)
│   ├── history_panel.py     # Audit log viewer (QTableWidget)
│   ├── backup_panel.py      # Backup manager (QTableWidget + actions)
│   └── styles/
│       └── dark.qss         # Qt Style Sheets untuk tema gelap modern
├── core/
│   ├── __init__.py
│   ├── hosts_writer.py      # Logic write hosts + UAC via pywin32
│   ├── hosts_reader.py      # Logic read hosts
│   ├── validator.py         # IP & domain validation
│   ├── backup_manager.py    # Backup & restore (folder: ./backup/)
│   └── audit_logger.py      # Audit log management
├── utils/
│   ├── __init__.py
│   └── paths.py             # Path helpers
├── assets/
│   ├── icon.ico
│   └── icons/               # Custom SVG/PNG icons untuk tombol
├── backup/                  # Folder backup otomatis (hosts.YYYYMMDD-HHmmss.bak)
├── audit/                   # Folder audit log (log.json)
├── specs/
│   └── PRD.md               # File ini
├── settings.json            # Konfigurasi aplikasi
├── requirements.txt
└── README.md
```

### 5.3 Data Flow
```
User input (IP + Domain + Tag) → Validator → Queue → Preview Panel
                                    ↓
                              User clicks Apply
                                    ↓
                              Backup Manager (copy to ./backup/)
                                    ↓
                              UAC Elevation (spawn elevated process)
                                    ↓
                              Hosts Writer (write grouped by tag)
                                    ↓
                              Audit Logger (log result to ./audit/)
                                    ↓
                              UI Notification (success/error)
```

---

## 6. User Interface Mockup

Layout berbasis **QTabWidget** dengan tema gelap modern (QSS dark theme).

```
+-----------------------------------------------------------------------+
|  Host Inject v1.0                    [read] [undo] [settings] [exit]  |
+-----------------------------------------------------------------------+
|  [ Inject ]  [ Preview ]  [ Riwayat ]  [ Backup ]  [ Import/Export ]  |
+-----------------------------------------------------------------------+
|                                                                       |
|  +-- Tambah Whitelist ----------------------------------------------+  |
|  |                                                                  |  |
|  |  IP Address    [127.0.0.1__________________________________]     |  |
|  |  Domain        [myapp.local__________________________________]     |  |
|  |                                                                  |  |
|  |  [x] Command          Tag/Command  [Touchpoint______________]     |  |
|  |                                                                  |  |
|  |            [Add to Queue]                                        |  |
|  |                                                                  |  |
|  +------------------------------------------------------------------+  |
|                                                                       |
|  +-- Antrian (2) ---------------------------------------------------+  |
|  |                                                                  |  |
|  |  #  | Command | IP             | Domain                         |  |
|  |  ---+---------+----------------+--------------------------------|  |
|  |  1  |  Yes    | 10.51.32.45    | registration-touchpoint...    |  |
|  |  2  |  No     | 10.0.0.5       | api.staging.corp              |  |
|  |                                                                  |  |
|  +------------------------------------------------------------------+  |
|                                                                       |
|                    [Preview]     [Apply Whitelist]                    |
|                                                                       |
+-----------------------------------------------------------------------+


=== Tab "Preview" ===
+-----------------------------------------------------------------------+
|  +-- Preview Diff --------------------------------------------------+  |
|  |  File target: C:\Windows\System32\drivers\etc\hosts            |  |
|  |                                                                   |  |
|  |  + # Touchpoint                                                 |  |
|  |  + 10.51.32.45 registration-touchpoint-uat.api.tc.excelcom.co.id |  |
|  |  + # Staging                                                    |  |
|  |  + 10.0.0.5    api.staging.corp                                 |  |
|  |                                                                   |  |
|  |  [warning] 1 entri duplikat terdeteksi                           |  |
|  |                                                                   |  |
|  +------------------------------------------------------------------+  |
|                              [Apply Changes]                          |
+-----------------------------------------------------------------------+


=== Tab "Riwayat" ===
+-----------------------------------------------------------------------+
|  +-- Audit Log ----------------------------------------------------+  |
|  |                                                                  |  |
|  |  #  | Waktu          | Aksi   | Tag        | Status  | Baris    |  |
|  |  ---+----------------+--------+------------+---------+----------|  |
|  |  1  | 29-09 10:30:00 | inject | Touchpoint | OK      |    2     |  |
|  |  2  | 28-09 09:15:00 | undo   | --         | OK      |    0     |  |
|  |                                                                  |  |
|  +------------------------------------------------------------------+  |
|                    [Export CSV]  [Clear All]                         |
+-----------------------------------------------------------------------+


=== Tab "Backup" ===
+-----------------------------------------------------------------------+
|  +-- Backup Manager ------------------------------------------------+  |
|  |  Folder: <install_dir>/backup                                      |  |
|  |                                      [Manual Backup]             |  |
|  +------------------------------------------------------------------+|
|  |  Nama File                  | Tanggal        | Ukuran  | Aksi   ||
|  |  ---------------------------+----------------+---------+--------+|
|  |  hosts.20260929-103022.bak  | 29-09 10:30    |  4.2 KB |Restore ||
|  |  hosts.20260928-091505.bak  | 28-09 09:15    |  3.8 KB |Restore ||
|  +------------------------------------------------------------------+|
+-----------------------------------------------------------------------+


=== Tab "Import/Export" ===
+-----------------------------------------------------------------------+
|  +-- Import -------------------------------------------------------+  |
|  |  [Select CSV File]  Format: ip,domain[,tag] (header optional)    |  |
|  |  [Import to Queue]                                             |  |
|  +------------------------------------------------------------------+  |
|                                                                       |
|  +-- Export --------------------------------------------------------+  |
|  |  [Export Log CSV]                                                |  |
|  |  [Export Log JSON]                                               |  |
|  +------------------------------------------------------------------+  |
+-----------------------------------------------------------------------+
```

---

## 7. Error Handling

| Error | Handling |
|-------|----------|
| File hosts terkunci (app lain) | Tampilkan pesan: "File sedang dipakai, coba lagi" |
| UAC dibatalkan user | Tampilkan: "Elevasi dibatalkan. Jalankan sebagai administrator." |
| Duplicate entry | tandai di preview dengan warna kuning + peringatan |
| Invalid IP/domain | Disable tombol Tambah, tampilkan validasi error |
| Backup gagal | Abort inject, tampilkan error, jangan tulis file |
| Write gagal (permission) | Arahkan user untuk Run as Admin |

---

## 8. Milestones

| Milestone | Deliverable | Target |
|-----------|-------------|--------|
| M1 | Skeleton GUI + Input Form | Week 1 |
| M2 | Antrian + Preview Panel | Week 1 |
| M3 | Backup + Write Logic + UAC | Week 2 |
| M4 | Audit Log + Undo | Week 2 |
| M5 | Import/Export + Polish | Week 3 |
| M6 | Testing + PyInstaller build | Week 3 |

---

## 9. Out of Scope (Future)

- Support Linux/macOS path
- Real-time sync ke多台机器
- GUI theme switching
- Automatic refresh DNS cache (ipconfig /flushdns integration) — *low priority, bisa ditambahkan nanti*
- Web-based dashboard

---

## 10. Success Metrics

- ✅ Bisa inject 100 entri dalam < 5 detik
- ✅ 0 data loss (backup selalu tersedia sebelum write)
- ✅ Undo berhasil 100% setelah inject
- ✅ User bisa memahami workflow tanpa dokumentasi

---

*Requirements v1.1 — Generated from PRD v1.1, 2026-09-29*
