# Medicine-Timing performance audit

Baseline commit 1fffdf3 was clean. Changes preserve existing routes, database schema and the signed Android download.

## Measurements

Django test client, isolated in-memory SQLite, Chrome and Flutter running separately. The dataset included three simulated medicines, one single-time schedule and one 12-time daily schedule. SQL counts include transaction statements. Times are medians of ten warm requests after one warm-up. API summary times measure sequential test-client work, not mobile network latency. These figures do not predict Render or PostgreSQL performance.

| Operation | Before SQL | After SQL | Before median | After median |
|---|---:|---:|---:|---:|
| Dashboard HTML with five upcoming reminders | 14 | 9 | 14.00 ms | 11.60 ms |
| Daily, weekly and monthly API totals | 12 | 4 | 13.42 ms | 3.54 ms |
| 14-day reminder listing | 4 | 4 | 11.50 ms | 4.47 ms |
| Create medicine with one time | 29 | 23 | — | — |
| Create medicine with 12 times | 99 | 27 | — | — |

## Changes and safety

- The dashboard joins logs for upcoming reminders and groups status totals by local date in SQL. The monthly total shares that result, saving a separate browser fetch. The HTML query count excludes the removed API call.
- The app requests GET /api/v1/dashboard/?periods=all and falls back to legacy responses. Single-period endpoints are unchanged. History reuses only date bounds while the account's day matches. Authentication and healthcare responses remain private and no-store. Today's doses, upcoming reminders, stock and statistics are read fresh. No shared cross-request cache of medical records was introduced.
- Local-day filters use inclusive lower and exclusive upper timestamps, avoiding a cast on every stored timestamp. Existing medicine/time and medicine/scheduled uniqueness constraints support conflict updates and duplicate prevention. No new indexes or migrations were justified by the local measurements. Confirm plans on representative PostgreSQL data.
- Production Redis and local process memory cache nonclinical planning markers for 300 seconds. Keys hash user, medicine and modification time. Writes follow commit. Explicit schedule edits materialize immediately. Due checks and delivery always run. Concurrent misses can repeat work, with row locks and uniqueness constraints protecting records. Public content and date-grid caches remain separate.
- Photo storage failures return a recoverable field error before saving a medicine. Retry without the selected photo. Confirm private storage configuration on the hosting provider if this persists. Production user data was never modified for tests.
- Removed unused mobile/assets/sign_in.png and static/images/mark.svg, cleaned imports and extended ignore rules. The signed APK is required by the public download route. Migrations, private media, environment templates, deployment files and historical documentation were retained.
- Existing WhiteNoise hashing and compression, lazy images, pagination, Redis rate limits and background delivery remain enabled. Search forms submit explicitly. No new minifier, search-on-keystroke behavior or deployment dependency was introduced.

## Checks and limits

77 Django tests passed with isolated SQLite and a test-only fast password hasher. Django system checks and migration drift checks passed. Flutter analysis and seven widget tests passed. Chrome checked public, member and admin layouts at nine widths from 320 to 1920 pixels, including a multiple-time form check. Email delivery tests used mocks or local mail. No live inbox, provider delivery, full penetration test, distributed concurrency test or real production load test was performed.

The production-settings check with temporary nonproduction values reported W005 and W021. HSTS subdomain and preload options remain opt-in until the domain owner confirms scope. The tracked-text scan covers common key formats only. PyPI metadata for 55 local distributions flagged [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) in Pillow 13.0.0. No patched version was listed during the audit. The application does not call the affected ImageMath operations. Recheck before the next release. This scan does not cover all transitive Android dependencies.

## Recheck

Run python manage.py check, python manage.py makemigrations --check --dry-run and python manage.py test tests with isolated development settings. Run python documentation/browser_smoke.py with Playwright and Chrome installed. In mobile run flutter analyze and flutter test. Publishing the Flutter source requires a separately signed new build. The existing 1.0.1 Build 3 APK uses the compatible legacy endpoints.
