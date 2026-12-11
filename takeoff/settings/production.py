"""Production settings: debug off, hosts and database taken from the environment."""

from .base import *  # noqa: F401,F403

DEBUG = False

# Comma-separated list in .env, e.g. ALLOWED_HOSTS=yourname.pythonanywhere.com
ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=['.pythonanywhere.com', 'localhost', '127.0.0.1'])
CSRF_TRUSTED_ORIGINS = env.list('CSRF_TRUSTED_ORIGINS', default=[])

# Set HTTPS_ONLY=True once the site is served over HTTPS so cookies are never sent in clear text.
HTTPS_ONLY = env.bool('HTTPS_ONLY', default=False)
SESSION_COOKIE_SECURE = HTTPS_ONLY
CSRF_COOKIE_SECURE = HTTPS_ONLY

# Google OAuth in production. PythonAnywhere serves the site over HTTPS through a proxy, so Django
# itself sees plain HTTP. Without these two lines allauth would send Google an http:// callback URL,
# which does not match the https:// redirect URI registered in Google Cloud (redirect_uri_mismatch).
# 'http' here means "use the scheme of the request": https behind ngrok/PythonAnywhere (via the proxy header
# below), plain http on localhost. Set OAUTH_PROTOCOL=https to force https always.
ACCOUNT_DEFAULT_HTTP_PROTOCOL = env('OAUTH_PROTOCOL', default='http')
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# WhiteNoise lets the app serve its own CSS, JavaScript and images, compressed, with no separate file server.
MIDDLEWARE = [MIDDLEWARE[0], 'whitenoise.middleware.WhiteNoiseMiddleware', *MIDDLEWARE[1:]]  # noqa: F405

# True when a web proxy (Caddy, nginx, a tunnel) sits in front and adds the visitor's address.
BEHIND_PROXY = env.bool('BEHIND_PROXY', default=False)

# With DEBUG off, Django emails errors instead of printing them. Print them, so they are in the server log.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'loggers': {'django': {'handlers': ['console'], 'level': 'WARNING'}},
}

# Hashed file names (style.css -> style.<hash>.css) let browsers cache assets safely: a changed file
# gets a new URL. Requires `collectstatic` to have run.
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
}
