---
description: Write backend (pytest) and frontend (Playwright) tests for one feature
argument-hint: <feature>
---
Write tests for the feature: **$ARGUMENTS**

1. Read the code for "$ARGUMENTS" in both backend/ and frontend/ (routers, schemas, services, models, pages, components).
2. Write pytest tests in `backend/tests/test_$ARGUMENTS.py` using FastAPI's `TestClient`.
3. Write a Playwright test in `frontend/tests/$ARGUMENTS.spec.ts`.
4. Cover both the success case and the failure case for every endpoint and page.
5. Follow `.claude/rules/testing-rules.md` (fake data only, separate test database).
6. Run the pytest tests inside backend/ with `uv run pytest tests/test_$ARGUMENTS.py -v` and show me the results.
