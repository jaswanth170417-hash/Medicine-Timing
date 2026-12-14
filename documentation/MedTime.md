# MedTime
Never Miss Your Medication.

## Product requirements and user manual

A member records prescribed instructions, reviews reminders by local date, confirms activity and exports history. Support staff need explicit permissions. Alerts can be late or unavailable. Follow your healthcare professional's instructions.

1. Register with email, phone and consent. Open My Profile, save your time zone and verify your email. Use international format with + and country code to verify a mobile number.
2. Add a medicine. Enter times in 24-hour format separated by commas. Choose daily, selected weekdays, once or every N days from the start date. Check the saved time zone. If you change time zones, review and re-save schedules that should follow the new zone.
3. Open a due reminder to record taken, skipped or snoozed. Review the units recorded when confirming. Unanswered reminders become missed after MISSED_AFTER_MINUTES. The history distinguishes user reports and automatic entries.
4. Search medicines by name and status. Pause or archive to stop reminders. Use Refill Management to add stock or correct a balance. Use Reports to filter and download CSV or PDF. Keep exports private.
5. Configure alert details and email preferences under My Profile. Enable browser push on each supported device. Use the profile controls for password changes, personal export or deletion.

## Software and technical requirements

Python, Django, Django REST Framework and Django templates serve HTML and JSON. JavaScript fetch loads monthly totals and Chart.js renders charts. One session and one database serve both interfaces. The medicines package owns medication records, administration owns support and audit, and dashboard and reports handle analytics. These package names preserve existing migrations.

The only production database required is Neon PostgreSQL. See [deployment](../deployment/README.md) and [.env.example](../.env.example). Keep private files outside static paths. Configure Redis for both Celery and shared throttling. Run one Beat instance. The email verification code expires after ten minutes. Configure SMTP before using email verification in production. Google Sign-In requires GOOGLE_CLIENT_ID and a registered JavaScript origin. It signs in existing members with matching verified email. Twilio Verify requires TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and TWILIO_VERIFY_SID. Members must first verify their phone from the profile. Changing a verified contact clears verification.

## REST API

All routes use /api/v1/ and end in a slash. Keep session cookies on the same origin. GET auth/login/ returns a csrf token. Send it as X-CSRFToken on unsafe requests. Replace it with the csrf returned on sign-in. POST auth/refresh/ rotates the session key. No separate bearer credential is issued.

| Methods | Path | Input or result |
|---|---|---|
| POST | auth/register/ | full_name, email, mobile, password, consent=true |
| POST | auth/login/ | Member email and password |
| POST | auth/logout/, auth/refresh/ | Empty JSON object |
| GET | dashboard/ | Today's status counts and low-stock count |
| GET, POST | medications/ | Search with q. Create with name, category, dosage, frequency, food (before, after, none), start, times, recurrence, quantity and threshold |
| GET, PATCH, DELETE | medications/{uuid}/ | Partial fields include paused and archived. Quantity corrections use the inventory form |
| GET | calendar/, reminders/ | Optional start and end in YYYY-MM-DD, status |
| POST | reminders/ | medicine UUID and future scheduled ISO timestamp with offset |
| POST | reminders/{uuid}/taken/ | Optional units, integer 0 through 1000 |
| POST | reminders/{uuid}/skipped/ | Empty object |
| POST | reminders/{uuid}/snooze/ | minutes of 5, 10, 30 or 60 |
| GET | inventory/ | Initial, remaining and threshold per medicine |
| GET | reports/daily/, reports/weekly/, reports/monthly/ | Today, last seven days or month to date. Optional medicine UUID |
| GET, PATCH | profile/ | full_name, email, mobile, language, timezone, theme, private_alerts, email_alerts |

Include current_password when changing email or mobile. Use JSON or multipart with upload for photographs. Send times as an array of HH:MM strings or a comma-separated string. Recurrence accepts daily, weekly with weekdays from 0 (Monday) to 6, once, or custom with interval_days of 1 through 365. Lists return count, next, previous and results, 30 per page. Use ?page=2 to continue. Validation returns 400, access failures 403, absent or foreign objects 404, conflicting reminder actions 409 and throttles 429.

## Linux and systemd

Install Python and create a medtime service user. Place the source under /srv/medtime. Create .venv there and install requirements.txt. Create /etc/medtime.env readable only by the operator and service account. Use the production values in the deployment guide and PRIVATE_MEDIA_ROOT=/var/lib/medtime/media. Provision this directory with owner medtime and mode 0700. Set up PostgreSQL backups before upgrading.

With the environment loaded, run these commands from /srv/medtime using the virtual environment. Run migrations and collectstatic as the application owner, and service installation as an administrator.

```sh
python manage.py migrate --plan
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py check --deploy
sudo install -m 644 deployment/medtime-*.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now medtime-web medtime-worker medtime-beat
```

For native hosting, replace web:8000 with 127.0.0.1:8000 in deployment/nginx.conf and set the static alias to /srv/medtime/staticfiles/. Install the domain certificate and key, adjust server_name and redirect hostname, check nginx -t and reload. Restrict direct access to the application port. Confirm worker heartbeat, test restoration in isolation and verify login, private uploads, actual email, SMS and push delivery in staging.

## Acceptance testing

Use DJANGO_DEBUG=1 and DATABASE_URL=sqlite:///:memory: for python manage.py test tests. Tests include CSRF rejection, session refresh, verification invalidation, recurring schedules, duplicate tracking, stock changes, account isolation, uploads, navigation and exports. Staging must separately check PostgreSQL concurrency, worker retries, provider delivery, screen readers, mobile browsers and load.
