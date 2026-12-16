from pathlib import Path
import os
import subprocess
import sys

import psycopg


for arguments in (["migrate", "--noinput"], ["collectstatic", "--noinput"]):
    subprocess.run([sys.executable, "manage.py", *arguments], check=True)

with psycopg.connect(
    dbname=os.environ["POSTGRES_DB"], user=os.environ["POSTGRES_USER"],
    host=os.environ["POSTGRES_HOST"], port=os.environ.get("POSTGRES_PORT", "5432"),
    password=Path(os.environ["POSTGRES_PASSWORD_FILE"]).read_text(encoding="utf-8").rstrip("\r\n"),
) as connection:
    connection.execute(Path(__file__).with_name("runtime-grants.sql").read_text(encoding="utf-8"))
