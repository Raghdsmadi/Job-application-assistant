#!/usr/bin/env bash
# Set up or update the app on PythonAnywhere. Run from a PythonAnywhere Bash console:
#   bash ~/Job-application-assistant/scripts/pythonanywhere_setup.sh
# Then create a web app (manual configuration, same Python version) and reload it.
set -euo pipefail

PYTHON="${PYTHON:-python3.13}"
APP_DIR="$HOME/Job-application-assistant"
VENV="$HOME/.virtualenvs/jobs"
DOMAIN="${DOMAIN:-$(whoami | tr '[:upper:]' '[:lower:]').pythonanywhere.com}"
WSGI_FILE="/var/www/$(echo "$DOMAIN" | tr '.' '_')_wsgi.py"

cd "$APP_DIR"
git pull --ff-only

if [ ! -d "$VENV" ]; then
  "$PYTHON" -m venv "$VENV"
fi
"$VENV/bin/pip" install --quiet --upgrade pip
"$VENV/bin/pip" install --quiet -r requirements.txt

if [ ! -f .env ]; then
  SECRET=$("$VENV/bin/python" -c "import secrets; print(secrets.token_urlsafe(50))")
  cat > .env <<ENV
DJANGO_DEBUG=false
DJANGO_SECRET_KEY=$SECRET
DJANGO_ALLOWED_HOSTS=$DOMAIN
CSRF_TRUSTED_ORIGINS=https://$DOMAIN
SECURE_SSL_REDIRECT=false
ANTHROPIC_API_KEY=
ENV
  echo "Created .env for $DOMAIN"
fi

"$VENV/bin/python" manage.py migrate --noinput
"$VENV/bin/python" manage.py collectstatic --noinput -v0

cat > "$APP_DIR/pythonanywhere_wsgi.py" <<PY
import os
import sys

path = "$APP_DIR"
if path not in sys.path:
    sys.path.insert(0, path)
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"

from django.core.wsgi import get_wsgi_application  # noqa: E402

application = get_wsgi_application()
PY
if [ -w "$(dirname "$WSGI_FILE")" ]; then
  cp "$APP_DIR/pythonanywhere_wsgi.py" "$WSGI_FILE"
  echo "Wrote $WSGI_FILE"
fi
touch "$WSGI_FILE" 2>/dev/null || true
echo "Done. Virtualenv: $VENV  Source: $APP_DIR  Static: /static/ -> $APP_DIR/staticfiles"
