from http.client import HTTPConnection
import os
import sys


host = os.environ["DJANGO_ALLOWED_HOSTS"].split(",")[0].strip()
connection = HTTPConnection("127.0.0.1", 8000, timeout=4)
try:
    connection.request("GET", "/api/ready/", headers={"Host": host, "X-Forwarded-Proto": "https"})
    sys.exit(0 if connection.getresponse().status == 200 else 1)
except OSError:
    sys.exit(1)
finally:
    connection.close()
