FROM node:24-alpine AS build

ARG VITE_DEMO_MODE=false
ENV VITE_DEMO_MODE=$VITE_DEMO_MODE

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm test && npm run build

FROM nginxinc/nginx-unprivileged:stable-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build --chown=101:101 /app/dist /usr/share/nginx/html
COPY --chown=101:101 90-runtime-config.sh /docker-entrypoint.d/90-runtime-config.sh
RUN chmod 0555 /docker-entrypoint.d/90-runtime-config.sh \
    && chmod 0644 /usr/share/nginx/html/runtime-config.js

EXPOSE 8080
