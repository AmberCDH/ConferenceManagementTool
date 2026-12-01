# ConferenceManagementTool

A Conference Management Tool (CMT) is used for managing academic conferences. It allows organisers/chairs to manage conferences, authors to submit papers and reviewers to evaluate submissions.

This repository contains a React + TypeScript frontend built with Vite, a Flask API, PostgreSQL, and Keycloak authentication. Implemented workflows include chair-owned conference creation and deadline management, conference submission lists and private chair decisions, and authenticated paper upload, metadata extraction, submission, and author-only metadata updates. Reviewer assignment/review workflows, decision release to authors, and authorized PDF downloads are not implemented. See the [API documentation](docs/papers.md) and [development notes](docs/development.md).

## Start the project

Install and start Docker Desktop with Docker Compose. No separate Node.js, Python, PostgreSQL, Keycloak, or Ollama installation is needed for the Docker workflow. The guarded environment setup below creates `.env` only when it does not already exist, preserving settings in an existing installation.

From the repository root:

```sh
if [ ! -f .env ]; then
  cp .env.example .env
fi
docker compose up --build -d
docker compose exec backend alembic upgrade head
```

```powershell
if (-not (Test-Path -LiteralPath .env -PathType Leaf)) {
  Copy-Item .env.example .env
}
docker compose up --build -d
docker compose exec backend alembic upgrade head
```

The template contains local-only credentials. Keep `.env` out of Git and replace its values before sharing the environment. PostgreSQL's initialization script creates the separate `keycloak` database only when its data volume is first initialized; see [authentication setup](docs/authentication.md#setup) if that volume predates the script.

Open **http://localhost:5173**. The start page should say that the application and database are connected. The first start downloads images and packages and can take a few minutes.

```sh
docker compose ps
docker compose logs -f backend
docker compose down
```

`down` stops the project and preserves the database and paper storage. Do not add `--volumes` unless you intend to delete that data.

The frontend, Flask, pgAdmin, PostgreSQL, and Keycloak ports are published on loopback only by default: 5173, 5000, 5050, 5433, and 8080 respectively. Requests to `/api` are forwarded by Vite to Flask. Ollama is available to Compose services at `ollama:11434` and has no published host port. This setup uses development servers and is intended for local development, not public deployment.

To run only the frontend on the host, leave the Compose backend running and stop the Compose frontend first; both use port 5173:

```powershell
docker compose stop frontend
Set-Location frontend
npm ci
npm run dev
```

This host frontend workflow requires Node.js 24.

## Structure

```text
frontend/
  src/                   React components, CSS and API calls
  vite.config.ts         Development server and API proxy
backend/
  app/
    __init__.py          Flask application factory
    auth/                Keycloak JWT verification and PostgreSQL-backed RBAC
    config.py            Environment-based settings
    db.py                SQLAlchemy engine and shared model base
    routes/              API routes grouped by feature
    controllers/         Paper HTTP request handling
    services/            Paper, PDF and metadata workflows
    repositories/        Paper and user persistence
    models/              Application database models and request entities
  migrations/            Versioned database migrations
  tests/                 Backend tests
infra/
  keycloak/              Imported cmt realm and frontend client
  postgres/              First-initialization SQL for Keycloak database
  pgadmin/               pgAdmin server connection definition
docs/
  authentication.md      Keycloak setup and login
  development.md         How to extend and maintain the project
  database.md            Tables, relationships and PostgreSQL test suite
  papers.md              Paper and metadata API
  role-management.md     RBAC architecture, decorators, and policies
compose.yaml             Local frontend, backend and database services
compose.test.yaml        Full backend tests with disposable PostgreSQL
.env.example             Example local settings
```

The Compose stack also runs Keycloak, Ollama, and pgAdmin. Frontend and backend source edits are bind-mounted; after changing dependencies or Dockerfiles, rebuild with `docker compose up --build -d`. The frontend uses ordinary CSS; Tailwind is not currently configured.

The development images/configuration use Python 3.12, Node.js 24, PostgreSQL 17, Keycloak 26.8.2, Ollama 0.7.0, and pgAdmin 9.19. The frontend dependencies include React 19, TypeScript 5.9, and Vite 7.

## Check the foundation

```sh
docker compose exec frontend npm run build
docker compose exec frontend npm test
docker compose exec backend pytest -q
docker compose -p cmt-cleanup-test -f compose.test.yaml up --build --abort-on-container-exit --exit-code-from tests
docker compose -p cmt-cleanup-test -f compose.test.yaml down --volumes
docker compose exec backend alembic check
```

The frontend build includes TypeScript checking. `npm test` runs Vitest/jsdom tests and Node tests. The regular backend `pytest -q` run uses temporary SQLite databases and skips PostgreSQL integration tests when `TEST_DATABASE_URL` is unset. The PostgreSQL Compose service sets `TEST_DATABASE_URL` and runs the unfiltered `pytest -q` command, so it runs the complete backend suite, including PostgreSQL integration tests. Its database uses a temporary filesystem (`tmpfs`), and the dedicated Compose project name keeps its resources separate from the development project; it defines no persistent volumes. The test service's baseline is 221 passed, 0 skipped; the regular backend baseline is 217 passed, 4 skipped. Frontend baselines are 15 Vitest tests and 16 Node tests passed.

The migrations create the five Task 2.1 application tables and add submission, deadline-audit, private-decision/revision, and RBAC (`Roles`, `UsersRoles`) support. See the [database documentation](docs/database.md) and [role management guide](docs/role-management.md) for schema, migration, and authorization details.

### API overview

`/api/health` and `/api/ready` are public. `/api/me`, paper endpoints, and conference endpoints require a Keycloak bearer token. Chair operations additionally require the `chair` realm role and, where applicable, ownership of the conference. Paper reads and edits are restricted to the paper's author.

| Endpoint | Meaning |
| --- | --- |
| `GET /api/health` | Public liveness check; `200 {"status":"ok"}`. |
| `GET /api/ready` | Public database readiness check; `200 {"status":"ok"}` or `503 {"status":"unavailable"}`. |
| `GET /api/me` | Authenticated identity: `sub`, `username`, `email`; `200`, or `401`. |
| `GET /api/conferences[?view=submission]` | Authenticated catalog; `200 {"conferences":[...],"canCreate":bool}`. Chairs see their own conferences in the normal view, non-chairs see all conferences with an owner, and submission view lists all conferences with an owner. |
| `POST /api/conferences` | Chair creates with JSON `name`, `description`, `submissionDeadline`, `reviewDeadline`; `201 {"conference":...}`. |
| `PATCH /api/conferences/{id}/deadlines` | Owning chair updates either/both deadline fields; `200 {"conference":...}`. |
| `GET /api/conferences/{id}/submissions` | Owning chair lists submissions with status and paper version; `200 {"conference":...,"submissions":[...]}`. |
| `PUT /api/conferences/{id}/submissions/{submissionId}/decision` | Owning chair records JSON `decision` (`accepted`/`rejected`) and `paperVersion`; `200 {"submission":...}`. Decisions remain private. |
| `POST /api/papers/pdf` | Authenticated upload, multipart field `pdf`; `201 {"pdf":"reference.pdf"}`. |
| `POST /api/papers/extract-metadata` | Authenticated JSON `{"pdf":"reference.pdf"}`; `200` with title/authors/abstract/summary/conclusion (nullable). |
| `POST /api/papers` | Authenticated JSON paper fields; optional `conferenceId`; `201` with the author-facing paper object. |
| `GET /api/papers/{id}` | Author-only fetch; `200` paper object. |
| `PATCH /api/papers/{id}` | Author-only partial metadata update; `200` updated paper object. |

Protected endpoints return `401` without a valid token. Chair-only routes return `403` for non-chairs; owner-scoped conference resources return `404` when not found or not owned, while paper ownership mismatches return `403`. Validation commonly returns `400`; conference creation can return `422` for incomplete chair profile claims; conference submission/deadline conflicts return `409`; database constraint failures return `422`, and database/AI service failures may return `503`. Detailed payloads and endpoint-specific behavior are in [papers.md](docs/papers.md) and [development.md](docs/development.md).

CI runs the backend suite on Python 3.12 with PostgreSQL 17 and the frontend build/tests on Node.js 24. See [paper submission API](docs/papers.md) for detailed payloads, validation, and response fields.

## Configuration

Copy `.env.example` to `.env`; keep `.env` out of Git. Its values are for local development only. `FRONTEND_PORT`, `BACKEND_PORT`, and `PGADMIN_PORT` select host ports; change them if their defaults are already in use.

Database connection settings are passed to Flask by Compose. `DB_HOST` is the Compose service name `db`. The application and Alembic support `DATABASE_URL`, but the Compose backend does not forward a `DATABASE_URL` value from `.env`; use the standard `POSTGRES_*` settings for the documented Compose setup. Likewise, Keycloak verification settings have application defaults but are not forwarded from `.env` by the Compose service.

PostgreSQL initializes its credentials when its data volume is first created. Editing `.env` does not change credentials in an existing database. Keep the values consistent with that database.

`UPLOAD_DIR` is set to `/data/papers`, backed by a separate Docker volume. Uploads are restricted to authenticated users and stored privately; metadata fetch/edit is author-only. Reviewer access and authorized PDF downloads are not implemented.

## Team integration

Keycloak runs as a Compose service and owns login; see [authentication](docs/authentication.md). Ollama also runs as a Compose service and pulls the configured model into a persistent volume on startup; see the [Ollama guide in `docs/papers.md`](docs/papers.md#ollama-ai-metadata-extraction).

Conference creation, deadline edits, submission lists, and private decisions are implemented for the owning chair. Reviewer assignments/reviews, decision release to authors, and authorized downloads remain planned; see [development notes](docs/development.md#where-teammates-can-integrate).

## Browse the database with pgAdmin

```sh
docker compose up -d pgadmin
```

Open **http://localhost:5050**. Log in with `PGADMIN_EMAIL` and `PGADMIN_PASSWORD` from your local `.env`.

Expand **Servers → Local development → Conference Management Tool**. When asked for the database password, use `POSTGRES_PASSWORD` from `.env`. This is separate from the pgAdmin login password.

Your tables are under **Databases → cmt → Schemas → public → Tables**. Right-click a table and select **View/Edit Data → All Rows** to inspect its records. Newly created tables are empty until application data is added. The extra `alembic_version` table tracks schema migrations.

The server connection is preconfigured in `infra/pgadmin/servers.json` without a stored password. If you change the database name or user, update this definition for new installations and the server properties in pgAdmin for an already initialized installation. The database host is `db`, not `localhost`, because pgAdmin runs in Docker.

pgAdmin settings persist in their own volume. Changing `PGADMIN_PASSWORD` in `.env` does not reset an existing pgAdmin account password; the configured email/password are used on first initialization. These are local-development credentials only. A local editor or desktop client can connect to PostgreSQL at `127.0.0.1:5433`. Use `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` from `.env`. Containers connect to `db:5432`.
