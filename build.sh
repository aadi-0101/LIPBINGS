#!/usr/bin/env bash
set -o errexit
export DJANGO_SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-LIPBINGS.settings.prod}"
pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate
python manage.py createcachetable
python manage.py setup_roles
python manage.py seed_shop --categories-only
