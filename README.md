# ConferenceManagementTool

A Conference Management Tool (CMT) is used for managing academic conferences. It allows organisers/chairs to manage conferences, authors to submit papers and reviewers to evaluate submissions.

This repository contains the development foundation: a React + TypeScript frontend built with Vite, a Flask API and PostgreSQL with the application database schema. The backend also implements the paper submission workflow: PDF upload, metadata extraction (with optional Ollama AI extraction and heuristic fallback), submission and metadata updates. Conference workflows are not implemented yet. Paper endpoints require a Keycloak bearer token; see the [paper API](docs/papers.md#authorization).

## Start the project

Install and start Docker Desktop with Docker Compose. No separate Node.js, Python or PostgreSQL installation is needed for the Docker workflow.

From the repository root:

```sh
cp .env.example .env
docker compose up --build -d
docker compose exec backend alembic upgrade head
```

Open **http://localhost:5173**. The start page should say that the application and database are connected. The first start downloads images and packages and can take a few minutes.

```sh
docker compose ps
docker compose logs -f backend
docker compose down
```

`down` stops the project and preserves the database and paper storage. Do not add `--volumes` unless you intend to delete that data.

The frontend, Flask, pgAdmin and PostgreSQL ports are published only on your own computer. Requests to `/api` are forwarded by Vite to Flask. Flask is published on `127.0.0.1:5000` so a frontend started on the host can reach the Compose backend. This setup uses development servers and is intended for local development, not public deployment.

To run only the frontend on the host, leave the Compose backend running and stop the Compose frontend first; both use port 5173:

```sh
docker compose stop frontend
cd frontend
npm ci
npm run dev
```

## Structure

```text
frontend/
  src/                   React components, CSS and API calls
  vite.config.ts         Development server and API proxy
backend/
  app/
    __init__.py          Flask application factory
    config.py            Environment-based settings
    db.py                SQLAlchemy engine and shared model base
    routes/              API routes grouped by feature
    controllers/         HTTP request handling for feature workflows
    services/            Paper business logic and submission workflow
    repositories/        Database persistence for feature models
    models/              Application database models and request entities
  migrations/            Versioned database migrations
  tests/                 Backend tests
docs/
  development.md         How to extend and maintain the project
  database.md            Tables, relationships and schema tests
compose.yaml             Local frontend, backend and database services
.env.example             Example local settings
```

Frontend source edits and backend edits are picked up automatically. After changing dependencies or Dockerfiles, run `docker compose up --build -d` again. The frontend uses ordinary CSS; Tailwind can be added later.

## Check the foundation

```sh
docker compose exec frontend npm run build
docker compose exec backend pytest
docker compose exec backend alembic upgrade head
docker compose exec backend alembic check
```

The build includes TypeScript checking. Tests cover API availability, a database query, a database outage, JSON errors and the paper submission workflow. Unit tests use isolated SQLite connections; the running start page checks the real PostgreSQL connection.

The migrations create the five Task 2.1 application tables and add `Papers.authors` for the submission API. See the [database documentation](docs/database.md) for the ERD mapping and PostgreSQL test command. Regular `pytest` runs skip the schema tests unless an isolated test database is configured.

Public status endpoints:

| Endpoint | Meaning |
| --- | --- |
| `GET /api/health` | Flask is running; no database query. |
| `GET /api/ready` | Flask can query the database; returns 503 when unavailable. |

Paper submission endpoints:

| Endpoint | Meaning |
| --- | --- |
| `POST /api/papers/pdf` | Upload a PDF as multipart field `pdf`; returns a stored PDF reference. |
| `POST /api/papers/extract-metadata` | Extract title, authors, abstract, summary and conclusion from an uploaded PDF. |
| `POST /api/papers` | Submit a paper from the `CreatePaper` fields. |
| `GET /api/papers/{id}` | Fetch a submitted paper. |
| `PATCH /api/papers/{id}` | Update paper metadata. |

See [paper submission API](docs/papers.md) for payloads, validation and the class-to-module mapping.

## Configuration

Copy `.env.example` to `.env`; keep `.env` out of Git. Its credentials are for local development only. `FRONTEND_PORT` and `BACKEND_PORT` select the host ports for Vite and Flask; change them if 5173 or 5000 is already in use.

Database connection settings are passed to Flask by Compose. `DB_HOST` is the Compose service name `db`. An optional `DATABASE_URL` override is supported by Flask and Alembic for testing or a future deployment; it is not needed for the standard Docker setup.

PostgreSQL initializes its credentials when its data volume is first created. Editing `.env` does not change credentials in an existing database. Keep the values consistent with that database.

`UPLOAD_DIR` is set to `/data/papers`, backed by a separate Docker volume. It is not served as public static content. Upload validation, authorized downloads and size limits belong to the future submission feature.

## Team integration

Keycloak runs as a Compose service and owns login; see [authentication](docs/authentication.md). An Ollama container is intentionally absent and not required to start this project; optional AI metadata extraction via an external or host Ollama server can be enabled in `.env` — see the [Ollama guide in `docs/papers.md`](docs/papers.md#ollama-ai-metadata-extraction) and [development notes](docs/development.md). Paper endpoints return 401 without a Keycloak token; see the [paper API](docs/papers.md#authorization).

Before adding confidential data, the team needs reviewer roles, assignment checks and authorized downloads. Paper upload, submission, fetch and edit now require authentication and author-only ownership; see the [paper API](docs/papers.md#authorization).

## Browse the database with pgAdmin

```sh
docker compose up -d pgadmin
```

Open **http://localhost:5050**. Log in with `PGADMIN_EMAIL` and `PGADMIN_PASSWORD` from your local `.env`. The example development login is `admin@example.com` / `cmt_pgadmin_local_only`.

Expand **Servers → Local development → Conference Management Tool**. When asked for the database password, use `POSTGRES_PASSWORD` from `.env` (the example is `cmt_local_only`). This is separate from the pgAdmin login password.

Your tables are under **Databases → cmt → Schemas → public → Tables**. Right-click a table and select **View/Edit Data → All Rows** to inspect its records. Newly created tables are empty until application data is added. The extra `alembic_version` table tracks schema migrations.

The server connection is preconfigured in `infra/pgadmin/servers.json` without a stored password. If you change the database name or user, update this definition for new installations and the server properties in pgAdmin for an already initialized installation. The database host is `db`, not `localhost`, because pgAdmin runs in Docker.

pgAdmin settings persist in their own volume. Changing `PGADMIN_PASSWORD` in `.env` does not reset an existing pgAdmin account password; the default email/password are used on first initialization. The provided credentials are only for local development. A local editor or desktop client can connect to PostgreSQL at `127.0.0.1:5433`. Use `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` from `.env`. Containers connect to `db:5432`.
