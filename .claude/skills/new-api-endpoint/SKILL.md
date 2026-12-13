---
name: new-api-endpoint
description: Steps to build a normal REST API endpoint in the FastAPI backend (model → schema → service → router → main.py). Use when adding a new backend endpoint or feature.
---
# New API Endpoint

Build the endpoint in this order (all paths are inside backend/).
Follow `.claude/rules/api-rules.md`.

1. **Model** → `app/models/<feature>.py`
   SQLAlchemy class = a MySQL table. See `templates/model.py`.
2. **Schema** → `app/schemas/<feature>.py`
   Pydantic classes = shape of the request and response data. See `templates/schema.py`.
3. **Service** → `app/services/<feature>.py`
   The logic (database reads/writes, checks). No HTTP code here. See `templates/service.py`.
4. **Router** → `app/routers/<feature>.py`
   The endpoints. Keep them thin: check input, call the service, return the result. See `templates/router.py`.
5. **Register** the router in `app/main.py`:
   ```python
   from app.routers import notes
   app.include_router(notes.router)
   ```
6. Write tests in `backend/tests/test_<feature>.py` (success + failure cases) and run `uv run pytest`.

The templates use a small "note" feature as the example. Rename it to your feature.
