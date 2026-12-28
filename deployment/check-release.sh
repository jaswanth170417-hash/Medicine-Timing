#!/bin/sh
# Run only against an explicitly authorized staging database before release.
set -eu
python manage.py check --deploy
python manage.py verify_security --configuration-only
python manage.py migrate --check
python manage.py verify_security --database-only
