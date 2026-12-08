# Hosting TakeOff (checked 29 Nov 2026)

Nothing is deployed yet. Pick an option first.

## What the app needs
Django, PostgreSQL, the two local models (about 4 GB of memory, measured), HTTPS and an address that does not
change, so a printed QR code keeps working.

## What was measured
On two cores of an Apple M2, graphics chip switched off: loading the models 5 s, one Ask answer 30 s, a one-day
draft 62 s, peak memory 4.0 GB. On the laptop's graphics chip an Ask answer takes a few seconds and a 15-day draft
about 2 minutes. A free or student server has no graphics chip and its processors are usually slower than an M2.

## Options

| Option | Cost | Speed | Catch |
|---|---|---|---|
| A. Laptop plus an ngrok tunnel | Free | Full | Laptop must stay on and online. Visitors see one ngrok warning page first. 1 GB and 20,000 requests a month |
| B. Azure for Students, 8 GB machine (B2as_v2) | About $55 to $62 a month from the $100 credit | Slow AI (no graphics chip) | Credit lasts about 6 weeks if left on, less with disk and address charges |
| C. Azure, 4 GB machine (B2als_v2), local writing off, Ask through Gemini | About $27 to $34 a month | Fast Ask, no day drafts | Day drafting is unavailable. Questions go to Google |
| D. Oracle Always Free (2 CPUs, 12 GB) | Free | Slow AI | Sign-up usually needs a card, machines are often out of stock, idle ones can be reclaimed |
| Hugging Face Spaces | Needs the paid PRO plan | | Not free any more |
| Render free | Free | | 512 MB of memory: the models do not fit. Free database expires after 30 days |
| Cloudflare quick tunnel | Free | Full | The address changes every run, so a printed QR code would break |

A **tunnel** gives a public address that forwards to the server running on your own computer.

**Recommendation: A for the showcase.** It is the only free option that runs everything at full speed with a fixed
address. Choose B only if the site must stay up while your laptop is closed. This is a shortcut, not real hosting.

Prices are Azure's list prices for East US from prices.azure.com. Tunnel and Render limits come from search
results, not from their own pricing pages: check them when signing up.

## Settings for any option (in `.env` on that machine)
    DJANGO_SETTINGS_MODULE=takeoff.settings.production
    ALLOWED_HOSTS=<your address, no https://>
    CSRF_TRUSTED_ORIGINS=https://<your address>
    HTTPS_ONLY=True
    BEHIND_PROXY=True
Add `https://<your address>/accounts/google/login/callback/` to the redirect URIs in Google Cloud Console.

## Start
    pip install -r requirements.txt
    python manage.py migrate
    python manage.py createcachetable
    python manage.py add_destinations
    python manage.py collectstatic --noinput
    gunicorn takeoff.wsgi
`DJANGO_SETTINGS_MODULE` must be set for the `manage.py` commands too. `gunicorn.conf.py` sets one worker, eight
threads and a 600 second timeout. On option A, then run `ngrok http 8000` in a second terminal.
The tunnel or proxy handles HTTPS, so Django's two `check --deploy` warnings about HSTS and redirects are expected.

## Showcase day
- Start the server, then ask one question on the Ask page before visitors arrive.
- In one test session on a Mac, gunicorn crashed twice on the first question and the whole site stopped loading;
  nine later starts were fine. If pages stop loading, stop the server (`Ctrl+C`, or close the terminal) and start it
  again.
- Change the passwords of the test admin accounts first: `python manage.py changepassword mohitg2` and `tester`.
- At most 4 requests use or wait for the on-device model (`AI_MAX_QUEUE`); others are asked to try again.

## Scheduled jobs
**Cron** is the built-in timer on Linux and macOS. Edit it with `crontab -e`, using your own paths:

    # every night at 03:00: remove question text older than 90 days
    0 3 * * *  cd /path/to/takeoff-app && /path/to/python manage.py delete_old_questions
    # Mondays at 04:00: mark suspicious questions (does nothing unless AI_QUESTION_CHECK=True)
    0 4 * * 1  cd /path/to/takeoff-app && /path/to/python manage.py check_questions
    # Sundays at 05:00: clear expired sign-in sessions
    0 5 * * 0  cd /path/to/takeoff-app && /path/to/python manage.py clearsessions

On a laptop, cron only runs while it is awake, so for option A run these by hand after the showcase.
