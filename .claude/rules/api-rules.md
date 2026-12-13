---
paths:
  - "backend/app/routers/**/*.py"
  - "backend/app/schemas/**/*.py"
  - "backend/app/services/**/*.py"
---
# API Rules
- Use the correct method: GET = get data, POST = create, PUT = update, DELETE = remove.
- Check all incoming data with a Pydantic schema from app/schemas/.
- Private endpoints (profile, friends, calls) must require a logged-in user.
- Return clear errors with HTTPException (e.g. 400 bad data, 401 not logged in, 404 not found).
- Always store emails in lowercase, and use lowercase when checking or comparing emails (sign-up, login, verification).
