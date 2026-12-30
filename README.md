# Jasbee Classes — Library / Coaching Management System

A secure, admin-only management system built with **Django**, **Bootstrap 5**, and **MySQL**.
Tracks students, daily attendance ("routine"), payments, and sends automated fee reminders.

---

## 1. What's included

| Feature | How it's implemented |
|---|---|
| Student records (name, phone, father's name & phone, DOB, unique ID, address, email) | `core.models.Student` — student ID is auto-generated as `JC-<year>-<seq>` |
| Fixed total fee per student, with running balance | Each student has a `total_fee` agreed when they join. Payments are recorded against it; `amount_due()` = total fee minus total paid, shown everywhere (dashboard, student list, student detail, balance sheet) |
| Automated, self-pacing payment reminders | `core/management/commands/send_payment_reminders.py` — emails any active student with `amount_due() > 0`, skipping anyone reminded within the last `REMINDER_INTERVAL_DAYS` (default 7) so nobody gets spammed |
| Balance sheet: cash vs. online, plus total still to recover | `/payments/balance-sheet/` view, with a date-range filter and a Chart.js doughnut chart |
| CSV export of all student data | `/students/export/` (and an "Export selected" action in the admin) — one row per student with every field plus fee/paid/due |
| Admin-only data entry | Django admin (`/admin/`) is the primary data-entry tool; a lighter staff dashboard handles day-to-day payment recording |
| Security | Site-wide login requirement, staff-only views, throttled login attempts, HTTPS-enforced cookies & HSTS in production, CSRF protection (on by default in Django) |
| Responsive frontend | Bootstrap 5 + Bootstrap Icons, mobile-first templates, works across phone/tablet/desktop |
| Interactive seat map | Separate `seating` app — visual classroom layout matching your seat plan, click-to-view occupant, one-click assign/free/transfer, live occupancy stats |
| Custom admin portal | Every day-to-day task (students, payments, reminders, reports, export) has a friendly page in the app itself — staff never need to open the raw Django admin. That stays available for superusers only, under **Django Admin** in the nav. |

---

## 2b. Custom Admin Portal

The dashboard (`/`) is now a hub: stat cards up top, a row of module cards (Students, Payments,
Seat Map, Reminders, Reports, Export), then outstanding balances / recent activity below.

**Full CRUD, not just view:**
- **Students** (`/students/`) — add, view, edit, delete, with search (name/ID/phone) and an
  active/inactive filter, paginated 25 per page.
- **Payments** (`/payments/`) — add, edit, delete, with search (student/note) and a cash/online
  filter, paginated.
- **Seat assignments** — via the Seat Map (`/seats/`), covered above.
- **Reminders** (`/reminders/`) — a log of every reminder email sent, plus a "Send reminders now"
  button for an on-demand run (in addition to the scheduled `send_payment_reminders` cron job).

**Role split:** staff accounts see and use only this portal. The raw Django admin link only
appears in the nav for superusers — it's still there for developers/troubleshooting (visit
`/admin/` directly any time), just not surfaced to regular staff day-to-day.

**Nothing about your data changed.** This was built entirely as new views/forms/templates on top
of the existing `Student`/`Payment`/`ReminderLog` models — no migrations were needed for this
feature.

---

## 2a. Seat Map module

Lives entirely in its own Django app (`seating/`) so it's fully decoupled from the core
student/payment system — nothing in `core/` was modified to add this.

- **`Seat`** — one row per physical seat, with `row`/`col` grid coordinates used to render the
  map. The 84 seats and their positions are loaded automatically by a data migration
  (`seating/migrations/0002_load_seats.py`), built from the classroom layout you provided.
- **`SeatAssignment`** — links a `Seat` to a `core.Student` one-to-one in both directions, so the
  database itself guarantees no seat ever has two occupants and no student ever holds two seats
  at once (enforced by a `UNIQUE` constraint, not just application logic).
- **Transfers just work**: assigning a student who already has a seat automatically frees their
  old seat first — no separate "unassign then reassign" steps needed.
- Visit `/seats/` (also in the nav bar) for the live map: green = available, red = occupied,
  click any seat for details, with summary stats (total/occupied/available/occupancy %) above
  the grid. Everything is read fresh from the database on each page load, so it's always current
  — no caching or manual refresh needed.
- If your classroom layout ever changes, edit the `SEAT_LAYOUT` list at the top of
  `seating/migrations/0002_load_seats.py` and add a new small migration, or just edit seats
  directly in the Django admin under **Seating → Seats**.

---

## 1b. Running with Docker (recommended for local development)

This avoids every "wrong folder" / "stale file" / "did collectstatic run" headache — the
container always builds from exactly what's on disk, and your code folder is bind-mounted in,
so edits take effect immediately without a rebuild.

**First time:**
```powershell
copy .env.example .env
# edit .env — at minimum set DJANGO_SECRET_KEY, DB_PASSWORD, DB_ROOT_PASSWORD, and DEBUG=True
docker compose up --build
```

**Every time after that:**
```powershell
docker compose up
```

This starts two containers: `db` (MySQL 8, with a named volume so your data survives restarts)
and `web` (Django, running `migrate` then `runserver` automatically on every startup — safe to
run repeatedly, it's a no-op when there's nothing new to migrate). The app is at
`http://127.0.0.1:8000/` same as before.

**Live-reload:** your project folder is mounted straight into the container, so editing any
`.py`, `.html`, or `.css` file on your machine is picked up immediately by Django's own
auto-reloader — exactly like running `manage.py runserver` directly, just inside a container
that's guaranteed to have the current files. You only need `--build` again if `requirements.txt`
changes.

**One-off management commands** (createsuperuser, sync_seat_layout, send_payment_reminders,
etc.) — run them inside the running container:
```powershell
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py sync_seat_layout
```

**Stopping:** `docker compose down` (add `-v` to also wipe the MySQL data volume — don't use
`-v` if you want to keep your data for next time).

---

## 2. Project structure

```
jasbee_classes/
├── manage.py
├── requirements.txt
├── .env.example
├── jasbee_classes/          # project settings, root urls
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
└── core/                    # the app
    ├── models.py            # Student, MonthlyFeeRecord, Payment, ReminderLog, ReportLog
    ├── admin.py             # Django admin configuration (primary data-entry surface)
    ├── views.py             # staff dashboard, check-in/out, payments, fee records, reports, balance sheet
    ├── forms.py
    ├── urls.py
    ├── photos.py            # student photo thumbnailing + orphaned-file cleanup (signals)
    ├── reports.py           # Excel/PDF report + receipt generation, shared by views & commands
    ├── middleware.py        # LoginRequiredMiddleware — locks the whole site behind login
    ├── backends.py          # throttled login (lockout after repeated failures)
    ├── management/commands/send_payment_reminders.py
    ├── management/commands/send_payment_reports.py
    ├── templates/           # Bootstrap 5 templates
    └── static/core/css/custom.css
```

---

## 3. Local setup (step by step)

### 3.1 Prerequisites
- Python 3.11+
- MySQL Server 8+ running locally (or accessible remotely)
- On Ubuntu/Debian, install MySQL's dev headers before `pip install`:
  ```bash
  sudo apt-get install default-libmysqlclient-dev build-essential pkg-config
  ```

### 3.2 Create the database
```sql
CREATE DATABASE jasbee_classes CHARACTER SET utf8mb4;
CREATE USER 'jasbee_user'@'localhost' IDENTIFIED BY 'use-a-strong-password';
GRANT ALL PRIVILEGES ON jasbee_classes.* TO 'jasbee_user'@'localhost';
FLUSH PRIVILEGES;
```

### 3.3 Set up the Python environment
```bash
python3 -m venv venv
source venv/bin/activate          # venv\Scripts\activate on Windows
pip install -r requirements.txt
```

### 3.4 Configure environment variables
```bash
cp .env.example .env
# then edit .env with real values: SECRET_KEY, DB credentials, email credentials
```
For local development you can set `DEBUG=True` in `.env` so you're not forced onto HTTPS.

### 3.5 Run migrations and create the first admin account
```bash
python manage.py migrate
python manage.py createsuperuser
```
This superuser is your admin login — it's the only kind of account this system expects.
Regular ("student") users are never created; students are just database records, not logins.

### 3.6 Run the dev server
```bash
python manage.py runserver
```
Visit `http://127.0.0.1:8000/` — you'll be redirected to the login page. Sign in with the
superuser you just created.

---

## 4. Day-to-day usage

- **Add a student:** Dashboard → Students → "Add student (admin panel)", or go straight to
  `/admin/core/student/add/`. Fill in name, phone, father's name & phone, DOB, address, email,
  and monthly fee. The Student ID is generated for you.
- **Check a student in/out:** Dashboard → Attendance. Pick a student to check in; check them
  out again when they leave. Every check-in is a permanent row — nothing is overwritten.
- **Record a payment:** Dashboard → Record Payment. Choose cash or online, the month it covers,
  and an optional reference note (useful for online transaction IDs).
- **View a student's full history:** Students → click a student. You'll see every enrollment
  period, every attendance row, and every payment — including from before they left and
  rejoined, if that ever happens.
- **See the balance sheet:** Dashboard → Balance Sheet. Filter by this month / last month /
  this year / all time, and see the cash-vs-online split as both numbers and a chart.
- **A student leaves:** In the admin panel, set their enrollment period's `left_date` and
  uncheck `is_active` on the Student record. Their entire history stays intact.
- **A student returns:** Add a new `EnrollmentPeriod` for them (via the Student's inline in
  admin) and re-check `is_active`. Their old attendance/payments are still linked and visible
  in their history — new attendance/payments will attach to the new period automatically.

---

## 5. Automated payment reminders

Reminders are sent by a management command, not a background worker, so you schedule it with
your OS's task scheduler (cron on Linux, Task Scheduler on Windows, or your hosting platform's
cron feature).

Test it first without sending anything:
```bash
python manage.py send_payment_reminders --dry-run
```

Then schedule it, e.g. daily at 9 AM via `crontab -e`:
```
0 9 * * * /path/to/venv/bin/python /path/to/jasbee_classes/manage.py send_payment_reminders >> /path/to/jasbee_classes/logs/reminders.log 2>&1
```

**Two modes, chosen automatically per student:**
- **Legacy balance mode** (default — every existing student today, since `monthly_fee` is blank):
  unchanged from before. Emails active students with an outstanding balance, spaced out by
  `REMINDER_INTERVAL_DAYS` per student.
- **Monthly-cycle mode** (opt-in — set a student's `monthly_fee`): each run opens any
  `MonthlyFeeRecord` cycles that have come due (one month after the last cycle, or admission
  date for the first one) — carrying forward the previous cycle's fee as a starting point, which
  admins can then edit per cycle without ever touching past months. If the job hasn't run in a
  while, it catches up every missed cycle in one pass rather than needing one run per month.
  Every cycle with a balance still due gets its own reminder (so a student behind on 3 months
  gets 3 emails), unless that cycle's reminder was cancelled from the student's page.

A failed send is logged with an error and automatically retried on the next run (it's never
counted as "already reminded").

---

## 5a. Monthly fee history & Due actions (monthly billing only)

Only meaningful for students with a `monthly_fee` set. Each billing cycle is its own
`MonthlyFeeRecord` row — changing a cycle's fee (from a student's detail page, "Edit") never
touches any other cycle, so a full month-by-month fee history is kept automatically (₹500 in
January, ₹600 in February, ₹550 in March — each stays exactly as recorded).

A student is "Due" for any cycle where `due_amount() > 0`. From the student's detail page:
- **Pay Now** records a payment tied to that specific cycle.
- **Cancel Reminder** (the bell icon) stops emails for that one cycle only — the amount stays
  Due, nothing is deleted, and clicking it again re-enables reminders.

`/students/due/` (and the dashboard's "Due Students" card) lists everyone currently behind,
across both billing styles.

## 5a-i. Cancelling (waiving) a due amount

"Cancel Due" waives a student's entire current outstanding balance in one action — the legacy
total_fee due plus every currently-overdue monthly cycle. It never touches `Payment` rows, so
payment history and receipts are always exactly what was actually collected; the waiver is a
separate, fully audited record (`DueCancellation`) that `amount_due()` subtracts when computing
what's still owed.

**This is gated behind a real Django permission**, not just staff access — only users with
`core.cancel_due` see or can use the button. Superusers have it automatically. To grant it to a
regular staff account: Django admin → Users → (pick the user) → User permissions → add
"core | due cancellation | Can waive a student's outstanding due amount".

Every waiver requires a reason and is logged at `/due-cancellations/` (who, when, how much,
why) — nothing there can be edited after the fact, only viewed.

---

## 5b. Automated payment reports

`send_payment_reports` emails a collections summary (+ an Excel attachment) to whoever's listed
in `REPORT_RECIPIENTS` (.env, comma-separated). Schedule per period:
```
0 20 * * *   /path/to/venv/bin/python /path/to/jasbee_classes/manage.py send_payment_reports --period DAILY
0 20 * * 0   /path/to/venv/bin/python /path/to/jasbee_classes/manage.py send_payment_reports --period WEEKLY
0 20 1 * *   /path/to/venv/bin/python /path/to/jasbee_classes/manage.py send_payment_reports --period MONTHLY
```
Or trigger one immediately from `/reports/log/` → "Send report now". Every attempt (success or
failure) is logged there. The balance sheet (`/payments/balance-sheet/`) also has direct
Excel/PDF export buttons for the currently-filtered range, no email involved.

---

## 5c. Student photos

Uploads are cropped client-side (square, with zoom/rotate) before they're submitted, via
Cropper.js (CDN, no extra install). On the server, a 200×200 JPEG thumbnail is generated
automatically on save, and both the photo and thumbnail files are deleted from disk whenever a
photo is replaced or a student is deleted — nothing orphaned accumulates in `media/`.

---

## 6. Security notes

- **Nobody gets past login.** `core.middleware.LoginRequiredMiddleware` blocks every page
  except the login route itself and static/media files.
- **Only staff accounts see the dashboard**, enforced with `@staff_member_required` on every
  view — a logged-in non-staff account (if one ever existed) would be bounced back to login.
- **Django admin is separately staff-gated** by Django itself, and superuser-gated for
  sensitive actions like deleting records (configure per-model permissions in `/admin/auth/`
  if you want finer-grained staff roles later).
- **Login throttling:** `core.backends.ThrottledModelBackend` locks a username out for 15
  minutes after 5 failed attempts. For a busier deployment, swap in
  [django-axes](https://django-axes.readthedocs.io/) for IP-aware throttling and an
  admin-reviewable log — the codebase is structured so this is a drop-in swap in
  `AUTHENTICATION_BACKENDS`.
- **HTTPS enforced in production**: when `DEBUG=False`, Django redirects HTTP → HTTPS, marks
  cookies `Secure`, and sends HSTS headers (see `settings.py`).
- **Strong passwords required**: Django's built-in validators reject common/short passwords
  (minimum length raised to 10 in `settings.py`).
- **CSRF protection** is on by default for every form in this project.
- Rotate `DJANGO_SECRET_KEY` and database credentials if `.env` is ever exposed, and never
  commit `.env` to version control (it's already in `.gitignore`).
- **The app refuses to start in production without a real secret key.** If `DEBUG=False` and
  `DJANGO_SECRET_KEY` is missing, blank, or left as the development placeholder, Django raises
  `ImproperlyConfigured` immediately at startup rather than silently running with a known,
  guessable key (which would let an attacker forge session cookies and CSRF tokens).
- **Security headers**: `core/security_headers.py` adds a Content-Security-Policy and
  Permissions-Policy on every response, on top of Django's own `X-Frame-Options`,
  `X-Content-Type-Options`, `Referrer-Policy`, and HSTS (all in `settings.py`).
- **File uploads are validated** (`core/models.py`): student photos are restricted to
  `.jpg`/`.jpeg`/`.png`/`.webp`, capped at 5 MB, and — since it's an `ImageField` — Pillow
  verifies the file is genuinely a valid image before it's ever accepted, rejecting disguised
  executables or corrupted files outright.
- **Audit logging** (`core/signals.py`): logins, failed logins, logouts, password changes, and
  every create/update/delete on students, payments, seat assignments, and reminders are logged
  to `logs/jasbee.log` — without ever logging passwords or secrets.
- **Negative-amount protection**: payment amounts and student fees can't be zero/negative —
  enforced at the model level with `MinValueValidator`.

---

## 6a. Security Audit Report

A full audit was performed against the OWASP Top 10 and the specific checklist requested for
this project. Summary below; see inline code comments in `security_headers.py`, `signals.py`,
`backends.py`, and `settings.py` for implementation detail.

| # | Area | Status | Notes |
|---|---|---|---|
| 1 | Secret management | **Fixed** | All secrets in `.env` (already gitignored); app now refuses to boot in production with a missing/placeholder `SECRET_KEY` |
| 2 | API security | N/A | This app has no separate API layer — all endpoints are server-rendered Django views, each behind `@staff_member_required` |
| 3 | Authentication & authorization | **Reviewed — good** | Django's password hashing (PBKDF2), session-fixation protection (built into `login()`), role split (staff vs. superuser) all confirmed working |
| 4 | CSRF protection | **Reviewed — good** | Confirmed every `<form method="post">` in the codebase includes `{% csrf_token %}` (checked programmatically, zero gaps found) |
| 5 | SQL injection | **Reviewed — good** | 100% Django ORM, zero raw SQL/`.extra()`/`.raw()` calls anywhere in the codebase |
| 6 | XSS | **Reviewed — good** | Zero uses of `\|safe` or `mark_safe` anywhere; Django's autoescaping is relied on throughout |
| 7 | File upload security | **Fixed** | Added extension allowlist + 5 MB size cap; confirmed Pillow already rejects non-image files even without these |
| 8 | Input validation | **Fixed** | Added `MinValueValidator` to payment amounts and student fees (rejects negative values); phone/email validation already existed |
| 9 | Secure HTTP headers | **Fixed** | Added CSP and Permissions-Policy; X-Frame-Options/X-Content-Type-Options/Referrer-Policy/HSTS already present |
| 10 | HTTPS configuration | **Reviewed — good** | Already enforced when `DEBUG=False`: SSL redirect, secure cookies, HSTS with subdomains + preload |
| 11 | Rate limiting | **Partially fixed — needs review for scale** | Login lockout and a manual-reminder-trigger throttle both exist, but use Django's default in-process cache — fine for a single-server deployment, **not** shared across multiple Gunicorn workers. For a multi-worker production deployment, point `CACHES` at Redis/Memcached, or swap in [django-axes](https://django-axes.readthedocs.io/) (already noted in section 6) |
| 12 | Error handling | **Fixed** | Added custom 403/404/500 templates with zero internal detail; `DEBUG` defaults to `False`; `ALLOWED_HOSTS` is explicit |
| 13 | Logging & monitoring | **Fixed** | New `core/signals.py` logs auth events and CRUD on all sensitive models to `logs/jasbee.log`, with passwords/secrets never logged |
| 14 | Database security | **Needs review (infra, not app code)** | Least-privilege DB accounts and automated backups are server/DBA setup, not something the Django app itself can enforce — see recommendation below |
| 15 | Email system security | **Reviewed — good** | SMTP credentials are env-only; Django's `send_mail` doesn't accept attacker-controlled header input anywhere in this codebase (no user-supplied email subjects/headers) |
| 16 | Frontend security | **Reviewed — good** | No `dangerouslySetInnerHTML`-equivalent patterns; no `localStorage` usage; all dynamic JS in `seat_map.html` reads from `data-*` attributes, not raw HTML injection |
| 17 | Dependency security | **Checked, all current** | Verified via web search against current CVE databases: Django 6.0.7 (patches CVE-2026-48588/53877/53878, all low severity), Pillow 12.3.0 (patches several 2026 decompression-bomb DoS CVEs), PyMySQL 1.1.1 (past the 1.1.0 SQL-injection CVE, and unused anyway since no JSON columns), Gunicorn 23.0.0 (patches the request-smuggling CVE) — **all dependencies are already on patched versions**, no changes needed |
| 18 | Production configuration | **Reviewed — good** | `DEBUG` defaults `False`, `ALLOWED_HOSTS` explicit, WhiteNoise for static files, all covered in section 7 |
| 19 | Source code review | **Reviewed — clean** | No hardcoded credentials, no dead/duplicate code of note, no exposed debug endpoints |
| 20 | Security testing | **Tested** | Verified directly: CSRF present on all forms, negative payment amounts rejected, disguised executable upload rejected, custom error pages return no stack trace, security headers present on live responses, rate-limit throttle triggers correctly, staff/superuser nav split enforced |

**Overall assessment:** no critical or high-severity issues found. The one open item — swapping
the in-process rate-limit cache for a shared backend — only matters once you deploy with more
than one worker process; it's flagged above with a direct fix path. Least-privilege database
accounts and backup automation are standard server setup, not application code, so they're
called out as your deployment checklist rather than something fixable in this repo.

**Recommended for production, not yet done (infra-level):**
- Create a MySQL user for the app with only `SELECT, INSERT, UPDATE, DELETE` (not `DROP`/`ALTER`)
  for day-to-day running; use a separate, more privileged account only when running `migrate`.
- Set up automated `mysqldump` backups on a schedule, stored off-server.
- If you deploy with Gunicorn's multiple workers (`--workers 3` as in section 7.6), switch
  `CACHES` to Redis or Memcached so the login/reminder throttles are shared across workers.

---

## 7. Deployment (production)

These steps assume a Linux VPS (Ubuntu) with Nginx in front of Gunicorn — a common, affordable
setup. Adapt the paths/domain to your own server.

### 7.1 Server prep
```bash
sudo apt update && sudo apt install -y python3-venv python3-pip nginx mysql-server \
    default-libmysqlclient-dev build-essential pkg-config
```

### 7.2 Get the code onto the server
Copy the project (e.g. via `git clone` or `scp`) to `/var/www/jasbee_classes`.

### 7.3 Python environment
```bash
cd /var/www/jasbee_classes
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 7.4 Configure `.env`
```bash
cp .env.example .env
nano .env
```
Set `DEBUG=False`, a strong `DJANGO_SECRET_KEY`, your real domain in `ALLOWED_HOSTS`, and
production DB/email credentials.

Generate a secret key:
```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

### 7.5 Database, static files, and superuser
```bash
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py createsuperuser
```

### 7.6 Run Gunicorn as a systemd service
Create `/etc/systemd/system/jasbee.service`:
```ini
[Unit]
Description=Jasbee Classes (Gunicorn)
After=network.target

[Service]
User=www-data
Group=www-data
WorkingDirectory=/var/www/jasbee_classes
EnvironmentFile=/var/www/jasbee_classes/.env
ExecStart=/var/www/jasbee_classes/venv/bin/gunicorn \
    --workers 3 --bind unix:/run/jasbee.sock jasbee_classes.wsgi:application

[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now jasbee
```

### 7.7 Nginx reverse proxy
Create `/etc/nginx/sites-available/jasbee`:
```nginx
server {
    listen 80;
    server_name jasbeeclasses.example.com;

    location /static/ {
        alias /var/www/jasbee_classes/staticfiles/;
    }
    location /media/ {
        alias /var/www/jasbee_classes/media/;
    }

    location / {
        include proxy_params;
        proxy_pass http://unix:/run/jasbee.sock;
    }
}
```
```bash
sudo ln -s /etc/nginx/sites-available/jasbee /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

### 7.8 HTTPS with Let's Encrypt
```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d jasbeeclasses.example.com
```
Certbot edits your Nginx config to redirect HTTP → HTTPS and auto-renews the certificate.

### 7.9 Schedule payment reminders
```bash
crontab -e
```
```
0 9 * * * /var/www/jasbee_classes/venv/bin/python /var/www/jasbee_classes/manage.py send_payment_reminders >> /var/www/jasbee_classes/logs/reminders.log 2>&1
```

### 7.10 Ongoing maintenance
- `git pull` (or re-upload) → `pip install -r requirements.txt` → `python manage.py migrate` →
  `python manage.py collectstatic --noinput` → `sudo systemctl restart jasbee` for each update.
- Back up the MySQL database regularly (`mysqldump`), since it's the system of record for
  every student, attendance row, and payment.

---

## 8. Extending the system

- **Multiple staff logins with different permissions:** use Django's built-in
  Users/Groups/Permissions in `/admin/` — e.g. a "front-desk" group that can add Attendance
  and Payment but not delete Students.
- **SMS reminders instead of/alongside email:** add a Twilio (or local SMS gateway) call inside
  `send_payment_reminders.py` next to the existing `send_mail` call.
- **Fee structures per course/batch:** the `monthly_fee` field on `Student` is a single flat
  amount; if different students need different recurring amounts for different reasons, that's
  already supported per-student — for shared rate plans across a whole batch, consider adding a
  `FeeStructure` model students reference instead of setting `monthly_fee` individually.
