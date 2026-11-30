# Frontend

React, TypeScript and Vite dashboard. Design: `docs/design/frontend-ux-design.md`.

    pnpm install
    pnpm dev      # http://localhost:5173
    pnpm test
    pnpm lint
    pnpm build

The dev server forwards `/api` to `VITE_API_BASE_URL`, by default `http://localhost:8000`.
Copy `.env.example` to `.env` to change it. A deployed build needs a web server that
forwards `/api` and serves `index.html` for unknown paths.

The charts call `/api/v1/dashboard/charts/*`, see `backend/README.md`. The Data and History pages follow `prompts/handoff.md` and the live schema at `/docs`.

If test workers crash for lack of memory, run `pnpm test --maxWorkers=1`.
