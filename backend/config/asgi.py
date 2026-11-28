import os

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
if settings.DB_ENGINE == "sqlite":
    raise ImproperlyConfigured("SQLite is for tests. Configure MySQL to serve the API.")
application = get_asgi_application()
