# 💊 Medicine-Timing

Manage medication schedules, dose history, refill alerts and appointments with Django and PostgreSQL.

[Open the web app](https://medicine-timing.onrender.com/) · [Download Android APK v1.2.0](https://github.com/jaswanth170417-hash/Medicine-Timing/releases/tag/v1.2.0) · [Mobile preview](documentation/screenshots/mobile-dashboard.png) · [API guide](documentation/MedTime.md)

![Earlier development screenshot of the Medicine-Timing dashboard](documentation/screenshots/dashboard.png)

*Development preview. The deployed interface may differ.*

**Performance highlight** — Saving a medicine with 12 scheduled times went from 99 SQL queries to 27 in a local Django test with in-memory SQLite.

[Performance measurements and release checks](documentation/performance-audit.md)

**Upgrade** Install requirements.txt and run `python manage.py migrate` before starting the updated application. See [API, verification and hosting](documentation/MedTime.md).

**[💻 GitHub Repository](https://github.com/jaswanth170417-hash/Medicine-Timing)** · **[🐛 Report an Issue](https://github.com/jaswanth170417-hash/Medicine-Timing/issues)**

## 📖 About

Medicine-Timing helps users organize prescribed medicines and appointments already booked with a clinic. Members can track their own care, and administrators can manage accounts and service activity through a custom dashboard.

Built by **Jaswanth Kommoju** using Django, with Neon PostgreSQL support through DATABASE_URL. See [Medicine-Timing setup and API](documentation/MedTime.md).

## 📱 Android Mobile App (v1.2.0)

Medicine-Timing includes a native **Flutter** Android client (`mobile/`, package `com.medicinetiming.medtime`) connected to the same Django backend and account login.

- **[Download Medicine Timing v1.2.0 APK (54.9 MB)](https://github.com/jaswanth170417-hash/Medicine-Timing/releases/tag/v1.2.0)** · Also available at [medicine-timing.onrender.com/#android](https://medicine-timing.onrender.com/#android)
- **SHA-256:** `00975ce062542fb3d425a0233df6497831b6bbb18c73d66b6d80d502e325a5f1`
- **What's new in v1.2.0:**
  - Deep-teal & mint UI redesign with elevated rounded cards and a floating pill bottom navigation bar (**Home**, **Calendar**, **Medicines**, **AI helper**, **Settings**)
  - Illustrated **Onboarding / Welcome** screen with quick language (**English / తెలుగు**) and light/dark theme toggles
  - **Home Timeline** with a 7-day strip (diagonal-hatched past days, active day highlight), featured active dose card (**Taken**, **Skip**, **Snooze 10m**), and 3-column **Dose Schedule** cards
  - On-device **AI Helper** with category pills, animated mint glass orb, medicine picker, and instant summaries powered by your synced account data *(does not provide medical advice)*
  - Exact Android alarm scheduling support, device reminder toggle, and one-minute test reminder in **Settings**

> Preview APKs are signed with a separate test key and install alongside the original `1.0.1` app. Enable reminders in only one app to avoid duplicate alerts. See [mobile/README.md](mobile/README.md) for local Flutter build and signing instructions.

## ✨ Features

| Feature | What it does |
| --- | --- |
| 📊 Health dashboard | Today's reminders, medication totals, weekly charts, upcoming appointments, and quick actions |
| 💊 Medicine schedules | Daily, selected weekday, or one-time schedules with multiple reminder times |
| ✅ Dose tracking | Record taken, skipped, or snoozed reminders and review medication history |
| 🩺 Appointments | Organize doctor visits and follow-ups, reschedule or cancel, and choose reminder offsets |
| 🗓 Healthcare calendar | Day, week, and month views for medicine and appointment activity |
| 📦 Refill management | Track remaining stock and highlight medicines at their refill threshold |
| 📈 Reports and analytics | Filter activity, view charts, export CSV or PDF, and print reports |
| 📤 Private report uploads | Upload PDF, JPG, or PNG files up to 5 MB, then download or delete your own documents |
| 🛡 Custom admin dashboard | Manage account status, support tickets, announcements, audit history, and job statistics |
| 🔔 Notifications | In-app notification history, with optional SMTP email and browser push integrations |
| 👤 Profile and preferences | Time zone, language, alert preferences, account export, and deletion |
| 🌙 Responsive themes | Mobile layouts and light/dark themes that persist between pages in the same browser |
| 🔒 Account forms | Masked passwords, Show/Hide controls, and validation messages after invalid submissions |
| 🌐 Public pages | Homepage, contact form, Privacy Policy, and Terms and Conditions |

Telugu and Hindi translations cover selected navigation, sign-in, and dashboard text. Other content is in English.

## 🔑 Login portals

| Account | Sign-in page | Access |
| --- | --- | --- |
| 👤 Member | [Member sign-in](https://medicine-timing.onrender.com/login/) | Personal medicines, appointments, reports, and settings |
| 🛡 Administrator | [Administrator sign-in](https://medicine-timing.onrender.com/admin/sign-in/) | Custom administration dashboard, subject to permissions |



## 🛠 Tech stack

| Technology | Purpose |
| --- | --- |
| 🐍 Python and Django 5.2 | Application backend, authentication, forms, and ORM |
| 🗄 Neon PostgreSQL and Psycopg | Hosted relational database |
| 💾 SQLite | Default local development database |
| 🌐 HTML, CSS, and JavaScript | Responsive interface and interactions |
| 📊 Chart.js | Dashboard and report charts |
| 📄 ReportLab | PDF report generation |
| 🖼 Pillow | Image validation and processing |
| ⏱ Celery and Redis | Scheduled work and notification delivery |
| 📣 PyWebPush | Optional browser push delivery |
| ⚡ Gunicorn and WhiteNoise | Production web serving and compressed static assets |
| 🚀 Docker, Render, and GitHub | Deployment and source control |

## 📁 Project structure

```text
Medicine-Timing/
├── accounts/             # Member, profile, and authentication flows
├── administration/       # Custom admin dashboard and operations
├── appointments/         # Doctors, visits, and appointment reminders
├── calendar_module/      # Healthcare calendar
├── config/               # Django settings, routes, WSGI, and Celery configuration
├── core/                 # Shared models, middleware, storage, and public pages
├── dashboard/            # Personal care overview
├── inventory/            # Medicine stock and refill history
├── medicines/            # Medicines and recurring schedules
├── mobile/               # Flutter Android app (v1.2.0 redesigned UI)
├── notifications/        # In-app, email, and push notification handling
├── reminders/            # Dose reminders and reconciliation
├── reports/              # Analytics, exports, and private document uploads
├── static/               # Stylesheets, JavaScript, icons, and images
├── templates/            # Shared and application templates
├── tests/                # Automated workflow, navigation, and upload tests
├── deployment/           # Compose files and production runbook
├── documentation/        # Verification notes and development screenshots
├── .env.example          # Environment configuration template
├── Dockerfile            # Render-compatible container startup
├── manage.py
├── requirements.txt
└── README.md
```

## 💻 Installation and local setup

Use Python 3.12 or newer and Git. The Docker image uses Python 3.13.

### 🪟 Windows PowerShell

```powershell
git clone https://github.com/jaswanth170417-hash/Medicine-Timing.git
cd Medicine-Timing
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

### 🐧 Linux or macOS

```bash
git clone https://github.com/jaswanth170417-hash/Medicine-Timing.git
cd Medicine-Timing
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py runserver
```

Open **http://127.0.0.1:8000/** and register. The example environment enables local debug mode and defaults to SQLite. You can browse and manage records without running Redis or Celery. Leave `SMTP_HOST` empty locally to print email messages to the console.

To create your own administrator account, run this using the same Python environment:

```text
python manage.py createsuperuser
```

Then use `/admin/sign-in/`. On Windows, replace `python` in subsequent commands with `.\.venv\Scripts\python.exe` if the virtual environment is not activated.

## ⚙ Environment configuration

Keep actual credentials in `.env` or the deployment secret store. `.env` is ignored by Git.

| Setting | Purpose |
| --- | --- |
| `DJANGO_DEBUG` | `1` for local development, `0` for production |
| `DJANGO_SECRET_KEY` | Required application secret in production |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated allowed hostnames |
| `DJANGO_TRUSTED_ORIGINS` | Space-separated trusted HTTPS origins |
| `DATABASE_URL` | PostgreSQL connection URI, or a SQLite URI for local work |
| `REDIS_URL` | Required in production for Celery and shared rate limits. CACHE_URL can separate cache storage |
| `MISSED_AFTER_MINUTES` | Grace period before reminder reconciliation marks doses missed |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY` | Mail server and transport configuration |
| `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Mail credentials and sender |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | Optional browser push configuration |
| `SUPABASE_URL`, `SUPABASE_STORAGE_KEY` | Private object storage for profile and medicine photographs |

Set DATABASE_URL to your Neon connection URI. Use PRIVATE_MEDIA_ROOT for a private persistent directory or configure the optional object store. Use the session pooler when the deployment host needs IPv4 connectivity, and include `sslmode=require`. Uploaded reports and newly generated PDFs are stored in the application database. Profile and medicine photographs require private object storage in production. Older saved PDF records may still reference object storage.

## 🔔 Automatic reminders and notifications

Run Redis and start these processes separately from the web server:

```text
python -m celery -A config worker --loglevel=INFO --pool=solo
python -m celery -A config beat --loglevel=INFO
```

The `solo` pool is suitable for Windows development. Use an appropriate Linux worker in production and run exactly one beat scheduler.

For a manual reconciliation pass:

```text
python manage.py reconcile_reminders
```

For password resets on Render Free, verify the sender email in Brevo, enable transactional sending, and save `BREVO_API_KEY` and `BREVO_FROM_EMAIL` together in Render Environment. Redeploy and request a reset for a registered account you control. Check the recipient and delivery event in Brevo's transactional logs. [Brevo transactional email](https://developers.brevo.com/docs/send-a-transactional-email)

With both Brevo settings present, password resets and opted-in appointment, follow-up and refill reminders use Brevo over HTTPS. All other email uses the default backend. When either Brevo setting is absent, these messages also use the default backend. For Resend, configure `RESEND_API_KEY` and `RESEND_FROM_EMAIL`. The onboarding sender can only reach the Resend account address. [Resend setup](https://resend.com/docs/send-with-python)

For SMTP, set the mail provider's issued values and select `starttls`, `ssl`, or `none` for `SMTP_SECURITY`. Each user must enable **Email alerts** in **My Profile** and have a deliverable email address. Test sending to an address you control:

```text
python manage.py sendtestemail you@example.com
```

The Render Docker entrypoint runs reminder processing once a minute while the service is awake. Free instances can sleep, so scheduled alerts may be delayed or missed. Set `RENDER_REMINDER_WATCH=0` when using dedicated Celery workers and Beat. Browser push also requires HTTPS, VAPID credentials, a supported browser and user permission.

## 🔗 Main routes

| Route | Page |
| --- | --- |
| `/` | Public homepage |
| `/register/` | Account registration |
| `/login/` | Member sign-in |
| `/admin/sign-in/` | Custom administrator sign-in |
| `/dashboard/` | Personal overview |
| `/medicines/`, `/reminders/` | Medicines and dose reminders |
| `/appointments/`, `/calendar/` | Visits and healthcare calendar |
| `/inventory/` | 📦 Refill management |
| `/reports/` | Analytics, exports, and document uploads |
| `/notifications/`, `/profile/` | Notification history and preferences |
| `/admin-dashboard/` | Custom application admin dashboard |
| `/django-admin/` | Django administration site |
| `/privacy/`, `/terms/` | Legal pages |

## 🚀 Render deployment

The live web service uses this repository's **Dockerfile**. Its startup command applies migrations, collects static files, and launches Gunicorn on Render's assigned `PORT`.

1. Connect the GitHub repository to a Docker web service in Render.
2. Before deployment set `DJANGO_DEBUG=0`, a random `DJANGO_SECRET_KEY` of at least 50 characters, the Neon `DATABASE_URL` with TLS, and `REDIS_URL`. Set a separate stable `REPORT_ENCRYPTION_KEY` before saving new reports. Read the [security review and rollout notes](documentation/AUDIT.md).
3. Configure allowed hosts and trusted origins for any custom domains. The application adds Render's `RENDER_EXTERNAL_HOSTNAME` automatically.
4. Deploy the `main` branch. When automatic deployment is enabled, new commits trigger a rebuild.
5. Configure private photo storage and separate Redis, Celery worker, and beat services for the integrations you use.

On Render, WhiteNoise serves compressed, fingerprinted static assets with immutable caching. The application reuses database connections, fetches related account preferences together, and aggregates dashboard totals in one query.

The current free web instance can sleep after inactivity. Its first request may take longer while the service wakes. Scheduled tasks require running workers independently of the sleeping web process.

See the [production runbook](deployment/README.md) for private storage, Compose deployment, SMTP, VAPID, permissions, and backup guidance.

## ✅ Verification

Run against an isolated local database:

```powershell
$env:DATABASE_URL = 'sqlite:///:memory:'
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test
```

On Linux or macOS, use `DATABASE_URL=sqlite:///:memory: python manage.py test` for the test run.



Email and browser push delivery need separate provider configuration and live integration testing. Earlier verification notes are in [documentation/TESTING.md](documentation/TESTING.md).

## 📸 Screenshots

Earlier development captures are available in [documentation/screenshots](documentation/screenshots). Their appearance may differ from the current live UI.

- [Dashboard](documentation/screenshots/dashboard.png)
- [Mobile dashboard](documentation/screenshots/mobile-dashboard.png)
- [Calendar](documentation/screenshots/calendar.png)
- [Reports](documentation/screenshots/reports.png)

## 👨 Author

**Jaswanth Kommoju** · [GitHub](https://github.com/jaswanth170417-hash)
 **Ch.Rama Satya Sai**
 **M.G.Sriram**

For website bugs and feature requests, open a [GitHub issue](https://github.com/jaswanth170417-hash/Medicine-Timing/issues). The website's contact form is also available on the [homepage](https://medicine-timing.onrender.com/#contact).

Medicine-Timing records schedules and user-reported activity. It does not book clinic appointments, prescribe treatment, or provide emergency care.

Regenerate the project manual with `python documentation/build_manual.py` from the repository root. The generated PDF stays in the local documentation folder.

## 1.2.2+10 · Runtime-unverified preview source

The website and Flutter client share the Django session and reminder API. Install
requirements.txt, run python manage.py check, migrate and collectstatic --noinput
on the existing Render deployment before using the new client. Preserve the
existing database and secrets. Back up first. Medicines 0004 adds nullable
units_per_dose and reminders 0004 records the amount deducted. No backfill.
Roll back application code first, retaining these columns and data.

Use stock units per dose only when known. Blank or insufficient stock records
completion without deduction. Older clients can still provide explicit units.
The Taken endpoint accepts ?receipt=1. POST its receipt to the same reminder's
undo/ endpoint within 60 seconds. A later stock correction may block reversal.
An already sent refill alert cannot be recalled.

Android checks the next 14 days and queues up to 200 future doses. Allow
notifications and exact alarms. Android may delay approximate alarms. For
background updates keep a remembered session and device reminders enabled.
JobScheduler requests a network refresh every 15 minutes, without Firebase.
This is not a delivery deadline. Battery restrictions, session expiry, offline
devices and force stop can prevent refresh. Open the app after web changes and
check the count and next alarm, especially for imminent doses. Already queued
alarms may remain stale until a successful sync. No device tests performed.

Configure Redis via REDIS_URL and run the existing Celery worker and beat.
Configure SMTP_HOST, SMTP_PORT, SMTP_SECURITY=starttls or ssl, SMTP_USER,
SMTP_PASSWORD and SMTP_FROM. Set SMS_PROVIDER with matching provider credentials
in the environment. For automatic Meta WhatsApp use WHATSAPP_PROVIDER=meta,
META_WA_TOKEN, META_WA_PHONE_NUMBER_ID, META_WA_TEMPLATE_NAME and
META_WA_TEMPLATE_LANG with an approved template. See .env.example for webhook
secrets and alternatives. Keep channels off without explicit consent.

The Android workflow on main prepares an unsigned artifact and checksum only.
For release use the original upload.jks and private key.properties locally in
mobile/android. From mobile run flutter pub get --enforce-lockfile, flutter
analyze and flutter build apk --release. Verify with apksigner verify --verbose
--print-certs against the previous signer and compute SHA-256 on the signed APK.
Keep the previous download until signing and version checks pass.
