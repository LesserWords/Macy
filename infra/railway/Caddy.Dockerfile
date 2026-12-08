# Public Caddy for Railway (ADR-045). Build context: repository root.
FROM caddy:2.9-alpine
COPY infra/railway/Caddyfile /etc/caddy/Caddyfile
