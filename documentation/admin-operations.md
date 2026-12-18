# Admin operations

## Access and roles

Sign in using the existing administrator sign-in page. A Django superuser is the Super Admin. A superuser can add staff accounts, grant staff access, and assign groups or individual Django permissions from Staff and roles. Staff must have an active account and staff status for a group assignment to take effect.

The migration creates Admin, Editor, Manager, and Support Staff groups if they do not already exist. It preserves existing groups and grants. Admin handles member accounts, enquiries and announcements. Editor handles published site content and announcements. Manager can review activity, audit entries, enquiries and accounts. Support Staff can read and update enquiries. Only a superuser can manage staff access or delete a member from the custom panel. Existing password reset and logout flows also apply to staff.

Website settings and content start with their current defaults. An editor can publish a homepage banner, additional FAQ entries, a contact block, a footer note or a section on an existing public page. A superuser can set the display name, contact information, optional HTTPS logo and favicon URLs, homepage SEO fields and maintenance mode. During maintenance use the direct administrator sign-in and admin routes. Turn maintenance off before resuming normal operations.

## Exports and recovery

Activity reports provide CSV, Excel and PDF exports with aggregate counts. Enquiry CSV access requires the export permission and may include private contact details. The audit log records sensitive administrative operations. Keep exports in approved private storage.

Use the superuser-only Database status page to verify application connectivity. Create backups and view backup history in the database provider's control panel, or use the PostgreSQL client on an authorized operator host:

`python manage.py backup_database --directory /path/to/private/backups`

Use a directory accessible only to the operator. A failed export never receives a completed backup filename. The directory contains the timestamped backup history. Use a compatible PostgreSQL client and verify the archive in a recovery drill. [PostgreSQL pg_dump documentation](https://www.postgresql.org/docs/current/app-pgdump.html) Confirm the backup includes the database, and back up private media and report encryption material separately. Account deletion, retention, and backup copies follow the existing operational requirements.

For a restore, pause writers only during the approved maintenance window. Restore into an isolated database first, verify expected records, permissions, attachments, and report decryption, then cut over with a tested rollback plan. Keep the previous instance available until validation completes. Production restore and backup credentials live outside the web application.
