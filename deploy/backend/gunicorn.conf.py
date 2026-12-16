import os


bind = "0.0.0.0:8000"
workers = int(os.environ.get("GUNICORN_WORKERS", "2"))
worker_class = "gthread"
threads = 4
timeout = 60
graceful_timeout = 30
accesslog = "-"
access_log_format = "%(h)s %(m)s %(U)s %(s)s %(D)s"
errorlog = "-"
forwarded_allow_ips = ""
secure_scheme_headers = {}
