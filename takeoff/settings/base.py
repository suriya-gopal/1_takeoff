"""Settings shared by every environment. development.py and production.py extend this module."""

from pathlib import Path

from takeoff.secrets_environment import env

BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = env('SECRET_KEY')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'corsheaders',
    # django-allauth: "Continue with Google" (OAuth 2.0)
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'allauth.socialaccount.providers.google',
    'trips',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'allauth.account.middleware.AccountMiddleware',
]

ROOT_URLCONF = 'takeoff.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'takeoff.wsgi.application'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'America/Chicago'
USE_I18N = True
USE_TZ = True

# Static files
# Site-wide CSS and JavaScript live in one project-level folder. Images and scripts owned by the
# trips app stay in trips/static/trips/. `collectstatic` gathers everything into STATIC_ROOT, which
# is git-ignored and rebuilt on the server at deploy time.
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'takeoff' / 'ui-ux' / 'static']
STATIC_ROOT = BASE_DIR / 'takeoff' / 'ui-ux' / 'staticfiles'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Authentication
# Pages and APIs marked with @login_required (or LoginRequiredMixin) send visitors who are not
# signed in to LOGIN_URL. After signing in they land on LOGIN_REDIRECT_URL (or the page they were
# trying to open, via ?next=), and after signing out on LOGOUT_REDIRECT_URL.
LOGIN_URL = 'trips:login'
LOGIN_REDIRECT_URL = 'trips:home'
LOGOUT_REDIRECT_URL = 'trips:home'

# Two ways to sign in: Django's username/password check, and allauth for Google accounts.
AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
]

# Google OAuth (django-allauth)
# The client ID and secret come from Google Cloud Console -> APIs & Services -> Credentials and
# live in .env, never in git. Authorised redirect URIs to register there:
#   http://127.0.0.1:8000/accounts/google/login/callback/
#   http://localhost:8000/accounts/google/login/callback/
#   https://<username>.pythonanywhere.com/accounts/google/login/callback/
SOCIALACCOUNT_PROVIDERS = {
    'google': {
        'APP': {
            'client_id': env('GOOGLE_CLIENT_ID', default=''),
            'secret': env('GOOGLE_CLIENT_SECRET', default=''),
            'key': '',
        },
        'SCOPE': ['profile', 'email'],
        'AUTH_PARAMS': {'access_type': 'online', 'prompt': 'select_account'},
    }
}
SOCIALACCOUNT_AUTO_SIGNUP = True            # first Google login creates the account, no extra form
SOCIALACCOUNT_LOGIN_ON_GET = False          # the Google button POSTs (with a CSRF token)
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True   # a Google login whose verified email matches an
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True  # existing account signs into that account
ACCOUNT_EMAIL_VERIFICATION = 'none'         # Google has already verified the address
ACCOUNT_LOGOUT_REDIRECT_URL = LOGOUT_REDIRECT_URL

# Cross-origin access
# The JSON feeds under /api/ are public and read-only. Allowing the Vega editor's origin lets anyone
# chart them at https://vega.github.io/editor/ without a proxy.
CORS_ALLOWED_ORIGINS = ['https://vega.github.io']

# How many times one address may call the public (no sign-in) API in an hour.
PUBLIC_API_PER_HOUR = env.int('PUBLIC_API_PER_HOUR', default=120)
BEHIND_PROXY = False   # production.py reads it from the environment
CORS_URLS_REGEX = r'^/api/.*$'
CORS_ALLOW_METHODS = ['GET', 'HEAD', 'OPTIONS']


# Cache
# The per-hour AI limits and the saved Places/Packing replies live in the cache. The default cache keeps
# them in each server process's own memory, so with more than one process (gunicorn workers) every
# process would count separately and a restart would forget everything. DatabaseCache keeps them in one
# database table that all processes share. Create the table once with:  python manage.py createcachetable
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.db.DatabaseCache',
        'LOCATION': 'takeoff_cache',
    }
}


# Email (only used to send password reset links). With EMAIL_HOST_USER set, mail goes through that account
# (for Gmail, EMAIL_HOST_PASSWORD is an "app password"). Without it, messages are printed in the server's
# terminal: fine for development, but nothing reaches a real inbox.
EMAIL_HOST_USER = env('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD', default='')
EMAIL_HOST = env('EMAIL_HOST', default='smtp.gmail.com')
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_BACKEND = ('django.core.mail.backends.smtp.EmailBackend' if EMAIL_HOST_USER
                 else 'django.core.mail.backends.console.EmailBackend')
DEFAULT_FROM_EMAIL = EMAIL_HOST_USER or 'TakeOff <no-reply@localhost>'


# Database: PostgreSQL. The default is a local database named "takeoff", reached as your own computer user
# (create it once with `createdb takeoff`). DATABASE_URL in .env points anywhere else, for example
# postgres://user:password@host:5432/takeoff on a server.
DATABASES = {'default': env.db('DATABASE_URL', default='postgres://localhost:5432/takeoff')}


# AI features
SITE_NAME = 'TakeOff'   # the product name used in prompts and messages
# Day-by-day drafts come from a small language model that runs inside this server. The weights are
# downloaded from Hugging Face on first use and cached on disk (never committed). Set
# AI_LOCAL_ENABLED=False on hosts that cannot hold the model; the draft page then says it is unavailable.
AI_LOCAL_ENABLED = env.bool('AI_LOCAL_ENABLED', default=True)
AI_LOCAL_MODEL = env('AI_LOCAL_MODEL', default='HuggingFaceTB/SmolLM2-1.7B-Instruct')
AI_LOCAL_TIMEOUT_SECONDS = env.int('AI_LOCAL_TIMEOUT_SECONDS', default=120)
# Load the on-device models when the server starts (runserver or gunicorn only; never for tests, migrate or
# other commands) so the first question is not slow. Set AI_PRELOAD=False to load on first use instead.
AI_PRELOAD = env.bool('AI_PRELOAD', default=True)
# Guide embeddings are saved here so a restart does not compute them again. Empty = do not save.
AI_EMBEDDINGS_FILE = env('AI_EMBEDDINGS_FILE', default=str(BASE_DIR / 'takeoff' / 'guide_embeddings.npz'))
# Requests that may use or wait for the on-device model at once. Keep it below the server's threads (8).
AI_MAX_QUEUE = env.int('AI_MAX_QUEUE', default=4)
# Drafts each member may request per hour (the model is slow and memory-hungry).
AI_DRAFTS_PER_HOUR = env.int('AI_DRAFTS_PER_HOUR', default=10)

# "Ask about this trip": questions answered from the destination guides in trips/ai/knowledge/ (A8/A9).
# The embedding model finds the matching guide paragraphs; the on-device model above writes the answer.
AI_EMBEDDING_MODEL = env('AI_EMBEDDING_MODEL', default='sentence-transformers/all-mpnet-base-v2')
# Defaults come from the A8 experiments (llm-test/a8_rag/rag_analysis.md): mpnet with 60-word section-aware chunks
# answered best after the fixes, and a 0.50 cosine score kept every answerable test question while blocking 6 of 8
# questions the guides do not cover.
AI_ASK_TOP_K = env.int('AI_ASK_TOP_K', default=3)              # guide chunks given to the model
AI_ASK_CHUNK_WORDS = env.int('AI_ASK_CHUNK_WORDS', default=60)  # max words per chunk; 0 = whole paragraphs
AI_ASK_MIN_SCORE = env.float('AI_ASK_MIN_SCORE', default=0.50)  # best chunk below this = "not covered"
AI_ASK_MAX_NEW_TOKENS = env.int('AI_ASK_MAX_NEW_TOKENS', default=150)
AI_ASK_PER_HOUR = env.int('AI_ASK_PER_HOUR', default=20)       # questions per member per hour
# Both send member questions to Google's Gemini, so both are off unless switched on. The privacy page changes with them.
AI_ASK_GEMINI_FALLBACK = env.bool('AI_ASK_GEMINI_FALLBACK', default=False)   # answer when the local model is busy or off
AI_QUESTION_CHECK = env.bool('AI_QUESTION_CHECK', default=False)             # weekly `manage.py check_questions`

# Hosted language-model service (place suggestions, packing list, place checks).
# Works with any provider that offers an OpenAI-compatible endpoint. Leave AI_API_KEY empty to switch these
# features off; the rest of the site is unaffected. The key lives in .env, never in git.
AI_API_KEY = env('AI_API_KEY', default='')
AI_API_BASE_URL = env('AI_API_BASE_URL', default='')       # empty = the OpenAI endpoint
AI_API_MODEL = env('AI_API_MODEL', default='')
AI_API_TIMEOUT_SECONDS = env.int('AI_API_TIMEOUT_SECONDS', default=30)
AI_API_REQUESTS_PER_HOUR = env.int('AI_API_REQUESTS_PER_HOUR', default=30)

# AI usage dashboard: what a request is costed at (see trips/ai/telemetry.py).
# On-device model: the hourly price of the server it runs on (AWS g4dn.xlarge, on-demand, us-east-1).
AI_SERVER_COST_PER_HOUR = env.float('AI_SERVER_COST_PER_HOUR', default=0.526)
# Hosted model: price per million tokens (defaults match Gemini 3.1 Flash-Lite; set these to your provider's).
AI_API_PRICE_IN_PER_M = env.float('AI_API_PRICE_IN_PER_M', default=0.25)
AI_API_PRICE_OUT_PER_M = env.float('AI_API_PRICE_OUT_PER_M', default=1.50)
