"""
Load the AI models when the server starts, so the first member to ask a question does not wait for them.

Without this the on-device language model and the embedding model load on the first request, which takes
about ten seconds. The load runs in a background thread, so the site is already answering other pages
while it finishes (a question asked during that time simply waits for the same load, it does not repeat it).

It only runs for a real server (runserver or gunicorn), never for tests, migrate or other management
commands. Set AI_PRELOAD=False to switch it off.
"""

import os
import sys
import threading

from django.conf import settings

from . import model, retrieval


def serving():
    """True when this process is a web server that will answer requests."""
    argv = sys.argv
    if len(argv) > 1 and argv[1] == "runserver":
        # runserver starts a parent that watches for file changes and a child that serves (RUN_MAIN is set
        # in the child). Only the serving process should load, or the models would load twice.
        return os.environ.get("RUN_MAIN") == "true" or "--noreload" in argv
    return "gunicorn" in os.path.basename(argv[0])


def load_models():
    """Load both models. A failure is printed and left for the first request to report, as before."""
    for load in (model.preload, retrieval.preload):
        try:
            load()
        except Exception as exc:  # missing package, no network on first run, out of memory...
            print(f"AI preload skipped: {exc}", file=sys.stderr)


def preload_if_serving():
    """Start the background load when this process is a server and AI_PRELOAD is on; returns the thread."""
    if not settings.AI_PRELOAD or not serving():
        return None
    thread = threading.Thread(target=load_models, name="ai-preload", daemon=True)
    thread.start()
    return thread
