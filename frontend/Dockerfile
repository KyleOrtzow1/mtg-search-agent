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
COPY package.json pnpm-lock.yaml* .npmrc* ./
RUN pnpm install --frozen-lockfile
COPY . .
RUN pnpm build

# --- prod ---
FROM nginx:alpine AS prod
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
