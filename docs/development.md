# Development notes

## Keep the architecture small

The browser calls relative `/api/...` URLs. Vite forwards these requests to Flask during development. Flask owns application rules and database access. A production deployment will need its own web server/API routing and HTTPS configuration; the Vite development proxy is not part of the production build.

Add code when a feature needs it. Start with a route and a model; extract business logic into a separate module when it becomes substantial. There is no need for a generic repository layer, a microservice per feature or placeholder modules for every future requirement.

## Follow the Conferences example

1. [The Flask route](../backend/app/routes/conferences.py) handles `GET /api/conferences` and returns a sample conference as JSON. Other controllers go in `backend/app/routes/`, one file per feature to start.
2. [The app factory](../backend/app/__init__.py) registers the Flask blueprint so the URL works.
3. [The React component](../frontend/src/features/conferences/ConferenceList.tsx) requests the route and renders the result. Keep components and requests for a feature in its `frontend/src/features/` folder.

Open <http://localhost:5173/#conferences> to see the example. Open <http://localhost:5173/api/conferences> to inspect the response directly. The sample data lives in the route. Add access checks before returning real conference records.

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

Keycloak owns authentication, roles, and permissions. Coordinate the application user mapping with the teammate implementing Keycloak.

## Where teammates can integrate

- **Authentication:** add settings in `app/config.py`, reusable API access checks in the backend, and login handling in the frontend. Centralized API calls are the place to attach the agreed credentials. Conference membership and ownership checks must still happen on the backend. No authentication or role implementation is included here.
- **AI:** introduce a backend module for the Ollama connection and call it from an authorized API route. Keep addresses and model choices configurable, apply timeouts and keep ordinary workflows usable during an AI outage. The browser should not call Ollama directly. No AI dependencies, containers or routes are included here.
- **Papers:** use `current_app.config["UPLOAD_DIR"]`. Validate uploads and check access on downloads before adding these routes. The storage volume already exists and is not exposed by a static server.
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
- Port already in use: change `FRONTEND_PORT` in `.env` and run `docker compose up -d`.
- Start page reports a connection problem: inspect `docker compose ps` and `docker compose logs backend db`, then click **Check again**.
- Dependency changes do not appear: rebuild the affected service with `docker compose up --build -d`.
- For database access without publishing a database port: `docker compose exec db psql -U cmt -d cmt` (adjust names if you changed `.env`).

## References

- [Vite guide](https://vite.dev/guide/)
- [Flask application factories](https://flask.palletsprojects.com/en/stable/patterns/appfactories/)
- [Alembic tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html)
