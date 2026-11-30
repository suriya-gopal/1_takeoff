"""
How gunicorn (the program that runs Django on a server) starts TakeOff:  gunicorn takeoff.wsgi
Read automatically from the folder it is started in.
"""

import os

bind = f"127.0.0.1:{os.environ.get('PORT', '8000')}"   # only the web proxy on the same machine can reach it
workers = 1          # one process: each extra one would load its own copy of the models (about 4 GB)
threads = 8          # so other pages still load while a draft is being written
timeout = 600        # a long draft takes minutes on a small server; the default of 30 seconds would cut it off
accesslog = "-"      # request lines to the console (the system log on a server)
