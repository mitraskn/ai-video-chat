---
paths:
  - "backend/tests/**"
  - "frontend/tests/**"
---
# Testing Rules
- Test both the success case and the failure case (e.g. correct and wrong password).
- One test file per feature (test_signup.py, test_friends.py, signup.spec.ts).
- Never use real user data; always create fake test data.
- Backend tests must use a separate test database, never the real one.
