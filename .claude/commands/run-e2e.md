---
description: Check all services are running (frontend as the PRODUCTION build), then run the Playwright test for one feature
argument-hint: <feature>
---
Run the end-to-end test for the feature: **$ARGUMENTS**

End-to-end tests run against the frontend's **production build**, not `npm run dev`
(the dev server builds pages on demand and is too slow when several tests run at once).

1. First check that each of these is running:
   - Frontend → http://localhost:3000, and it must be the **production server**:
     fetch http://localhost:3000/login; if the page contains `next-devtools`, it is the dev server.
   - Backend → http://localhost:8000
   - MySQL → port 3306
   - Mailpit → http://localhost:8025
2. If any one is NOT running (or the frontend is the dev server), tell me exactly which one and the command to start it, then STOP. Do not run the tests.
   - Frontend (dev server running): stop `npm run dev` with Ctrl+C, then `cd frontend && npm run e2e:serve`
   - Frontend (nothing running): `cd frontend && npm run e2e:serve`
     (this builds the latest code, then starts the production server on port 3000)
   - Backend: `cd backend && uv run uvicorn app.main:app --reload`
   - MySQL: start the MySQL service (e.g. from Services on Windows)
   - Mailpit: run `mailpit`
3. If all are running, go into frontend/ and run: `npx playwright test tests/$ARGUMENTS.spec.ts`
   (for the whole suite: `npm run test:e2e`)
4. Show which tests passed and which failed, in simple words. For each failed test, say in one line what went wrong.
5. Remind me: after testing, stop the production server (Ctrl+C) and start `npm run dev` again for coding.
   If I changed frontend code since `npm run e2e:serve` started, it must be restarted to rebuild.
