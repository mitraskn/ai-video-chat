# Frontend Rules (Next.js)

## Stack
- Next.js (App Router) with React and TypeScript
- Tailwind CSS for all styling
- WebRTC (browser APIs) for video/audio calls

## Folder structure
- app/<page>/page.tsx → one folder per page (app/login/page.tsx → /login)
- components/ → reusable components (FriendCard.tsx, Navbar.tsx)
- lib/api.ts → all calls to the backend API
- tests/ → Playwright end-to-end tests

## Rules
- Style only with Tailwind classes; no separate CSS files.
- One component per file; component names in PascalCase.
- All backend calls go through lib/api.ts.
- Backend URL comes from NEXT_PUBLIC_API_URL in .env.local; never hard-code it.

## Commands (run inside frontend/)
- Install a package: npm install <package>
- Run dev server: npm run dev → http://localhost:3000
- Run Playwright tests: stop `npm run dev`, run `npm run e2e:serve` (builds + starts the
  production server on port 3000), then in another terminal `npm run test:e2e`.
  Tests refuse to run against the dev server (tests/global-setup.ts).
