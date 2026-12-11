# 💊 Medicine Timing

> A Django application for medicine schedules, doctor appointments, refill tracking, and family care reminders.

**[🌐 Live Website](https://medicine-timing.onrender.com/)** · **[💻 GitHub Repository](https://github.com/jaswanth170417-hash/Medicine-Timing)** · **[🐛 Report an Issue](https://github.com/jaswanth170417-hash/Medicine-Timing/issues)**

## 📖 About

Medicine Timing helps users organize prescribed medicines and appointments already booked with a clinic. Members can track their own care, parents can create linked child accounts, and administrators can manage accounts and service activity through a custom dashboard.

Built by **Jaswanth Kommoju** using Django, with Supabase PostgreSQL for the hosted database and Render for the web service.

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
| 👪 Parent and child accounts | Parents create child logins and reset linked children's passwords |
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
| 👪 Parent | [Parent sign-in](https://medicine-timing.onrender.com/parent/sign-in/) | Personal care plus linked child account management |
| 🧒 Child | [Child sign-in](https://medicine-timing.onrender.com/child/sign-in/) | The child's own care dashboard and records |
| 🛡 Administrator | [Administrator sign-in](https://medicine-timing.onrender.com/admin/sign-in/) | Custom administration dashboard, subject to permissions |

Create a [member account](https://medicine-timing.onrender.com/register/) or [parent account](https://medicine-timing.onrender.com/parent/register/) to get started. Parents create child credentials from **Family accounts → Create child login**. Existing members can enable parent access from **My Profile**.

Child records are separate from parent records. Linking a child enables account management, not automatic access to the child's medical records. On a shared browser, sign out before switching accounts. Accounts and passwords are database records and are not created by cloning this repository.

## 🛠 Tech stack

| Technology | Purpose |
| --- | --- |
| 🐍 Python and Django 5.2 | Application backend, authentication, forms, and ORM |
| 🗄 Supabase PostgreSQL and Psycopg | Hosted relational database |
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
├── accounts/             # Member, parent, child, profile, and authentication flows
├── administration/       # Custom admin dashboard and operations
├── appointments/         # Doctors, visits, and appointment reminders
├── calendar_module/      # Healthcare calendar
├── config/               # Django settings, routes, WSGI, and Celery configuration
├── core/                 # Shared models, middleware, storage, and public pages
├── dashboard/            # Personal care overview
├── inventory/            # Medicine stock and refill history
├── medicines/            # Medicines and recurring schedules
├── notifications/        # In-app, email, and push notification handling
├── reminders/            # Dose reminders and reconciliation
├── reports/              # Analytics, exports, and private document uploads
├── static/               # Stylesheets, JavaScript, icons, and images
├── templates/            # Shared and application templates
├── tests/                # Automated workflow, navigation, family, and upload tests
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
| `REDIS_URL` | Redis connection for Celery and the optional production cache |
| `MISSED_AFTER_MINUTES` | Grace period before reminder reconciliation marks doses missed |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY` | Mail server and transport configuration |
| `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Mail credentials and sender |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | Optional browser push configuration |
| `SUPABASE_URL`, `SUPABASE_STORAGE_KEY` | Private object storage for profile and medicine photographs |

For Supabase, obtain the connection URI from the project's **Connect** dialog. Use the session pooler when the deployment host needs IPv4 connectivity, and include `sslmode=require`. Uploaded reports and newly generated PDFs are stored in the application database. Profile and medicine photographs require private object storage in production. Older saved PDF records may still reference object storage.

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

For SMTP, set the mail provider's issued values and select `starttls`, `ssl`, or `none` for `SMTP_SECURITY`. Each user must enable **Email alerts** in **My Profile** and have a deliverable email address. Test sending to an address you control:

```text
python manage.py sendtestemail you@example.com
```

Browser push requires HTTPS, VAPID credentials, a supported browser, user permission, and running delivery workers. Hosting the web service alone does not activate scheduled email or push delivery.

## 🔗 Main routes

| Route | Page |
| --- | --- |
| `/` | Public homepage |
| `/register/`, `/parent/register/` | Account registration |
| `/login/`, `/parent/sign-in/`, `/child/sign-in/` | Member, parent, and child sign-in |
| `/admin/sign-in/` | Custom administrator sign-in |
| `/dashboard/` | Personal overview |
| `/family/` | Parent account management |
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
2. Set `DJANGO_DEBUG=0`, a strong `DJANGO_SECRET_KEY`, and the Supabase `DATABASE_URL` in Render's environment settings.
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

The latest full suite run during development on **11 December 2026** passed **23 tests**, covering account workflows, role restrictions, parent/child isolation, navigation, medicine and appointment flows, exports, and report uploads. The subsequent form layout change passed 12 relevant workflow tests.

Live checks covered 41 main-page requests across administrator, parent, and child accounts, plus a synthetic report upload, exact download, and deletion. Dark mode was checked on public pages, sign-in and registration pages, account pages, and the administrator and family dashboards. These are recorded development checks, not continuous monitoring or a guarantee of every browser and integration.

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

Medicine Timing records schedules and user-reported activity. It does not book clinic appointments, prescribe treatment, or provide emergency care.
