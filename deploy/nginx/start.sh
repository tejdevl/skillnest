#!/bin/sh
set -eu

case "${SKILLNEST_HOST:?}" in
    *[!a-z0-9.-]*|.*|*.) echo "Set SKILLNEST_HOST to a lowercase hostname without a port." >&2; exit 1 ;;
esac
case "${SKILLNEST_HTTPS_PORT:?}" in
    *[!0-9]*) echo "Set a numeric HTTPS port." >&2; exit 1 ;;
esac
case "${SKILLNEST_HSTS_SECONDS:?}" in
    *[!0-9]*) echo "Set a numeric HSTS duration." >&2; exit 1 ;;
esac

SKILLNEST_HTTPS_AUTHORITY=$SKILLNEST_HOST
if [ "$SKILLNEST_HTTPS_PORT" != 443 ]; then
    SKILLNEST_HTTPS_AUTHORITY="$SKILLNEST_HOST:$SKILLNEST_HTTPS_PORT"
fi
export SKILLNEST_HTTPS_AUTHORITY
export SKILLNEST_UPSTREAM=app:8000 SKILLNEST_HTTP_LISTEN=8080 SKILLNEST_TLS_LISTEN=8443
export SKILLNEST_MIME_TYPES=/etc/nginx/mime.types SKILLNEST_WEB_ROOT=/usr/share/nginx/html
export SKILLNEST_STATIC_ROOT=/srv/skillnest/static SKILLNEST_MEDIA_ROOT=/srv/skillnest/media
export SKILLNEST_TLS_ROOT=/etc/skillnest/tls

envsubst '${SKILLNEST_HOST} ${SKILLNEST_HTTPS_AUTHORITY} ${SKILLNEST_HSTS_SECONDS} ${SKILLNEST_UPSTREAM} ${SKILLNEST_HTTP_LISTEN} ${SKILLNEST_TLS_LISTEN} ${SKILLNEST_MIME_TYPES} ${SKILLNEST_WEB_ROOT} ${SKILLNEST_STATIC_ROOT} ${SKILLNEST_MEDIA_ROOT} ${SKILLNEST_TLS_ROOT}' \
    < /opt/skillnest/nginx.conf.template > /tmp/skillnest-nginx.conf
exec nginx -g 'daemon off;' -c /tmp/skillnest-nginx.conf
