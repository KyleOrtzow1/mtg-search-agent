# syntax=docker/dockerfile:1

# --- base ---
FROM node:22-slim AS base
RUN corepack enable pnpm
WORKDIR /app
ENV PNPM_HOME=/opt/pnpm
ENV PATH="$PNPM_HOME:$PATH"

# --- dev ---
FROM base AS dev
# Copy .npmrc first so node-linker=hoisted is active during install
COPY package.json pnpm-lock.yaml* .npmrc* ./
# Fall back to regular install if lockfile not yet committed
RUN pnpm install --frozen-lockfile 2>/dev/null || pnpm install
COPY . .
# host/port set in vite.config.ts
CMD ["pnpm", "dev"]

# --- build ---
FROM base AS build
# Public, build-time values baked into the dist bundle. Pass via --build-arg.
# Required for production; missing values fail-fast at app boot via assertProductionEnv.
ARG VITE_API_URL
ARG VITE_WS_URL
ARG VITE_GOOGLE_CLIENT_ID
ARG VITE_CONTACT_EMAIL
ENV VITE_API_URL=${VITE_API_URL}
ENV VITE_WS_URL=${VITE_WS_URL}
ENV VITE_GOOGLE_CLIENT_ID=${VITE_GOOGLE_CLIENT_ID}
ENV VITE_CONTACT_EMAIL=${VITE_CONTACT_EMAIL}
COPY package.json pnpm-lock.yaml* .npmrc* ./
RUN pnpm install --frozen-lockfile
COPY . .
RUN pnpm build

# --- prod ---
FROM nginx:alpine AS prod
# Origins baked into the CSP at container start via the official nginx envsubst
# entrypoint. Pass the same values you use for the build stage's VITE_API_URL
# and VITE_WS_URL.
ARG VITE_API_URL
ARG VITE_WS_URL
ENV API_ORIGIN=${VITE_API_URL}
ENV WS_ORIGIN=${VITE_WS_URL}
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
