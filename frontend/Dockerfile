# syntax=docker/dockerfile:1.7
# ---------------------------------------------------------------------------
# docflow frontend - Vite build served by unprivileged nginx (proxies /api)
# ---------------------------------------------------------------------------
ARG NODE_VERSION=22

# ---- deps: cached npm ci ------------------------------------------------------
FROM node:${NODE_VERSION}-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund

# ---- dev: vite dev server with HMR (docker-compose.dev.yml) ------------------
FROM deps AS dev
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

# ---- build -----------------------------------------------------------------
FROM deps AS build
COPY . .
RUN npm run build

# ---- runtime ---------------------------------------------------------------
FROM nginxinc/nginx-unprivileged:1.29-alpine AS runtime
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
ENV BACKEND_URL=http://backend:8000
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s CMD wget -q -O /dev/null http://127.0.0.1:8080/ || exit 1
