FROM postgres:17-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 skillnest \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin skillnest \
    && install -d -o 10001 -g 10001 -m 0755 /srv/skillnest/media \
    && install -d -o 10001 -g 10001 -m 0700 /srv/skillnest/private_resumes
COPY deploy/ops/backup.py /opt/skillnest/backup.py
USER 10001:10001
ENTRYPOINT ["python3", "/opt/skillnest/backup.py"]
