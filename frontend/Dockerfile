# Multi-stage production image for the React/Vite frontend, served by Nginx.
# Build context is the repository root (see docker-compose.prod.yml).

# ---- build stage -----------------------------------------------------------
FROM node:20-alpine AS build

# Cap the V8 heap so `tsc && vite build` does not OOM on a small server.
ENV NODE_OPTIONS="--max-old-space-size=1024"
WORKDIR /build

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
RUN npm run build

# ---- runtime stage ---------------------------------------------------------
FROM nginx:alpine

# Replace the stock server block with ours (SPA fallback + /api reverse proxy).
RUN rm -f /etc/nginx/conf.d/default.conf
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /build/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1
