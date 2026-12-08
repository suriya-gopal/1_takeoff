# TakeOff

A community-driven trip planning app built with Django. Users build a
multi-city itinerary, follow booking links out to third-party sites, and
optionally post the trip publicly so other travelers can ask to join.

---

## What TakeOff is for

**The problem.** Planning a trip with people is scattered across chats, booking sites and spreadsheets, and someone
who wants company has no safe way to find it.

**Who it is for.** Students and other travelers planning a trip on a budget, who may want others to join.

**What it offers.** One place to plan a multi-city route day by day, keep it private or post it, and let others ask
to join. The owner approves each request.

**How it differs.** An itinerary planner helps one group organise a trip it has already formed. TakeOff also helps
form the group: open seats, join requests, a verified tick for Google-confirmed `.edu` addresses, blocking and
reporting. Its AI answers come from TakeOff's own city guides and show their sources.

---

## Naming

| Name | What it is | Why this name |
|---|---|---|
| `takeoff` | Django project (settings/URL container) | The product is a trip planner whose differentiator is finding trip *mates*. The project name names the product as a whole. |
| `trips` | Django app | The app owns one domain: a trip and everything hanging off it (route, itinerary items, join requests). |

---

## Features

- **Trip planning** — a trip is an ordered sequence of city stays
  (`TripStop`), each holding its own transport, hotel, activity, food and
  rental items (`ItineraryItem`).
- **Public/private trips** — a trip can stay private or be posted publicly
  so other travelers can request to join.
- **Community matching** — `JoinRequest` tracks pending/accepted/declined
  requests from other travelers to join a public trip.
- **Verified travelers** — accounts that sign in with Google using a confirmed
  `.edu` address get a verified badge, so strangers feel comfortable joining each
  other's trips.
- **Insights** (staff only) — interactive Vega-Lite charts fed by JSON endpoints.
- **Destinations** — 40 cities with written guides: 25 in the United States, 9 in Italy and 6 elsewhere. The guides
  answer **Ask** and are given to the day-by-day drafts. Newer city sections draw on
  [Wikivoyage](https://en.wikivoyage.org) (CC BY-SA 4.0), rewritten; daily costs are our own rough estimates.
- **Why this / Watch out** — each drafted pick shows the guide sentence about it, and a warning for names the guide
  does not have, outdoor plans in cold months and booking or closing notes. No model call: simple text checks.
- **Route order and sharing** — planners can move a city earlier or later (its items move with it); the owner can
  create, and switch off, a read-only link that opens without an account.
- **Trip budget in local currency** — live exchange rates for any public trip.
- **Reports and exports** (staff only) — community totals plus CSV and JSON downloads.
- **Accounts** — sign up, log in and log out with a username and password,
  or with **Continue with Google**; private pages and APIs need a signed-in user. Forgotten passwords are reset by
  email, and members can delete their own account.
- **Swap** — replace a drafted pick you do not like with one of two other places from that city's guide.
- **Day-by-day drafts** — an on-device language model suggests a morning, afternoon and evening for each day of a
  trip; members review the draft and save it. Setup and safeguards: [README_AI.md](README_AI.md).
- **Place suggestions, packing list and place check** — an optional hosted assistant suggests places to visit,
  builds a packing checklist and double-checks drafted places. Costs and trade-offs: [notes.txt](notes.txt).
- **Ask about this trip** — members ask a travel question about the cities on a trip; TakeOff finds the matching
  passages in its destination guides with a sentence-transformers embedding model and the on-device language model
  answers from them, showing its sources. How it works and how it was evaluated: [README_AI.md](README_AI.md).
- **AI usage dashboard** — staff see how the AI features perform (response times), how they are used
  (topics, volume, outcomes) and what they cost (per request, tokens, spend over time), with filters for period,
  feature and data source. Every chart sits under the question it answers. Details: [README_AI.md](README_AI.md).
- **Django admin** — full CRUD over every model out of the box.

---

## Screenshots

**Home** — community trips and popular destinations
![Home page](docs/screenshots/home-page.png)

**Navigation bar** — every link is built with `{% url %}`
![Navigation](docs/screenshots/navigation.png)

**Trip detail** — opened from a trip card
![Trip detail page](docs/screenshots/trip-detail.png)

**Search** — forms and results at the top
![Search page](docs/screenshots/search-page.png)
![Filter search results](docs/screenshots/search-filter.png)
![Budget search results](docs/screenshots/search-budget.png)

**Styling** — custom CSS applied
![Styled page](docs/screenshots/styled-page.png)

**Chart** — trips per destination
![Chart](docs/screenshots/chart.png)

**Plan a trip** — validation and a saved trip
![Form validation](docs/screenshots/plan-trip-validation.png)
![Trip created](docs/screenshots/plan-trip-created.png)

**Request to join**
![Join request](docs/screenshots/request-to-join.png)

**JSON API**
![JSON output](docs/screenshots/api-json.png)

**Footer** — desktop and mobile
![Footer](docs/screenshots/footer.png)
![Footer on mobile](docs/screenshots/footer-mobile.png)

---

## Project structure

```
takeoff/
  ui-ux/static/css/    # normalize.css + style.css
  settings/
    base.py             # shared: INSTALLED_APPS, MIDDLEWARE, TEMPLATES, etc.
    development.py       # DEBUG = True
    production.py        # DEBUG = False, DATABASE_URL / ALLOWED_HOSTS from env
  secrets_environment.py    # loads .env via django-environ
  urls.py
trips/
  forms.py               # TripForm (plan a trip), JoinRequestForm (request to join)
  models.py              # Destination, Traveler, Trip, TripStop, ItineraryItem, JoinRequest
  views.py                # pages, search, forms, PNG chart, JSON API (FBV and CBV)
  charts.py               # chart feeds, Vega-Lite specs, insights page
  budget.py               # exchange-rate lookup and trip budget views
  exports.py              # CSV / JSON downloads
  reports.py              # community report page
  dashboard.py            # AI usage dashboard: statistics, chart definitions, views
  ai/telemetry.py         # records every AI call (time, tokens, estimated cost)
  ai/usage.py             # token counts reported by the model clients
  urls.py
  static/trips/img/logo.png
  static/trips/js/insights.js
templates/
  trips/
    base.html             # header (logo + "TakeOff"), nav, {% block content %}, footer
    home.html
    trip_list.html
    trip_detail.html
    trip_search.html      # search forms, results, summaries
    trip_form.html        # plan a trip
    insights.html         # interactive charts
  dashboard.html        # AI usage dashboard
    trip_budget.html      # budget in local currency
    reports.html          # report tables and downloads
  404.html, 500.html
docs/
  wireframes/             # product wireframe deck
  notes/notes.txt          # running project notes
  charts/                 # Vega-Lite specifications
  screenshots/             # app screenshots used in this README
ER_Diagram/
  er_diagram.pdf
  er_diagram_chen.png
DESIGN_NOTES.md            # schema/design rationale
seed_data.py
```

---

## Views

| URL | View | Type |
|---|---|---|
| `/` | `home()` | FBV — landing page, preview of public community trips |
| `/trips/` | `trip_list_view` | FBV — `render()` shortcut |
| `/trips/<pk>/` | `TripDetailView` | CBV — base `django.views.View` |
| `/trips/generic/` | `TripListView` | CBV — generic `ListView`, filtered to public trips |
| `/trips/search/` | `TripSearchView` | CBV — `ListView` that handles both the filter search and the budget search |
| `/trips/new/` | `TripCreateView` | CBV — `CreateView` for the "Plan your trip" form |
| `/dashboard/` | `dashboard.dashboard_page` | FBV — AI usage dashboard (filters: `days`, `feature`, `data`) |
| `/dashboard/charts.json` | `dashboard.dashboard_charts_json` | FBV — request rows and Vega-Lite chart definitions |
| `/api/dashboard/summary/` | `dashboard.api_dashboard_summary` | FBV — dashboard numbers as JSON (login required) |
| `/insights/` | `charts.insights_page` | FBV — interactive charts |
| `/insights/specs/destinations.json`, `/insights/specs/departures.json` | `charts.destination_chart_json`, `charts.departure_chart_json` | FBV — Vega-Lite specifications |
| `/trips/<pk>/budget/` | `budget.trip_budget_page` | FBV — trip budget in a chosen currency |
| `/reports/` | `reports.ReportsView` | CBV — community totals and downloads |
| `/export/trips.csv`, `/export/trips.json` | `exports.export_trips_csv`, `exports.export_trips_json` | FBV — file downloads |
| `/api/…` | see “JSON API” below | FBV + CBV JSON endpoints |
| `/admin/` | — | Django Admin |

`trip_list.html` is shared between the `render()` FBV and the generic
`ListView` — same template, two different ways of producing its context.

---

## Navigation and links

`/` is the home page. The header search and nav bar use `{% url %}` only (no
hard-coded paths). `Trip.get_absolute_url()` builds every link to a trip detail
page (`/trips/<pk>/`), so templates write `{{ trip.get_absolute_url }}`.

## Search (`/trips/search/`)

Two forms sit at the top of the page, with their results directly below.
The filter form searches public trips by destination, country, start date and
Planned/Completed tab; its choices go in the URL, so a search link can be shared.
The budget form finds open trips within a budget and group size and keeps the
budget out of the URL. Below the results are the full list of community trips
and summaries (totals, trips per destination, join requests per status).

## Styling

`takeoff/ui-ux/static/css/` holds `normalize.css` and the TakeOff `style.css`
(logo colours, header, cards, forms). Cache busting: `ManifestStaticFilesStorage` (hashed file names) in production.

Static files are served by Django in development and by the host's static
mapping in production (see Deployment).

**Footer** (`base.html`, styled by `.footer-grid` in `style.css`): four columns —
a TakeOff blurb, Explore links, Get started links and Contact us (placeholder
address `xyz@takeoff.com`, Champaign, IL) — above a copyright line whose year
comes from `{% now "Y" %}`. The columns collapse to one on narrow screens. The
normalize.css MIT licence stays in that file's header comment.

## Charts (`/insights/`)

Two Vega-Lite v5 charts rendered in the browser with vega-embed:

- **Public trips by destination** — bar chart, coloured by country.
- **Departures by month** — line chart of public trips and open seats.

Each chart loads its data from a JSON feed (`/api/insights/destinations/`,
`/api/insights/departures/`) and its specification from
`/insights/specs/…json`, so the same feeds can be opened in the Vega editor
(CORS is enabled for `https://vega.github.io` on `/api/` only). Saved specifications
for local use are in `docs/charts/`.

![Insights](docs/screenshots/insights-charts.png)
![Insights on mobile](docs/screenshots/insights-charts-mobile.png)

## Trip budget in local currency

`/trips/<pk>/budget/` converts a trip's budget range with the daily
exchange rates from [Frankfurter](https://frankfurter.dev) (no API key). The
call lives in `trips/budget.py` with a 5-second timeout. The JSON version is
`/api/trips/<pk>/budget/?currency=EUR`; failures come back as JSON with a
`400` (unsupported currency), `404` (not a public trip), `502` (rate service
problem) or `504` (rate service timeout). Rates are fetched per request and not stored.

![Trip budget](docs/screenshots/trip-budget.png)

## Reports and exports

`/reports/` lists trips per destination, trips per status and join requests
per status, using database aggregations on public trips. The page links to
`/export/trips.csv` and `/export/trips.json`; both download with a timestamped
file name, and the CSV neutralises cells that begin with `=`, `+`, `-` or `@`
so spreadsheets don't run them as formulas.

![Reports](docs/screenshots/reports.png)

## Forms

- **Plan your trip** (`/trips/new/`): dates, budget range, group size, up to
  three ordered stops and a "looking for travel companions" checkbox. Ticking it
  posts the trip publicly. Includes `{% csrf_token %}` and friendly validation errors.
- **Request to join** (on each open public trip page): creates a join request.
- Both forms act as the signed-in user: a new trip is owned by them, and a join
  request is sent from them, so neither form asks "who are you?".

## JSON API

Read-only, and only **public** trips are ever returned. Filters go in the
query string; a bad filter value returns a JSON `400` error.

**Public vs protected.** `/api/insights/destinations/` is the one **public**
API: no login needed (details, the Vega-Lite chart and three example uses are
in [`docs/public_api/`](docs/public_api/README.md)). Every other endpoint
needs a signed-in user: without one it answers `401` with
`{"error": "...", "login_url": "/login/"}` instead of an HTML redirect, so
scripts get a clear JSON answer.

| Endpoint | View | Filters |
|---|---|---|
| `/api/trips/` | function view `api_trips` | `q`, `country`, `status`, `max_budget`, `min_seats` |
| `/api/destinations/` | class view `DestinationsAPI` | `q`, `country` |
| `/api/destinations/popular/` | function view | — |
| `/api/insights/destinations/` | function view: **public, no login** | — |
| `/api/insights/departures/` | function view | — |
| `/api/trips/<pk>/budget/` | function view | `currency` |

Example request: `/api/trips/?status=planned&max_budget=1500&min_seats=2`

```json
{"count": 1, "results": [{"trip_id": 51, "title": "Portugal on a student budget",
  "status": "planned", "start_date": "2026-03-07", "end_date": "2026-03-15", "nights": 8,
  "route": ["Lisbon", "Porto"], "budget_min_usd": 700.0, "budget_max_usd": 1100.0,
  "seats_open": 2, "owner": "Sahithi M.", "owner_verified": true, "url": "/trips/51/"}]}
```

---

## Authentication

| URL | View | Notes |
|---|---|---|
| `/login/` | `accounts.TakeOffLoginView` (Django `LoginView`) | custom template `templates/accounts/login.html` |
| `/signup/` | `accounts.SignUpView` | `SignUpForm` (username, email, password twice); signs the new user in |
| `/logout/` | Django `LogoutView` | POST only (the nav has a small form with `{% csrf_token %}`) |

Settings (`takeoff/settings/base.py`):

```python
LOGIN_URL = 'trips:login'            # where @login_required sends visitors
LOGIN_REDIRECT_URL = 'trips:home'    # after login (unless ?next= says otherwise)
LOGOUT_REDIRECT_URL = 'trips:home'   # after logout
```

**What is protected.** Public: home (with no member's trips), login, signup, password reset, terms, privacy,
a trip's share link and the destination counts API. Community trips, names and everything else need a login: pages use
`@login_required` / `LoginRequiredMixin` (redirect to `/login/?next=…`),
APIs use `trips.access.api_login_required` (JSON `401`).

**Navigation.** `base.html` checks `user.is_authenticated`: before login the
nav shows only Home, Community, Log in and Sign up; after login it shows All
trips, Search, Insights, Reports, Plan a trip, the username and Log out.

**Profiles.** `Traveler.for_user(user)` creates the travel profile the first
time an account is used, so every account (signup, admin-made, or any later
login method) gets one. A `.edu` address earns the verified tick only after Google has confirmed it. Private trips
are visible only to their owner (others get a 404).

### Google sign-in (django-allauth)

The login and signup pages have a **Continue with Google** button
(`templates/accounts/_google_button.html`). It POSTs to allauth's
`/accounts/google/login/`, Google asks the person to pick an account, and
Google sends them back to `/accounts/google/login/callback/`. A first Google
login creates the account and its Traveler profile (named after the Google
account); if the Google email matches an existing account, that account is
signed in instead, and any empty first or last name on it is filled in from
Google (`trips/signals.py`). For safety, allauth then turns off that account's
old password, so it signs in with Google from then on.

**Google Cloud setup** (console.cloud.google.com):

1. Create a project, then **APIs & Services → OAuth consent screen**: type
   *External*, app name *TakeOff*, add your emails as test users.
2. **Credentials → Create credentials → OAuth client ID → Web application**.
3. **Authorised JavaScript origins**: `http://127.0.0.1:8000`,
   `http://localhost:8000`, `https://<username>.pythonanywhere.com`.
4. **Authorised redirect URIs**:
   - `http://127.0.0.1:8000/accounts/google/login/callback/`
   - `http://localhost:8000/accounts/google/login/callback/`
   - `https://<username>.pythonanywhere.com/accounts/google/login/callback/`
5. Copy the client ID and secret into `.env` as `GOOGLE_CLIENT_ID` and
   `GOOGLE_CLIENT_SECRET` (locally **and** on PythonAnywhere). They are read
   in `SOCIALACCOUNT_PROVIDERS`, so no Social App needs to be added in admin.

In production, `ACCOUNT_DEFAULT_HTTP_PROTOCOL = 'https'` makes allauth send
Google the `https://` callback; without it PythonAnywhere's proxy makes it
`http://` and Google answers `redirect_uri_mismatch`.

---

## Running it

```bash
git clone git@github.com:suriya-gopal/1_takeoff.git
cd 1_takeoff

python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt   # Django, django-environ, django-cors-headers, requests, django-allauth

cp .env.example .env    # then set SECRET_KEY, GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET

# PostgreSQL (once per computer). macOS with Homebrew:
brew install postgresql@16 && brew services start postgresql@16
"$(brew --prefix postgresql@16)/bin/createdb" takeoff

python manage.py migrate
python manage.py add_trip_photos   # gives existing trips a landmark photo (safe to run again)
python manage.py createcachetable   # one-time: the table for the AI rate limits and saved replies
python manage.py shell < seed_data.py   # first time only: test data (it wipes the app tables)
python manage.py add_destinations   # adds any missing cities; never changes or deletes data
python manage.py runserver
```

The database is **PostgreSQL**. The driver (`psycopg`) is installed by `requirements.txt`; the PostgreSQL server is
installed separately, as above (Windows and Linux: use the installer from postgresql.org or your package manager).
By default the app connects to a local database called `takeoff`; set `DATABASE_URL` in `.env` for another one.
To run without PostgreSQL, set `DATABASE_URL=sqlite:///db.sqlite3` (a shortcut for a quick look, not for hosting).

To move data from an older SQLite copy: with `DATABASE_URL=sqlite:///db.sqlite3` run
`python manage.py dumpdata --natural-foreign --natural-primary -e contenttypes -e auth.permission -e sessions -e admin.logentry -o dump.json`,
then, without it, `migrate`, `createcachetable` and `loaddata dump.json`. Delete `dump.json` afterwards: it holds
account data.

The cache lives in the database (setting `CACHES`) so the hourly AI
limits are shared by every server process and survive a restart. If you skip `createcachetable`,
the AI pages fail with "no such table: takeoff_cache". The tests create their own copy of the table
automatically, so `python manage.py test` needs no extra step.

### AI features: first run and model downloads

The AI features run on open models from Hugging Face; no paid API is needed for them.

| Feature | Where | Models (downloaded on first use) |
|---|---|---|
| Ask about this trip | trip page → **Ask about this trip** (`/trips/<id>/ask/`) | `sentence-transformers/all-mpnet-base-v2` (about 420 MB) and `HuggingFaceTB/SmolLM2-1.7B-Instruct` (about 3.4 GB) |
| Day-by-day drafts | trip page → **Draft my days** (`/trips/<id>/days/`, owner only) | `HuggingFaceTB/SmolLM2-1.7B-Instruct` |

- The first question or draft downloads the weights into the Hugging Face cache (`~/.cache/huggingface`) and takes
  a few minutes; later requests reuse them. Weights are never stored in the project and are ignored by git.
- To download them ahead of the demo: `python manage.py check_local_model` (generator) and
  `python manage.py evaluate_ask` (embedding model and generator, and runs the evaluation cases).
- Memory: about 4 GB in total. An NVIDIA GPU or Apple GPU is used when present, otherwise the CPU.
- The hosted assistant (Find places, Packing list) is optional and off unless `AI_API_KEY` is set in `.env`.

To try **Ask about this trip**: log in as `tester`, open **Community trips**, choose a public trip such as
"Northern Italy by rail" or "Japan first-timer loop", press **Ask about this trip** and ask, for example, "Do we need
to book the Last Supper in Milan?". Any signed-in member can ask about a public trip or their own private trips.
Answers cover the 40 destinations in `trips/destinations_data.py`.

### Password reset email

Without email settings, the reset message is printed in the terminal running the server, which is enough for
development but reaches no inbox. To send real mail, set `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD` in `.env`
(see `.env.example`).

### Admin logins

These are course test accounts, created by `seed_data.py` for local grading. The password is public, so change it on
any copy other people can reach: `python manage.py changepassword mohitg2` (and `tester`).

| Username | Password |
|---|---|
| `mohitg2` | `uiuc12345` |
| `tester` | `uiuc12345` |

### Re-seeding from scratch

```bash
python manage.py shell < seed_data.py
```

Wipes the app tables, reloads all test data, then prints a constraint /
`on_delete` validation report.

### Running the automated tests

```bash
python manage.py test trips
```

Tests create and drop their own PostgreSQL database, so your user needs permission to create databases (the default
for a local Homebrew install).

Production static files: `DJANGO_SETTINGS_MODULE=takeoff.settings.production python manage.py collectstatic`.

---

## Deployment (PythonAnywhere)

PythonAnywhere offers PostgreSQL only on paid plans. Either point `DATABASE_URL` at a PostgreSQL service the host may
connect to, or, on a free account, set `DATABASE_URL=sqlite:////home/<username>/1_takeoff/db.sqlite3`.

1. In a Bash console: `git clone` the repository, then
   `python3 -m venv ~/.venvs/takeoff && source ~/.venvs/takeoff/bin/activate`
   and `pip install -r requirements.txt`.
2. Create `.env` from `.env.example`: a long random `SECRET_KEY`,
   `ALLOWED_HOSTS=<username>.pythonanywhere.com`,
   `CSRF_TRUSTED_ORIGINS=https://<username>.pythonanywhere.com`,
   `HTTPS_ONLY=True`, and the Google `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`.
3. `export DJANGO_SETTINGS_MODULE=takeoff.settings.production`, then run
   `python manage.py migrate` (creates allauth's tables),
   `python manage.py createcachetable` (the table for the AI limits and saved replies) and
   `python manage.py collectstatic --noinput`.
4. Web tab: set the virtualenv path, and add a static mapping
   `/static/` → `<repo>/takeoff/ui-ux/staticfiles`.
5. In the WSGI file, point the path at the repository and keep
   `DJANGO_SETTINGS_MODULE = takeoff.settings.production` (the default in `takeoff/wsgi.py`).
6. Click **Reload**. Load test data first if you want it (`python manage.py shell < seed_data.py`).
7. Use the site on `https://` (Web tab → *Force HTTPS* on), so the Google callback matches.

Free accounts can only call allowlisted hosts from the server; Frankfurter is
on that list. Set `HTTPS_ONLY=True` in `.env` to mark cookies secure.

## Configuration

Secrets (`SECRET_KEY`, any API keys) live in `.env` at the project root,
loaded through `takeoff/secrets_environment.py` via django-environ. `.env`
is gitignored. Nothing secret should ever land in `base.py`,
`development.py`, `production.py`, or git history.

---
