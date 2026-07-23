# Data Profiling Utility — Web

React + Vite + TypeScript + Tailwind CSS v4 frontend for the Data Profiling Utility.
Talks to the FastAPI backend at `http://localhost:8000`.

## Prerequisites
- Node 20+
- The backend running on `http://localhost:8000`

## Commands

```bash
npm install     # install dependencies
npm run dev     # start the dev server (proxies /api -> http://localhost:8000)
npm run build   # type-check and build to dist/
npm run preview # preview the production build
npm run lint    # lint (optional)
```

During development the Vite dev server proxies every `/api/*` request to
`http://localhost:8000`, so cookies and correlation IDs flow through unchanged.

## Notes
- Authentication uses session cookies; every request is sent with
  `credentials: "include"`. No tokens or passwords are stored client-side.
- Theme (light/dark) and connection context (server, database, selection) are
  persisted to `localStorage`; sensitive values never are.
- All screens call the real backend API and render explicit loading, empty, and
  error states when the backend is unavailable.
