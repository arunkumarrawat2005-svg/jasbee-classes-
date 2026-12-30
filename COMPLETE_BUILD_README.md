# Complete Project — Ready to Use

This is your entire `jasbee_classes` project with **everything already
merged in**: your original app, plus Backup & Restore, plus the
Attendance module, plus all the Phase 3 batch-1 changes (pagination
removed, seat assignment shows father's name, advanced sorting, menu
cleanup, new logo). All the settings.py / urls.py / Dockerfile edits are
already done — nothing to copy-paste into Notepad this time.

## How to use this

**This replaces your entire project folder.** Simplest approach:

1. **Back up your current folder first** (just in case) — rename your
   existing `jasbee_classes_docker` folder to `jasbee_classes_docker_old`,
   or copy it somewhere safe.

2. **Extract this zip.** Inside, you'll find a folder called
   `jasbee_classes`. Move that whole folder to where your project was:
   ```
   <path-to>\jasbee_classes\
   ```
   (replacing the old one entirely, since this has everything already merged in).

3. **Copy your `.env` file back in.** This zip does not include your
   `.env` file (it has your database password in it, so it wasn't
   packaged for safety). Copy `.env` from your old/backed-up folder into
   the new one, or recreate it from `.env.example` with your actual
   values.

4. **Rebuild and start:**
   ```cmd
   cd "<path-to>\jasbee_classes"
   docker compose build web
   docker compose up -d
   docker compose exec web python manage.py migrate
   ```
   The rebuild is needed once, because the Dockerfile now installs
   `mysql-client` (required for Backup & Restore). After that, restarts
   don't need a rebuild unless `requirements.txt` changes again.

   **Note:** unlike earlier deliveries, this zip already includes the
   actual migration files (in `core/migrations/`, `attendance/migrations/`,
   `backup_restore/migrations/`) — you do **not** need to run
   `makemigrations` yourself anymore. Just `migrate`. If your database
   already has these tables from a previous attempt, `migrate` will
   simply report "No migrations to apply" and that's correct — nothing
   more to do.

5. **Open `http://localhost:8000/`** (hard refresh — Ctrl+F5 — so the new
   logo isn't served from browser cache).

## Everything included in this build

- ✅ **Backup & Restore** — `/backup-restore/` — full backup, restore,
  history, scheduler, superuser-only — now linked from the Dashboard too
- ✅ **Attendance Management** — `/attendance/` — daily marking, bulk
  actions, log with filters/exports, monthly report — now linked from
  the Dashboard, with a live "Today's Attendance" stat card
- ✅ **Custom billing cycle per student** — each student's Edit page now
  has a simple "Custom Cycle Days" field. Leave it blank to keep the
  original ~1-month cycle exactly as before, or enter any number of days
  (7 for weekly, 90 for quarterly, 365 for yearly, or anything custom) —
  no separate page to manage, it's just a field on the student.
- ✅ **"Reminders" removed from the top nav** — the reminder system
  itself is untouched and fully working (automatic reminders, the
  Reminders log, dashboard stats) — it's just no longer a top-level nav
  link.
- ✅ **Pagination removed** — all lists show every record on one page
- ✅ **Seat assignment** shows Father's Name + live search
- ✅ **Advanced sorting** on the Students page
- ✅ **"Add Student" removed** from the dropdown (page still fully works
  via its existing button)
- ✅ **JASBEE CLASSES logo** applied everywhere (navbar, login, receipts,
  PDF reports, favicon)

## What to check after starting it up

- Login page and navbar show the new logo
- `/backup-restore/` — create a test backup, confirm it downloads
- `/attendance/` — mark a few students, check the dashboard numbers
- Open a student's Edit page — set "Custom Cycle Days" to something like
  90, save, confirm it's remembered (leave it blank on other students to
  confirm they're unaffected)
- Top nav — confirm "Reminders" is gone from the menu, but
  `/reminders/log/` (or wherever your reminder log button/link on the
  dashboard takes you) still works fine
- Students page — try the new "Sort by" dropdown, confirm no page numbers
  at the bottom
- Seat Map → assign a seat → try the search box above the student list
- Everything that worked before (Payments, Reminders, Reports, Due
  Cancellations, Django Admin) still works exactly as before

## Still remaining (not in this build)

- **Item 9 — UI Consistency polish** — the last item on your original
  list. Everything else (1 through 8, and Attendance/Backup & Restore) is
  now in this build. I'd suggest doing the UI polish pass last, once
  you've used the app with all these features for a bit and have a
  feel for anything specific you'd like refined — otherwise it risks
  being guesswork on my end about what "more consistent" means in
  practice for your day-to-day use.
