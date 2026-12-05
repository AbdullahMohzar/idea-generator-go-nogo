FROM node:22-alpine AS build
WORKDIR /app
COPY services/ui/package.json services/ui/package-lock.json ./
RUN npm ci --ignore-scripts
COPY services/ui/ ./
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.31-alpine-slim
USER root
COPY --from=build /app/dist /usr/share/nginx/html
COPY services/ui/nginx.conf /etc/nginx/conf.d/default.conf
COPY services/ui/docker-entrypoint.sh /docker-entrypoint.sh
RUN apk upgrade --no-cache && \
    sed -i 's/\r$//' /docker-entrypoint.sh && \
    chmod +x /docker-entrypoint.sh && \
    chown -R 101:101 /usr/share/nginx/html
USER 101
EXPOSE 8080
ENTRYPOINT ["/docker-entrypoint.sh"]
