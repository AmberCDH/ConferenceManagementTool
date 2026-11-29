# Development notes

## Keep the architecture small

The browser calls relative `/api/...` URLs. Vite forwards these requests to Flask during development. Flask owns application rules and database access. A production deployment will need its own web server/API routing and HTTPS configuration; the Vite development proxy is not part of the production build.

When Vite runs on the host, the proxy target defaults to `http://127.0.0.1:5000`. Compose sets `VITE_API_PROXY=http://backend:5000` for the frontend container. Override `VITE_API_PROXY` to use another backend address.

Add code when a feature needs it. Start with a route and a model; extract business logic into a separate module when it becomes substantial. There is no need for a generic repository layer, a microservice per feature or placeholder modules for every future requirement.

## Conference creation and discovery

1. [The Flask route](../backend/app/routes/conferences.py) lists saved conferences with `GET /api/conferences` and creates them with `POST /api/conferences`. The POST body has `name`, `description`, `submissionDeadline` and `reviewDeadline`. Send ISO 8601 timestamps with a UTC offset or `Z`.
2. [The app factory](../backend/app/__init__.py) registers the Flask blueprint so the URL works.
3. [The React component](../frontend/src/features/conferences/ConferenceList.tsx) requests the route and renders the result. Keep components and requests for a feature in its `frontend/src/features/` folder.

Conference creation and discovery require a Keycloak login. Both routes use `@login_required`, and [conferenceApi.ts](../frontend/src/features/conferences/conferenceApi.ts) sends the token through `apiFetch`. `GET /api/conferences` returns `canCreate`, which is true only when `chair` is present in `realm_access.roles`. A chair sees only their own conferences in the normal list; non-chairs see conferences that have an owner. The `view=submission` catalog lists all conferences with an owner and always returns `canCreate: false`. The React page shows a login prompt when the visitor is anonymous and hides the creation form from a logged-in non-chair.

`userId` is always the authenticated `sub`. On first creation, the API creates the missing application profile from the verified `given_name`, `family_name`, and `email` claims in the same transaction, and returns `422` when those claims are incomplete.

The Submissions page lets authors choose a conference. It reads the selection from `#submissions?conference=<id>` and sends it with the final paper submission. Only conferences with an owner appear in this catalog.

The list response contains a `conferences` array and boolean `canCreate`. A conference summary contains `id`, `name`, `description`, and `submissionDeadline`; summaries returned for the chair's own conferences also include `reviewDeadline` and `canViewSubmissions`. `POST /api/conferences` returns `201` with the created summary in a `conference` object; invalid fields return `400`, non-chairs receive `403`, and missing required profile claims return `422`. `PATCH /api/conferences/<id>/deadlines` returns `200` with the updated summary in a `conference` object; it returns `400` for invalid dates, `403` for non-chairs, and `404` for a conference the chair does not own.

### Edit conference deadlines

The owning chair can edit either or both deadlines in the conference list.
`PATCH /api/conferences/<conference_id>/deadlines` accepts `submissionDeadline`
and `reviewDeadline` as ISO 8601 timestamps with an offset or `Z`. The server
checks the resulting pair in UTC and returns field errors when the dates are
invalid or the review deadline precedes or equals the submission deadline.
The review deadline can be updated after submissions close.

Flask checks the verified chair role and conference ownership, then locks the
conference row before applying changes. The deadline update and
`conference_deadline_audit` insert share a transaction (SR-10). The audit records
the conference, actor, action and UTC timestamp. An identical retry preserves
the existing audit event.

### Chair submission list

The Conferences page lists only the verified Chair's own conferences and shows **View submissions** for each. The author submission picker uses `GET /api/conferences?view=submission` for conference names, descriptions and deadlines. Conferences without a chair are excluded from the catalog and cannot receive new submissions. `GET /api/conferences/<conference_id>/submissions` checks the Chair role and filters by both conference ID and owner on the server. The response contains the conference id/name and each submission's id, paper title/version, author name, and status; a recorded decision's paper snapshot is included when available.

The catalog and submissions endpoints use the shared Keycloak login verifier. The frontend sends the bearer token through the shared API client. The backend tests exercise the routes using bearer tokens with controlled Keycloak claims.

The submissions response contains a `conference` object with `id` and `name`, and a `submissions` array. Each item includes `id`, `paperTitle`, `paperVersion`, `authorName`, and `status`, plus `recordedPaper` or `decisionReleasedAt` when present. Non-chairs receive `403`; missing or non-owned conferences return `404`.

Paper creation stores the chosen conference and authenticated author on `Submission`
in the same transaction as the paper. The API checks the deadline and daily limit
under a conference row lock. The Chair view reads `Submission.status`.

### US-09: record a private decision (UR-07, FR-D01)

The owning chair can select **Accepted** or **Rejected** in the submission table.
`PUT /api/conferences/<conference_id>/submissions/<submission_id>/decision` requires
JSON fields `decision` (`accepted` or `rejected`) and `paperVersion` returned by the
chair’s submissions list. It returns a `submission` object with the `id`, resulting `status`, and a
`recordedPaper` object containing the recorded paper's `title` and `version`.
The route validates the Keycloak token, chair role, and conference ownership.
It returns `409` for withdrawn submissions, released decisions, and versions superseded
by an author edit; invalid payloads return `400`, and missing/non-owned submissions
return `404`. The shared error handler logs failures with the reference ID it returns
to the chair.

The transaction locks the conference, submission, and paper. It saves an immutable
paper revision, updates the submission, and inserts an audit record that references the
revision (SR-10). The UI confirms after commit. A failed save rolls back all three writes.
Repeating the same decision for the same recorded version returns the existing revision.
An explicit decision on a newer version records a new revision. Existing decisions keep
their history and show an unavailable reviewed version until the chair records them again.

Author edits update the current paper version independently of any private decision.
The chair’s view identifies the version attached to a recorded outcome when the current
paper differs.

`Submission.decisionReleasedAt` remains null when recording a decision. Only the chair
submission endpoint currently exposes outcomes. **Future author endpoints must hide
both accepted/rejected status and decision details until authorized release.** There is
no author-results endpoint or release endpoint yet. Release permissions belong to US-10.
The legacy paper-level decision column is left unchanged because outcomes are specific
to a submission and conference. Do not use it to expose author results.

### Run tests

From the repository root, run the regular backend suite, the complete backend suite
against disposable PostgreSQL, frontend tests, and the frontend typechecked build:

```powershell
docker compose exec backend pytest -q
docker compose exec frontend npm test
docker compose -p cmt-cleanup-test -f compose.test.yaml up --build --abort-on-container-exit --exit-code-from tests
docker compose -p cmt-cleanup-test -f compose.test.yaml down --volumes
docker compose exec frontend npm run build
```

The regular backend run uses SQLite fixtures and skips PostgreSQL integration tests
without `TEST_DATABASE_URL` (baseline: 217 passed, 4 skipped). The Compose test service
sets `TEST_DATABASE_URL` and runs unfiltered `pytest -q`, so it runs the full backend
suite, including PostgreSQL integration/migration tests (baseline: 221 passed, 0
skipped). Its database uses `tmpfs`, with no persistent volumes; `-p cmt-cleanup-test`
isolates its Compose resources from the regular development project. The frontend test
script runs Vitest/jsdom tests (15 passed) and Node tests (16 passed). The build command
includes TypeScript checking. On a host frontend installation, use Node.js 24 and run
`npm ci` followed by `npm test` and `npm run build` from `frontend`.

## Errors

Raise exceptions instead of building error tuples in controllers when a shared error
response is appropriate; some route handlers intentionally return endpoint-specific
error tuples directly. `app/errors.py` defines `ApiError` subclasses `ValidationError`
(400), `Unauthorized` (401), `Forbidden` (403), `NotFound` (404), `Conflict` (409),
`UnprocessableEntity` (422), `ServerError` (500), and `ServiceUnavailable` (503),
plus the `ErrorHandler` class that the app factory instantiates once. `ErrorHandler`
owns the shared JSON error contract:

| Exception | Response |
| --- | --- |
| `ApiError` subclass | its message and status |
| `IntegrityError` | 422 `the request could not be processed` |
| `DataError` | 400 `the request contains invalid data` |
| `SQLAlchemyError` | 503 `database unavailable` |
| `HTTPException` | its status with `{"error": error.name}` |

Request and file validation raise `ValidationError` (`models/paper.py`, `pdf_upload.py`, `pdf_storage.py`, `pdf_metadata.py`). Because it subclasses `ApiError`, one handler rule covers it — a new error needs only a class with its `status_code`, never a new handler or a new tuple in a controller.

Database exceptions are logged by the handler and answered with fixed messages. `str(database_error)` never reaches a response because SQLAlchemy text contains the statement and its parameters. A controller catches `OSError` only when it owns the failing operation, such as writing an upload, and raises `ServerError`.

## Add a model and database migration

1. Create a model in `backend/app/models/` inheriting from `app.db.Base`.
2. Import it in `backend/app/models/__init__.py`; Alembic loads this module to discover models.
3. Generate a migration against the local database:

```sh
docker compose exec backend alembic revision --autogenerate -m "describe schema change"
```

4. Review the generated file in `backend/migrations/versions/`, including its downgrade operation. Automatic detection does not infer all changes, such as renames.
5. Apply and check it:

```sh
docker compose exec backend alembic upgrade head
docker compose exec backend alembic check
```

Commit models and migration files together. Agree migration ordering with teammates if two branches change the schema at once. Do not use `Base.metadata.create_all()` as a substitute for migrations.

For database operations use short-lived SQLAlchemy sessions, for example `with Session(get_engine()) as session:`. Use `with session.begin():` for a transaction and let the context managers close resources.

## ERD and scope

The application schema follows the five tables in the Task 2.1 ERD. See the [database documentation](database.md) for the exact table names, relationships, and migration instructions.

Keycloak provides authentication and global realm roles; application routes enforce resource-specific authorization using `app/auth/rbac.py` (see [role management](role-management.md)). Paper routes validate bearer tokens with `app/auth/auth.py` (re-exported from `app/auth`) and use `g.claims["sub"]` as the author. See [authentication](authentication.md) for the Keycloak service and login flow. Paper submission links the subject to `Users` through `app/repositories/user_repository.py`; other features that need a user row should use the existing profile-persistence logic.

## Where teammates can integrate

- **Authentication & RBAC:** `app/auth/auth.py` validates Keycloak access tokens, and `app/auth/rbac.py` provides `RoleService`, policy helpers, and route decorators (`@require_chair`, `@require_author`, `@require_reviewer`) backed by PostgreSQL `Roles`/`UsersRoles` tables (see [role management](role-management.md)). Paper routes derive the author from `g.claims["sub"]` and assign `ROLE_AUTHOR` on submission; conference creation assigns `ROLE_CHAIR`. Reviewer assignment endpoints are still pending, though the `ROLE_REVIEWER` policy and nullable draft `Feedback` rows are ready.
- **AI:** `app/services/ai_extraction_service.py` and `app/services/ollama_adapter.py` connect `POST /api/papers/extract-metadata` to Ollama when `OLLAMA_BASE_URL` and `OLLAMA_MODEL` are set in `.env` (with a `60` second default `OLLAMA_TIMEOUT` and automatic fallback to PDF heuristics on connection errors). See [paper submission API](papers.md#ollama-ai-metadata-extraction) for setup details. The browser never calls Ollama directly.
- **Papers:** the submission API in `app/routes/papers.py` requires a Keycloak token, enforces author-only fetch/edit, validates PDF uploads and stores them under random names. Reviewer access and authorized downloads are required before adding reviewer-facing access or download features. The storage volume is not a public static server.
- **Styling:** ordinary CSS is in `frontend/src/styles.css`. Tailwind can be added later without changing Flask or PostgreSQL.

## Dependency updates

The frontend's `package-lock.json` fixes the installed dependency versions. Use Node.js 24 and `npm ci` when working outside Docker. To change packages with Docker:

```sh
docker compose run --rm --no-deps -v ./frontend:/app frontend npm install PACKAGE_NAME
docker compose up --build -d frontend
```

The extra bind mount lets npm write the manifest and lockfile back to the repository. Do not commit `node_modules/`.

For Python, edit `requirements.in`, then regenerate the lock files using `uv` (a maintainer tool; not required to start the app):

```sh
cd backend
uv pip compile requirements.in --python-version 3.12 --universal --generate-hashes -o requirements.txt
uv pip compile requirements-dev.in --python-version 3.12 --universal --generate-hashes -o requirements-dev.txt
```

Rebuild the backend image afterwards. Both lock files belong in Git. The backend development image includes pytest; a future deployment should install only `requirements.txt` and use a production WSGI server.

## Static analysis (SAST)

CI runs [Semgrep Community Edition](https://semgrep.dev/docs/) on every push and pull request. The engine is LGPL-2.1. The `p/default` and `p/secrets` registry rulesets are free for internal use but are licensed under the Semgrep Rules License, not an OSI license; if the rules must also be open source, use [Opengrep](https://opengrep.dev/) with rules the team maintains (the CLI is compatible).

The scan covers Python, TypeScript/React, Dockerfiles, Compose and GitHub Actions. Error-severity findings fail the `SAST (Semgrep)` job and therefore the image build; warnings are written to the `semgrep-sarif` artifact.

Run the same gate locally with Docker:

```sh
docker run --rm -v "$PWD:/src" -w /src semgrep/semgrep:1.186.0 \
  semgrep scan --config p/default --config p/secrets --severity ERROR
```

Drop `--severity ERROR` to see warnings too. Do not add Semgrep to `requirements*.txt`; CI installs the pinned version from `.github/semgrep-requirements.txt` so the application image stays lean.

Suppress only audited false positives, with the exact rule id and a reason on the preceding line:

```python
# Interpolated names are fixed constants, never request data.
# nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
op.execute(f"LOCK TABLE {table_list} IN ACCESS EXCLUSIVE MODE")
```

Prefer fixing a finding; every suppression needs a reviewable reason. The registry rulesets change over time, so a new rule can surface in a previously green PR.

## Troubleshooting

- Docker connection error: start Docker Desktop.
- Port 5173 already in use: a host `npm run dev` or a previous Compose frontend owns it. Stop that process, or change `FRONTEND_PORT` in `.env` and run `docker compose up -d`.
- `ECONNREFUSED 127.0.0.1:5000` from the host Vite: the Compose backend is not running (or `BACKEND_PORT` was changed). Check `docker compose ps backend` and that `127.0.0.1:5000` is published.
- Start page reports a connection problem: inspect `docker compose ps` and `docker compose logs backend db`, then click **Check again**.
- Dependency changes do not appear: rebuild the affected service with `docker compose up --build -d`.
- For database access without publishing a database port: `docker compose exec db psql -U cmt -d cmt` (adjust names if you changed `.env`).

## References

- [Vite guide](https://vite.dev/guide/)
- [Flask application factories](https://flask.palletsprojects.com/en/stable/patterns/appfactories/)
- [Alembic tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html)
