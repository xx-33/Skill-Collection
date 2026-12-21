---
name: windows-disk-audit-and-migrate
version: 1.1.0
description: >-
  Safe Windows disk space auditing, four-tier risk-classified cleanup planning
  (A/B/C/D), and zero-data-loss migration of large application/cache/agent
  directories off the system drive (C:) via verified copy plus NTFS directory
  junctions (`mklink /J`). Use this skill whenever the user says their C: drive
  is running out of space, wants a prioritized cleanup checklist, or wants to
  relocate heavy app/tool data folders to another drive without breaking apps or
  losing history. Skip for routine single-file deletion or non-Windows tasks.
---

# Windows Disk Audit & Safe Directory Migration

Never blindly delete files on a user's system drive. Follow a strict
**Read-Only Audit → A/B/C/D Risk Classification → Explicit Confirmation →
Verified Copy + Junction Migration → Post-Check** discipline.

## Hard Safety Rules

1. **Audit is 100% read-only**: produce a clear size breakdown and risk-tiered
   table before touching a single file.
2. **Never delete personal user files unprompted**: `Desktop`, `Documents`,
   `Downloads`, `Pictures`, chat histories, and project source trees are never
   auto-deleted.
3. **Prefer Recycle Bin or staging archive over irreversible delete** unless
   the target is an explicitly verified rebuildable cache (Tier A).
4. **Stop owning processes before migrating**: moving an active SQLite DB,
   Electron profile, or IDE storage directory while the app is running corrupts
   state or silently drops history.

## Workflow

### Step 1: Read-Only Disk Audit

Run the bundled read-only audit script [audit_disk_usage.py](./scripts/audit_disk_usage.py)
to inspect drive free space and locate the largest folders under user profile,
`AppData`, and common cache/package roots:

```powershell
python scripts/audit_disk_usage.py --drive C --top 20
```

### Step 2: Present an A / B / C / D Prioritized Cleanup & Migration Plan

Group findings strictly into four clear tiers so the user can approve by letter
or item number (e.g., "clean A1–A3 and migrate B1"):

| Tier | Safety Level | Typical Targets | Action |
| :--- | :--- | :--- | :--- |
| **A (Safe Clean)** | Rebuildable caches & temp files | `%TEMP%`, browser/Electron `Cache`/`Code Cache`/`GPUCache`, `pip`/`uv`/`npm`/`pnpm` download caches, Windows Update delivery cache | Safe to clear once owning app is closed |
| **B (Safe Migrate)** | Large app/agent data that must be kept | Large `~/.codex`, `~/.codebuddy`, `~/.workbuddy`, `~/.gemini`, Docker/WSL vhdx, Android SDK/AVD, IDE caches, chat media folders | **Do NOT delete**—relocate to secondary drive (`D:`/`E:`) via verified copy + NTFS Junction |
| **C (Review First)** | User downloads, installers, old backups | `Downloads/*.exe`/`*.zip`, old `.bak` folders, duplicate archives, Recycle Bin | Show exact list & sizes; let user cherry-pick |
| **D (Do Not Touch)** | OS core & active credentials/configs | `C:\Windows\WinSxS`, `System32`, active `.ssh`, credential stores, unknown AppData databases | Explicitly marked hands-off |

Always state **estimated size / recoverable GB** per item before asking for approval, and close the plan with a **Summary & Reconciliation Table** so the user sees both per-tier subtotals and the full-disk picture:

| Summary Row | Meaning | Note |
| :--- | :--- | :--- |
| **A Total** | Safe-to-clean subtotal | Immediately reclaimable via deletion |
| **B Total** | Safe-to-migrate subtotal | Preserved on target drive; reclaimed on `C:` only after deleting `.pre-migrate-bak` |
| **C Total** | Review-first subtotal | Upper bound only; user cherry-picks |
| **D Total** | Do-not-touch subtotal | System/core/active-data footprint (explicitly mark any OS-protected or unscanned paths) |
| **All-Tiers Total (A+B+C+D)** | Grand total across every tier | Cross-check against the drive's actual **Used GB** and note any unscanned/uncategorized gap |

Also state **projected free space on the target drive** (before → after) for the recommended action set so totals are never misread as all-deletable.

### Step 3: Zero-Data-Loss Directory Migration (NTFS Junction Pattern)

When moving a large tool/app folder from `C:\Users\<user>\<dir>` to
`<TARGET_DRIVE>\<dest>\<dir>` (e.g., `D:\MigratedData\<dir>`):

1. **Close owning apps completely** and verify no lingering process holds file
   locks (`Get-Process` / Task Manager).
2. **Copy with integrity verification** (never `Move-Item` across volumes in one
   step, because an interrupted cross-volume move leaves split state):
   ```powershell
   robocopy "C:\Users\<user>\<dir>" "D:\MigratedData\<dir>" /E /COPY:DAT /DCOPY:DAT /R:2 /W:2 /MT:8 /NFL /NDL
   ```
   Confirm `robocopy` exit code `< 8` (0–7 indicate success/normal copy; `>= 8`
   indicates copy errors—**abort immediately** if `>= 8`).
3. **Compare file count & total size** between source and destination.
4. **Rename original as rollback safety net** (do not delete yet!):
   ```powershell
   Rename-Item "C:\Users\<user>\<dir>" "<dir>.pre-migrate-bak"
   ```
5. **Create NTFS directory junction** (no admin UAC required on standard Windows
   user directories):
   ```powershell
   cmd /c mklink /J "C:\Users\<user>\<dir>" "D:\MigratedData\<dir>"
   ```
6. **Verify app launches normally and sees all history/settings**.
7. **Only after user confirms everything works**, remove the `.pre-migrate-bak`
   folder to reclaim C: drive space.

### Step 4: Final Space Verification

Report before/after free space on the system drive, exact junctions created,
and any leftover `.pre-migrate-bak` rollback folders awaiting final cleanup.
