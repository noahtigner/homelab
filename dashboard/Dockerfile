FROM node:24-trixie-slim@sha256:fc3d17e5f2086c620cceb5410af6a7b1e44e6e3079865fbd991101784c896fe6 AS dev

# configure pnpm
ENV PNPM_HOME="/pnpm"
ENV PATH="$PNPM_HOME:$PATH"
RUN corepack enable

COPY package.json /app/package.json
COPY pnpm-lock.yaml /app/pnpm-lock.yaml
COPY .prettierignore /app/.prettierignore
COPY .prettierrc.json /app/.prettierrc.json

WORKDIR /app

RUN pnpm install --frozen-lockfile --ignore-scripts

FROM dev AS build

COPY . /app
ARG VITE_SERVER_IP
ARG VITE_LEETCODE_USERNAME
ARG VITE_GITHUB_USERNAME
ENV VITE_API_BASE=https://${VITE_SERVER_IP}:5173/api
ENV VITE_TRAEFIK_BASE=${VITE_API_BASE}/diagnostics/docker/container/reverse_proxy/
RUN pnpm build

FROM caddy:2-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0 AS pro
RUN apk upgrade --no-cache
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
USER 65534:65534
EXPOSE 5173
CMD ["caddy", "run", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile"]
