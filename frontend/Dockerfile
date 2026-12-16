FROM node:24-bookworm-slim AS builder
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ENV VITE_API_BASE_URL=/api/
RUN npm run build

FROM nginx:1.30.9-alpine
RUN mkdir -p /srv/skillnest/media /srv/skillnest/static \
    && chown 10001:10001 /srv/skillnest/media /srv/skillnest/static
COPY --from=builder /build/dist /usr/share/nginx/html
COPY deploy/nginx/nginx.conf.template /opt/skillnest/nginx.conf.template
COPY --chmod=755 deploy/nginx/start.sh /usr/local/bin/start-skillnest-nginx
USER 101:101
EXPOSE 8080 8443
ENTRYPOINT ["/usr/local/bin/start-skillnest-nginx"]
