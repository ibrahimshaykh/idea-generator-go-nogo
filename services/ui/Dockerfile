# syntax=docker/dockerfile:1
FROM node:20.20.2-alpine AS build
WORKDIR /app
COPY services/ui/package.json services/ui/package-lock.json ./
RUN npm ci
COPY services/ui/index.html services/ui/tsconfig.json services/ui/vite.config.ts ./
COPY services/ui/public/ ./public/
COPY services/ui/src/ ./src/
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.28.0-alpine
USER root
RUN apk upgrade --no-cache
COPY services/ui/nginx.conf /etc/nginx/conf.d/default.conf
COPY services/ui/start.sh /app/start.sh
COPY --from=build /app/dist/ /usr/share/nginx/html/
USER 101
EXPOSE 3000
ENTRYPOINT ["sh", "/app/start.sh"]
