# MedTime security and performance review

## Baseline

The review started on main at 10cc4a4 with a clean working tree. Scope includes the Django project, templates, static assets, dependency inventory, migrations, packaging and deployment configuration. The local scan covered reachable Git blobs and staged files using patterns for key files, common provider tokens, private key headers, database URLs and credential assignments. It does not detect every secret, encoded data or text inside screenshots.

## Priorities before release

1. Keep the PostgreSQL verified contact table private like the other account tables. Protect report payloads and improve file validation. Existing reports and database backups need a separate retention and encryption plan.
2. Limit automated authentication requests and prevent client-controlled ownership fields. Check invalid input, CSRF, private responses and production defaults. Preserve the existing Django login and permission checks.
3. Batch scheduled reminder creation and avoid loading an individual log for every row. Improve list indexes and cache only public reference data.
4. Exercise both browser and JSON flows in isolation. Check deployment settings with synthetic configuration before considering a production rollout.


## Implemented changes

- The new contacts migration revokes public and provider frontend grants and enables PostgreSQL row security. Table owners can bypass row security. Django still enforces record ownership. Never distribute the backend connection or storage key to a browser. See [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html).
- Registration, password reset, admin and API authentication, profile changes and verification have request limits. Contact changes require the current password. Only verified email addresses receive detailed reminder content. Unverified recipients get generic alerts. Rate limits reduce automated traffic but cannot eliminate distributed abuse.
- The API accepts explicit fields. Partial profile writes reject privilege changes. Session and CSRF cookies use HttpOnly and SameSite Lax, with Secure in production. HTML uses nonce-based script CSP. Inline styles remain allowed for compatibility. The proxy and Django request log configuration reduces URL and form data exposure.
- New database report files use AES-GCM with a random nonce and owner binding. Existing files remain readable in their original format. Report metadata, medication fields and photos still require storage encryption and access controls. PDF parsing checks document structure, page count and selected interactive features. Attachments still require malware scanning where needed. Images are size and pixel limited. Photo deletion runs after transaction commit.
- Repeated scheduling reads existing occurrences in one range query and writes missing rows in batches. Announcement delivery skips existing recipients in SQL. Delivery fetches user settings and contact verification with the notification. Four new indexes support medicine lists, reminder history, inboxes and pending delivery. Calendar cache entries contain only dates, expire after 24 hours and use a versioned key.
- Profile and medication photos load lazily. The logo remains eager. Mark all as read updates immediately and restores badges if confirmation fails. Medication actions remain server-confirmed. Native POST forms have pending feedback and duplicate submission guards, with exceptions for downloads and reports.

## Verification and limitations

Run the following in an isolated development environment with DJANGO_DEBUG=1, PYTHON_DOTENV_DISABLED=1, DJANGO_ALLOWED_HOSTS=localhost,testserver,127.0.0.1 and DATABASE_URL=sqlite:///:memory:.

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --plan
python manage.py test tests --noinput
python -m pip check
python documentation/browser_smoke.py
```

The browser script requires Playwright for Python and installed Chrome. It starts its own temporary in-memory server. The dependency scan used pip-audit against the installed application packages, separate from browser tooling. Repeat on the actual production image and whenever dependencies change.

The final local test suite covers 32 cases including CSRF, authorization, password recovery, account isolation, uploads, encryption, query counts, notification retries and deduplication. A repeated two-times-per-day schedule with over 60 rows required three SELECT statements. This measures query count rather than production latency. Chrome checks cover public sign-in, authenticated views, overflow at 375, 768 and 1366 pixels, keyboard menu dismissal, failed request rollback and successful persistence. Initial browser tests caught a submit button masking the form action and a referrer setting that broke POST origin checks. Both were corrected. An initial API test lacked a profile fixture. The corrected test exercises field validation on an existing profile.

The deployment check used temporary production settings without connecting to a hosted database. Defaults produce W005 and W021 for subdomain HSTS and preload. With both explicitly enabled, check --deploy --fail-level WARNING passed. Keep these disabled until every relevant subdomain supports HTTPS and the domain owner has approved preload. Consult the [Django deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/).

## Rollout checklist

1. Before automatic deployment, set DJANGO_DEBUG=0, DJANGO_SECRET_KEY (random, at least 50 characters), DJANGO_ALLOWED_HOSTS, DJANGO_TRUSTED_ORIGINS (explicit HTTPS origins), DATABASE_URL (PostgreSQL with TLS) and REDIS_URL. Prefer sslmode=verify-full with a trusted root. Set CACHE_URL for a dedicated private cache. Keep Redis private and restrict writes to trusted services.
2. Generate an independent random REPORT_ENCRYPTION_KEY of at least 32 characters and back it up separately. Without it, encryption derives from DJANGO_SECRET_KEY. If already using that fallback, preserve the original value as REPORT_ENCRYPTION_KEY before changing the Django secret. Changing the effective report key without re-encrypting stored files makes previous encrypted reports unreadable. Do not rotate it without a tested recovery plan.
3. Configure private photo storage and SMTP, push, Google and SMS providers as needed. Set TRUST_PROXY_IP=1 only behind a proxy that overwrites X-Real-IP and X-Forwarded-For and blocks direct traffic. Otherwise limits can group clients under one proxy address. Validate the proxy and HTTPS forwarding before exposing the service. Review access log retention at the hosting provider.
4. Back up the database and private files and rehearse restoration. Review migrate --plan on staging, apply the four migrations with the owning role, verify grants and row security, and plan for index build locks. Run collectstatic --noinput. Restart web, worker and one Beat process together. The Docker entrypoint runs migrations and static collection on startup.
5. Confirm provider delivery, PostgreSQL concurrency, restore behavior, Redis throttling, production static assets and worker scheduling in staging. Test real mobile devices and assistive technology. These checks and load testing remain outstanding. Do not deploy local demo databases or use demonstration passwords in production.
