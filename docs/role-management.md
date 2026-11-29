# Role Management (RBAC) Guide

This document explains how authentication, role-based access control (RBAC), and resource-ownership checks work in the Conference Management Tool (CMT) backend, and how to apply them when building new API endpoints.

---

## Architecture Overview

Access control is split into two distinct layers to maintain separation of concerns and avoid stale-token issues:

1. **Authentication (`app/auth/auth.py`):**
   * Handled by **Keycloak** (OIDC / JWT).
   * `@login_required` verifies the `Authorization: Bearer <token>` header against Keycloak's JWKS endpoint and stores the decoded token claims on Flask's `g.claims`.
   * The user's unique identifier is `g.claims["sub"]`, which maps directly to `Users.ID` in PostgreSQL.
2. **Authorization (`app/auth/rbac.py` — `RoleService`):**
   * Handled entirely in the **Flask backend + PostgreSQL** via the `RoleService` class (and its default `role_service` instance).
   * Enforces both **role membership** (via `Roles` and `UsersRoles`) and **resource-level ownership** (matching `userId` on `Conference`, `Submission`, and `Feedback`).
   * Keeping dynamic roles in PostgreSQL ensures role grants take effect immediately inside the same database transaction—no Keycloak Admin API calls or forced JWT refreshes are required.

```text
backend/app/auth/
  __init__.py        # Re-exports RoleService, role_service, and route decorators
  auth.py            # Keycloak JWT verification (@login_required)
  rbac.py            # RoleService class (policies, assign_role, decorators) + aliases
```

---

## Roles & Access Rules

Three core roles are seeded automatically by migration `0009_rbac_schema.py` into the `Roles` table: `chair`, `author`, and `reviewer`. A single user can hold multiple roles simultaneously in `UsersRoles`.

| Rule | Role Required | Access Condition |
| :--- | :--- | :--- |
| **1. Conference Details** | `chair` | `Conference.ID == conference_id` **AND** `Conference.userId == current_user_id` |
| **2. Submission Details** | `author` | `Submission.ID == submission_id` **AND** `Submission.userId == current_user_id` |
| **3. Reviewer Form & Feedback** | `reviewer` | `Feedback.userId == current_user_id` **AND** `Feedback.paperId == paper_id` **AND** `Submission.paperId == paper_id` **AND** `Submission.conferenceId == conference_id` |
| **4. List Conferences** | *(Any authenticated user)* | Valid Keycloak JWT (`@login_required` only) |

### Key Schema Details (`0009_rbac_schema.py`)
* `Roles` & `UsersRoles`: Stores role definitions and many-to-many user assignments with a unique constraint on `(userId, roleId)` and an index on `userId`.
* `Submission.conferenceId`: Links each submission to its conference (added in `0006_submission_conference.py`).
* `Feedback.score` & `Feedback.commentary`: Nullable so a chair can create a blank `Feedback` row when assigning a reviewer to a paper, enabling Rule 3 before feedback is submitted.

---

## Protecting API Routes

Always place `@login_required` **above** any RBAC decorator so `g.claims` is populated before the authorization check runs.

* Missing or invalid JWT $\rightarrow$ returns `401 {"error": "Unauthorized"}`
* Missing role or failed ownership check $\rightarrow$ returns `403 {"error": "Forbidden"}`

### Chair-Only Conference Routes

```python
from app.auth import login_required, require_chair

@bp.get("/api/conferences/<conference_id>")
@login_required
@require_chair()
def get_conference_details(conference_id):
    ...
```

### Author-Only Submission Routes

```python
from app.auth import login_required, require_author

@bp.get("/api/submissions/<submission_id>")
@login_required
@require_author()
def get_submission_details(submission_id):
    ...
```

### Reviewer-Only Feedback Routes

```python
from app.auth import login_required, require_reviewer

@bp.route("/api/conferences/<conference_id>/papers/<paper_id>/review", methods=["GET", "POST"])
@login_required
@require_reviewer()
def paper_review(conference_id, paper_id):
    ...
```

### General Authenticated Routes

```python
from app.auth import login_required

@bp.get("/api/conferences")
@login_required
def list_conferences():
    ...
```

### Custom URL Parameter Names

By default, the decorators look for `conference_id`, `submission_id`, and `paper_id` in the route's keyword arguments. If a route uses different parameter names, pass them explicitly:

```python
@bp.get("/api/conferences/<conf_id>")
@login_required
@require_chair(conference_id_param="conf_id")
def get_conference(conf_id):
    ...
```

---

## Using Pure Policy Functions Directly

For endpoints where **multiple roles** may be allowed (for example, downloading a paper PDF from `/data/papers`, where the paper's author, an assigned reviewer, or the conference chair should all have access), use the pure policy functions from `app/auth/rbac.py` directly inside your route or service:

* `user_has_role(session, user_id, role_name) -> bool`
* `can_access_conference(session, user_id, conference_id) -> bool`
* `can_access_submission(session, user_id, submission_id) -> bool`
* `can_access_review(session, user_id, conference_id, paper_id) -> bool`

```python
from flask import g
from sqlalchemy.orm import Session
from app.auth import login_required
from app.auth.rbac import can_access_conference, can_access_review, can_access_submission
from app.db import get_engine

@bp.get("/api/conferences/<conference_id>/papers/<paper_id>/download")
@login_required
def download_paper(conference_id, paper_id):
    user_id = g.claims["sub"]
    with Session(get_engine()) as session:
        allowed = (
            can_access_conference(session, user_id, conference_id)
            or can_access_review(session, user_id, conference_id, paper_id)
            # or check submission ownership for this paper
        )
        if not allowed:
            return {"error": "Forbidden"}, 403
        ...
```

---

## Assigning Roles Automatically

Use `role_service.assign_role(session, user_id, role_id)` (or inject a `RoleService` instance) from `app/auth/rbac.py` to grant roles atomically when a user performs a triggering action.

* **Idempotent:** Safe to call multiple times (e.g., if a user creates a second conference); it checks for an existing `(userId, roleId)` record before inserting.
* **Transactional:** Does **not** call `session.commit()`. Always commit both the created resource and the role assignment together.
* **Prerequisite:** The target `user_id` must already exist in the `Users` table before calling `assign_role()` to satisfy the foreign key constraint.

### Where `assign_role()` Is Called

| Action | Role Constant | Resource Created in Same Transaction | Status |
| :--- | :--- | :--- | :--- |
| Create a conference (`routes/conferences.py`) | `ROLE_CHAIR` | `Conference(user_id=user_id, ...)` | Wired |
| Submit a paper (`repositories/paper_repository.py`) | `ROLE_AUTHOR` | `Paper(...)` and `Submission(user_id=user_id, ...)` | Wired |
| Assign a reviewer | `ROLE_REVIEWER` | Draft `Feedback(user_id=reviewer_id, paper_id=paper_id, score=None, commentary=None)` | Ready for reviewer-assignment feature |

### Example

```python
from datetime import datetime, timezone
import uuid
from flask import g, request
from sqlalchemy.orm import Session

from app.auth import login_required, role_service
from app.auth.rbac import ROLE_CHAIR
from app.db import get_engine
from app.models.schema import Conference

@bp.post("/api/conferences")
@login_required
def create_conference():
    user_id = g.claims["sub"]
    data = request.get_json()
    now = datetime.now(timezone.utc)

    with Session(get_engine()) as session:
        conference = Conference(
            id=str(uuid.uuid4()),
            user_id=user_id,
            title=data["title"],
            description=data["description"],
            deadline=datetime.fromisoformat(data["deadline"]),
            website=data.get("website"),
            created_at=now,
            updated_at=now,
        )
        session.add(conference)
        role_service.assign_role(session, user_id, ROLE_CHAIR)
        session.commit()

    return {"id": conference.id}, 201
```

---

## Testing RBAC

### Running the Test Suite

Run unit tests (using an isolated in-memory SQLite database, no Keycloak required):

```sh
docker compose exec backend pytest
```

Apply and verify migrations against PostgreSQL:

```sh
docker compose exec backend alembic upgrade head
docker compose exec backend alembic check
```

### Writing Tests for New Protected Endpoints

1. **Test policy logic directly:** Call `can_access_*` with an in-memory SQLite `Session` to verify edge cases (missing role, wrong owner, wrong conference, multi-role users).
2. **Test HTTP status codes:** Inject `g.claims = {"sub": "<user_id>"}` in a test hook (as done in `tests/test_rbac.py`) and verify:
   * Unauthenticated requests return `401`.
   * Authorized owners with the matching role return `200` / `201`.
   * Users with the role who do **not** own the resource return `403`.
   * Owners who lack the required role return `403`.
