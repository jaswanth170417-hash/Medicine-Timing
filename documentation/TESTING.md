# Website verification

Tested on 10 December 2026 using local SQLite and fictional records.

| Check | Result |
| --- | --- |
| Django tests | 21 passed. Covers account registration, distinct member, parent, child and administrator sign-ins, parent-owned password resets, child account isolation, safe return URLs, password reset, CSRF and rate limiting, owner isolation, medicine and reminder workflows, appointment rescheduling and cancellation, calendar, exports, notification handling, admin controls, and internal navigation. |
| Chrome desktop, 1440 × 940 | Passed navigation, all four sign-in screens, password visibility, legal pages and section links, chart rendering, keyboard focus, theme toggle, and horizontal overflow checks. |
| Edge mobile viewport, 390 × 844 | Passed the same browser checks plus mobile navigation open and close. |
| Django system and migration checks | Passed. No pending model changes. |

The link test checks rendered same-site navigation, fragment targets, and linked static resources on public, member, and admin pages. Django test requests and browser rendering use local data. Live SMTP, Web Push provider delivery, and the production Supabase configuration require an integration check against the deployed services.

For a local test run:

```text
python manage.py test
python manage.py check
python manage.py makemigrations --check --dry-run
```
