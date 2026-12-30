# Flow Diagram — Host Inject GUI

## 1. App Startup Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                          STARTUP                                │
└─────────────────────┬───────────────────────────────────────────┘
                      │
                      ▼
        ┌───────────────────────┐
        │  Load settings.json  │
        └───────────┬───────────┘
                    │
                    ▼
        ┌───────────────────────┐
        │  Create dirs:         │
        │  ./backup/            │
        │  ./audit/             │
        └───────────┬───────────┘
                    │
                    ▼
        ┌───────────────────────┐
        │  Init PyQt6 MainWindow│
        └───────────┬───────────┘
                    │
                    ▼
        ┌───────────────────────┐
        │  Load dark.qss theme  │
        └───────────┬───────────┘
                    │
                    ▼
        ┌───────────────────────┐
        │  Load audit log.json  │
        └───────────┬───────────┘
                    │
                    ▼
        ┌───────────────────────┐
        │  Render: Inject Tab   │
        │  (default active)     │
        └───────────┬───────────┘
                    │
                    ▼
              [READY]
```

---

## 2. Inject Tab — Tambah Entry Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                    INPUT FORM                                   │
│                                                                 │
│  IP Address:  [127.0.0.1___________________]                   │
│  Domain:      [myapp.local___________________]                   │
│  [✓] Command  Tag:           [Touchpoint__________]             │
│                                                                 │
│                    [Tambah ke Antrian]                          │
└─────────────────────┬───────────────────────────────────────────┘
                      │
                      │ User fills form
                      ▼
              ┌───────────────┐
              │  Validate     │
              │  (IPv4/IPv6,  │
              │   RFC 1123)   │
              └───────┬───────┘
                      │
         ┌────────────┼────────────┐
         │            │            │
         ▼            ▼            ▼
     [IP Invalid]  [Domain      [OK]
                    Invalid]
         │            │
         ▼            ▼
    Show error   Show error
    toast msg    toast msg
         │            │
         └──────┬─────┘
                ▼
         ┌───────────────┐
         │ Add to Queue  │
         │ (in-memory)   │
         └───────┬───────┘
                 │
                 ▼
         ┌───────────────┐
         │ Refresh       │
         │ QTableWidget  │
         │ (antrian)     │
         └───────────────┘
```

### Form State Logic (Checkbox Command)

```
┌─ Checkbox "Command" ───────────────────┐
│                                         │
│ Unchecked (OFF)                         │
│   → Textbox Tag: DISABLED / HIDDEN     │
│   → Entry written: <IP>\t<domain>       │
│   → Queue column "Command": NO          │
│                                         │
│ Checked (ON)                            │
│   → Textbox Tag: ENABLED                │
│   → Entry written: # <Tag> + IP\tdom    │
│   → Queue column "Command": YES         │
└─────────────────────────────────────────┘
```

---

## 3. Antrian (Queue) Flow

```
┌─────────────────────────────────────────────────────────────────┐
│  Antrian (N)                                                    │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │ # │ Command │ IP             │ Domain                      │  │
│  │───┼─────────┼────────────────┼─────────────────────────────│  │
│  │ 1 │ Yes     │ 10.51.32.45    │ registration-touchpoint…  │  │
│  │ 2 │ No      │ 10.0.0.5       │ api.staging.corp            │  │
│  └───────────────────────────────────────────────────────────┘  │
│                                                                 │
│         [Preview]               [Apply Whitelist]               │
└─────────────────────────────────────────────────────────────────┘
                      │
         ┌────────────┴────────────┐
         │                         │
         ▼                         ▼
   Click "Preview"          Click "Apply"
         │                         │
         ▼                         ▼
   Go to Preview              Spawn Elevated
   Tab                       Process (UAC)
```

---

## 4. Preview Tab Flow

```
┌─────────────────────────────────────────────────────────────────┐
│  Tab: Preview                                                   │
├─────────────────────────────────────────────────────────────────��
│  ┌── Preview Diff ──────────────────────────────────────────┐   │
│  │  File target: C:\Windows\System32\drivers\etc\hosts       │   │
│  │                                                           │   │
│  │  + # Touchpoint                                           │   │
│  │  + 10.51.32.45 registration-touchpoint-uat...            │   │
│  │  +                                                          │   │
│  │  + 10.0.0.5 api.staging.corp                               │   │
│  │  +                                                          │   │
│  │  ⚠ 1 entri duplikat terdeteksi                            │   │
│  └───────────────────────────────────────────────────────────┘   │
│                                                                 │
│                        [Apply Changes]                          │
└─────────────────────────────────────────────────────────────────┘
                      │
                      │ User clicks "Apply Changes"
                      ▼
              ┌───────────────┐
              │  Check Dups   │
              │  (confirm?)   │
              └───────┬───────┘
                      │
                      ▼
              ┌───────────────┐
              │  Create       │
              │  Backup       │
              └───────┬───────┘
                      │
           ┌──────────┴──────────┐
           │                     │
         OK                   FAIL
           │                     │
           ▼                     ▼
     Continue to             Show error
     UAC Elevation           abort inject
           │
           ▼
   ┌───────────────────────┐
   │  Spawn Elevated       │
   │  Process (pywin32)    │
   │  ShellExecute runas   │
   └───────────┬───────────┘
               │
        ┌──────┴──────┐
        │             │
      UAC OK        UAC Cancel
        │             │
        ▼             ▼
   Write to       Show error:
   hosts file     "Elevasi dibatalkan"
        │
        ▼
   ┌───────────────────────┐
   │  Write to hosts file  │
   │  (grouped by tag)     │
   └───────────┬───────────┘
               │
        ┌──────┴──────┐
        │             │
      Success       Fail
        │             │
        ▼             ▼
   Log audit      Show error:
   (action:       "Write gagal"
    inject)       → Run as Admin
        │
        ▼
   Clear queue
   Show toast: OK
```

---

## 5. UAC Elevation Flow

```
┌── Normal (non-admin) process ──┐
│  GUI running                    │
│  - Can READ hosts file          │
│  - Can create backup            │
│  - CANNOT write to hosts        │
└──────────────┬──────────────────┘
               │
               │ User clicks Apply
               ▼
┌────────────────────────────────────────┐
│  pywin32 ShellExecute("runas")        │
│  → Windows UAC Prompt appears         │
└──────────────┬─────────────────────────┘
               │
      ┌────────┴────────┐
      │                 │
   User accepts       User cancels
      │                 │
      ▼                 ▼
  New elevated     Show error
  process spawns   dialog
      │
      ▼
  Write host file
  Log audit
  Notify user
```

---

## 6. Backup Flow

```
┌─────────────────────────────────────────────────────────────────┐
│  BACKUP AUTO (before every inject)                              │
│                                                                 │
│  Before write hosts:                                            │
│  1. Copy C:\...\hosts → backup/hosts.YYYYMMDD-HHmmss.bak       │
│  2. If backup dir has >50 files → delete oldest                 │
│  3. On failure → ABORT inject, show error                       │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  BACKUP MANUAL (Tab Backup)                                     │
│                                                                 │
│  User clicks "Backup Manual" →                                  │
│  Same as auto backup, no inject involved                        │
│  Log action: "backup"                                           │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  RESTORE from Backup (Tab Backup)                               │
│                                                                 │
│  User selects backup → clicks "Restore"                         │
│  → UAC Elevation needed                                         │
│  → Copy backup → overwrite C:\...\hosts                         │
│  → Log action: "restore"                                        │
│  → Notify user                                                  │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  DELETE Backup (Tab Backup)                                     │
│                                                                 │
│  User selects backup → clicks "Hapus"                           │
│  → Confirmation dialog                                          │
│  → Delete .bak file                                             │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  VIEW Backup Content (Tab Backup)                               │
│                                                                 │
│  User clicks "Lihat Isi" →                                      │
│  Open read-only text area showing .bak file content             │
└─────────────────────────────────────────────────────────────────┘
```

---

## 7. Undo Flow

```
┌─────────────────────────────────────────────────────────────────┐
│  Undo Last                                                      │
└─────────────────────┬───────────────────────────────────────────┘
                      │
                      ▼
        ┌───────────────────────┐
        │  Check if undo        │
        │  available?           │
        └───────────┬───────────┘
                    │
         ┌──────────┴──────────┐
         │                     │
      Ada undo              Tidak ada
         │                     │
         ▼                     │
   Find latest backup        Show toast:
   that hasn't been          "Tidak ada
   restored/undone yet       undo tersimpan"
         │
         ▼
   Spawn Elevated Process
         │
         ▼
   Restore hosts from backup
         │
         ▼
   Log action: "undo"
         │
         ▼
   Mark backup as used
   Show success toast
```

---

## 8. Read Mode Flow (No UAC)

```
┌─────────────────────────────────────────────────────────────────┐
│  Button: "Baca File Hosts" (toolbar)                            │
└─────────────────────┬───────────────────────────────────────────┘
                      │
                      ▼
        ┌───────────────────────┐
        │  Read hosts file      │
        │  (no write perm       │
        │   needed)             │
        └───────────┬───────────┘
                    │
         ┌──────────┴──────────┐
         │                     │
      Success               File not found
         │                     │
         ▼                     │
   Show content in          Show error
   read-only QTextEdit      toast
```

---

## 9. Import CSV Flow

```
┌─────────────────────────────────────────────────────────────────┐
│  Tab: Import/Export                                             │
│  [Select CSV File]                                              │
└─────────────────────┬───────────────────────────────────────────┘
                      │
                      ▼
        ┌───────────────────────┐
        │  Parse CSV            │
        │  Format: ip,domain    │
        │  [,tag] (optional)    │
        └───────────┬───────────┘
                    │
         ┌──────────┴──────────┐
         │                     │
      Valid CSV             Invalid CSV
         │                     │
         ▼                     │
   Add each row to           Show error
   queue (same as manual     toast
   add)                      │
         │                     │
         ▼                     │
   Show count:               │
   "X entries imported"      │
```

---

## 10. Export Flow

```
┌─────────────────────────────────────────────────────────────────┐
│  Tab: Import/Export                                             │
│                                                                 │
│  [Export Log CSV]  →  Save as open dialog                       │
│                       →  Write audit/log.json as .csv           │
│                                                                 │
│  [Export Log JSON] →  Save as open dialog                       │
│                       →  Copy audit/log.json to selected path   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 11. Audit Log Flow

```
┌─────────────────────────────────────────────────────────────────┐
│  Tab: Riwayat (History)                                         │
└─────────────────────────────────────────────────────────────────┘
                      │
                      ▼
        ┌───────────────────────┐
        │  Read audit/log.json  │
        └───────────┬───────────┘
                    │
                    ▼
        ┌───────────────────────┐
        │  Render QTableWidget  │
        │  Columns:                                             │
        │  #, Waktu, Aksi, Tag, Status, Baris                  │
        └───────────┬───────────┘
                    │
         ┌──────────┴──────────┐
         │                     │
   [Export CSV]          [Clear All]
         │                     │
         ▼                     ▼
   Save dialog          Confirm dialog
   → Write CSV          → Delete log.json
                        → Rewind table
```

---

## 12. Error Handling Flow (Global)

```
┌─────────────────────────────────────────────────────────────────┐
│  ERROR TYPES & HANDLING                                         │
├────────────────────────┬────────────────────────────────────────┤
│  Error                 │  Handling                             │
├────────────────────────┼────────────────────────────────────────┤
│  File hosts terkunci   │  Toast: "File sedang dipakai, coba    │
│  (app lain)            │  lagi" — abort write                  │
├────────────────────────┼────────────────────────────────────────┤
│  UAC dibatalkan        │  Toast: "Elevasi dibatalkan. Jalankan │
│                        │  sebagai administrator."              │
├────────────────────────┼────────────────────────────────────────┤
│  Duplicate entry       │  Yellow highlight in preview +        │
│                        │  warning text                         │
├────────────────────────┼────────────────────────────────────────┤
│  Invalid IP/domain     │  Disable "Tambah", show validation    │
│                        │  error below field                    │
├────────────────────────┼────────────────────────────────────────┤
│  Backup gagal          │  Abort inject entirely, rollback      │
│                        │  not started, show error toast        │
├────────────────────────┼────────────────────────────────────────┤
│  Write gagal (perm)    │  Toast: "Gagal menulis. Jalankan      │
│                        │  sebagai Administrator."              │
└────────────────────────┴────────────────────────────────────────┘
```

---

## 13. Full End-to-End: Inject with Command Tag

```
START
 │
 ▼
[1] User opens app → Inject tab shown
 │
 ▼
[2] User enters:
     IP: 10.51.32.45
     Domain: registration-touchpoint-uat.api.tc.excelcom.co.id
     [✓] Command ON, Tag: "Touchpoint"
 │
 ▼
[3] User clicks "Tambah ke Antrian"
     → Validated → Added to queue
     → Queue table refreshes (1 row: Yes | 10.51.32.45 | domain)
 │
 ▼
[4] User enters:
     IP: 10.0.0.5
     Domain: api.staging.corp
     [ ] Command OFF, Tag: (disabled)
 │
 ▼
[5] User clicks "Tambah ke Antrian"
     → Added to queue
     → Queue table: 2 rows
 │
 ▼
[6] User clicks "Preview"
     → Switches to Preview tab
     → Shows diff:
         + # Touchpoint
         + 10.51.32.45 registration-touchpoint-uat...
         +
         + 10.0.0.5 api.staging.corp
     → If duplicate found → yellow warning
 │
 ▼
[7] User clicks "Apply Changes"
     → Creates backup: backup/hosts.20261029-103000.bak
     → Spawns elevated process (UAC prompt)
     → User accepts UAC
 │
 ▼
[8] Elevated process writes to hosts:
     (appends at end of file)
     # Touchpoint
     10.51.32.45 registration-touchpoint-uat.api.tc.excelcom.co.id
     
     10.0.0.5 api.staging.corp
 │
 ▼
[9] Logs audit entry to audit/log.json
     {
       "timestamp": "2026-09-29T10:30:00",
       "action": "inject",
       "tag": "Touchpoint",
       "entries": [...],
       "status": "success",
       "backup_path": "D:\\...\\backup\\hosts.20261029-103000.bak"
     }
 │
 ▼
[10] Clears queue
     Shows success toast
     Returns to Inject tab
      │
      ▼
    END
```

---

## 14. Full End-to-End: Undo

```
START
 │
 ▼
[1] User clicks [↩️ Undo] in toolbar
 │
 ▼
[2] App checks for unused backups
     (backups not used by undo/restore)
 │
 ▼
[3] Finds latest backup:
     backup/hosts.20261029-103000.bak
 │
 ▼
[4] Spawns elevated process (UAC prompt)
     User accepts
 │
 ▼
[5] Restores hosts from backup
 │
 ▼
[6] Logs audit entry:
     { "action": "undo",
       "backup_path": "D:\\...\\backup\\hosts.20261029-103000.bak",
       "status": "success" }
 │
 ▼
[7] Marks backup as "used"
     Shows success toast
     │
     ▼
   END
```

---

*Flow v1.0 — Generated from PRD v1.1, 2026-09-29*
