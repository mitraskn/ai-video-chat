---
name: new-frontend-page
description: Steps to build a normal page in the Next.js frontend (api.ts function → components → page → loading and error states). Use when adding a new frontend page.
---
# New Frontend Page

Build the page in this order (all paths are inside frontend/).
Follow `frontend/CLAUDE.md` (Tailwind only, one component per file).

1. **API function** → add it to `lib/api.ts`
   All backend calls go here. Use `NEXT_PUBLIC_API_URL`, never a hard-coded URL. See `templates/api.ts`.
2. **Components** → `components/<Name>.tsx`
   Small reusable pieces, PascalCase names. See `templates/Component.tsx`.
3. **Page** → `app/<page>/page.tsx`
   Calls the API function and shows the components. See `templates/page.tsx`.
4. **Loading and error states** → the page must show:
   - a "Loading..." message while waiting for data
   - a clear error message if the request fails
   - the real content when data arrives
5. Write a Playwright test in `frontend/tests/<page>.spec.ts` and run `npx playwright test`.

The templates use a small "notes" page as the example. Rename it to your page.
