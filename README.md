# Medicine Timing

A Django web application for recording prescribed medicine schedules, tracking stock and dose responses, and organizing appointments already booked with a clinic.

## Local development on Windows

From this folder in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

Open [Medicine Timing](http://127.0.0.1:8000/) and register. Local debug mode defaults to SQLite, private local file storage, and password reset messages printed to the Django console. Leave Redis and the worker stopped if you only want to inspect the forms. Medicine creation writes upcoming reminders immediately. Use a worker for due notifications and automated missed classification.

On Linux or macOS, activate the virtual environment with `source .venv/bin/activate`, use `cp .env.example .env`, and run the corresponding `python` commands. Run Redis locally or use a dedicated Redis instance with the connection URL in `.env`. In separate terminals run:

```text
python -m celery -A config worker --loglevel=INFO --pool=solo
python -m celery -A config beat --loglevel=INFO
```

The solo pool works for development on Windows. Use a Linux worker in production. For a local pass without a broker, run `python manage.py reconcile_reminders`.

## User workflows

- Add a medicine with daily, selected weekday, or one-time timing. Enter multiple times using the 24-hour clock. The schedule uses the time zone active when saved.
- Open a due reminder to record a dose, skip, or snooze. Enter the actual inventory units used when marking taken. Missed reminders follow the configured grace period.
- Enter an appointment and choose standard offsets or a custom number of minutes. Rescheduling cancels pending jobs for the previous date.
- Visit the calendar, notification history, refill panel, or reports. Filters support dates, medicine, doctor, and status. Use the app to download CSV or PDF and print.
- Use My Profile for account details, time zone, language, theme, private alert text, email alerts, data export, and deletion. Telugu and Hindi cover navigation, sign-in, and dashboard labels. Other application copy defaults to English.
- Browser alerts require secure context, a supported push service, VAPID configuration, and user permission. The in-app history remains available without those permissions.

## Production and verification

Follow the [production runbook](deployment/README.md) for Supabase, private buckets, Redis, Celery, Gunicorn, Nginx, TLS, admin permissions, and recovery. See [testing results](documentation/TESTING.md) for local evidence and remaining live-service checks.

```text
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

The application records user-reported activity and automated reminder classifications. Follow the healthcare professional’s instructions. Medicine Timing does not provide emergency care.

## Notification email

Edit the local `.env` file and set `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USER`, `SMTP_PASSWORD`, and `SMTP_FROM` using the values issued by your email provider. Use `starttls` for a provider that uses STARTTLS, `ssl` for implicit TLS, or `none` for a trusted local mail catcher. Keep the SMTP password in `.env` or in your deployment secret store.

Restart Django and all Celery processes after changing the settings. Run `python manage.py sendtestemail you@example.com` in the same Python environment as Django to check delivery to an address you control. Each user must enable **Email alerts** in **My Profile** and use a real email address. Run Redis, Celery worker, and Celery beat for automatic reminder delivery. For a one-time local check after a reminder becomes due, run `python manage.py reconcile_reminders` followed by `python manage.py shell -c "from notifications.tasks import dispatch; dispatch.run()"`.

## Parent and child sign-in

Open [Parent sign-in](http://127.0.0.1:8000/parent/sign-in/) to create a parent account. An existing member can also enable parent access from **My Profile**. On **Family accounts**, choose **Create child login**, set a password, and share the generated username with the child privately.

Children use [Child sign-in](http://127.0.0.1:8000/child/sign-in/) with their username and password. On a shared browser, sign out before switching accounts. In **Family accounts**, a parent can reset the password for a linked child by confirming the parent’s own password. The child’s own dashboard stores their medicines, reminders, and appointments separately.
