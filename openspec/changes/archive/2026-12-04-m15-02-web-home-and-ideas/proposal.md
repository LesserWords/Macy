# M15-02: `web/` React + `shadcn/ui` Scaffold, Capability-Aware Shell, Home & Content Ideas

## Why
Non-technical marketers need a jargon-free web interface with capability-driven navigation, plain-language daily action cards, a visual monthly budget bar, and 1-click idea approval/skipping (`ADR-036`), while Solo Pocket containers must remain free of any Node.js runtime.

## What Changes
1. Scaffold `web/` using Vite, React, TypeScript (`strict: true`), Tailwind CSS, `react-i18next` (`pt-BR` and `en-US` catalogs), and Vitest + Testing Library.
2. Implement the capability-aware App Shell (hiding disabled capability tabs and hiding **Workspace Settings** for `editor`/`viewer` roles), **Home** view (action cards + monthly budget bar), and **Content Ideas** view (traffic-light relevance badges, 1-click **Approve** / **Skip**, bulk-skip, and collapsed advanced details).
3. Add a multi-stage `node:22-alpine` build stage (`web/dist`) to `infra/Dockerfile` (zero Node.js in final runtime stage) and serve `web/dist` in `engine/api/app.py` when present.
