# -*- coding: utf-8 -*-

import multiprocessing
import os

from glob import glob


def strtobool(value):
    return value.lower() in {"y", "yes", "t", "true", "on", "1"}


bind = f"0.0.0.0:{os.getenv('PORT', None) or '8000'}"
accesslog = "-"
access_log_format = "%(h)s %(l)s %(u)s %(t)s '%(r)s' %(s)s %(b)s '%(f)s' '%(a)s' (%({host}i)s) in %(L)ss"  # noqa: E501
timeout = 60  # seconds (note that increasing doesn't really help; needs more root cause analysis)
keepalive = 60

workers = int(os.getenv("WEB_CONCURRENCY", None) or (multiprocessing.cpu_count() * 2))  # DON'T CHANGE WITHOUT EXTENSIVE TESTING
threads = int(os.getenv("PYTHON_MAX_THREADS", None) or 20)  # DON'T CHANGE WITHOUT EXTENSIVE TESTING

reload = bool(strtobool(os.getenv("WEB_RELOAD", "false")))

if reload:
    reload_extra_files = glob("/app/allthethings/translations/**/*.mo", recursive=True)
