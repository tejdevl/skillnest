FROM python:3.13-slim-bookworm AS dependencies
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY backend/requirements*.txt ./
RUN pip install --no-cache-dir --prefix=/install -r requirements-production.txt

FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN groupadd --gid 10001 skillnest \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin skillnest \
    && install -d -o 10001 -g 10001 -m 0755 /srv/skillnest/media /srv/skillnest/static \
    && install -d -o 10001 -g 10001 -m 0700 /srv/skillnest/private_resumes
WORKDIR /app
COPY --from=dependencies /install /usr/local
COPY backend/ ./
COPY deploy/backend/ /opt/skillnest/
COPY deploy/postgres/runtime-grants.sql /opt/skillnest/runtime-grants.sql
USER 10001:10001
EXPOSE 8000
CMD ["gunicorn", "--config", "/opt/skillnest/gunicorn.conf.py", "config.wsgi:application"]
