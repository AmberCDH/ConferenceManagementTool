# Development notes

## Keep the architecture small

The browser calls relative `/api/...` URLs. Vite forwards these requests to Flask during development. Flask owns application rules and database access. A production deployment will need its own web server/API routing and HTTPS configuration; the Vite development proxy is not part of the production build.

Add code when a feature needs it. Start with a route and a model; extract business logic into a separate module when it becomes substantial. There is no need for a generic repository layer, a microservice per feature or placeholder modules for every future requirement.

## Conference creation and discovery

1. [The Flask route](../backend/app/routes/conferences.py) lists saved conferences with `GET /api/conferences` and creates them with `POST /api/conferences`. The POST body has `name`, `description`, `submissionDeadline` and `reviewDeadline`. Send ISO 8601 timestamps with a UTC offset or `Z`.
2. [The app factory](../backend/app/__init__.py) registers the Flask blueprint so the URL works.
3. [The React component](../frontend/src/features/conferences/ConferenceList.tsx) requests the route and renders the result. Keep components and requests for a feature in its `frontend/src/features/` folder.

Conference creation and discovery currently work without login. The `TODO(auth)` markers in the conference routes and [conferenceApi.ts](../frontend/src/features/conferences/conferenceApi.ts) show where to wire in the shared token verifier and authenticated requests. The verifier should populate Flask's `g.claims`. The creation check expects `chair` in `realm_access.roles` when a verified identity is present.

Anonymous conferences are saved with a null `userId`. With a verified Chair, `sub` becomes the owner. On first creation, the API can initialize a missing application profile from the verified `given_name`, `family_name`, and `email` claims in the same transaction.

The Submissions page reads the selected conference from `#submissions?conference=<id>`. The paper submission feature can use this ID when it connects its upload form.

### Chair submission list

The Conferences page lists only the verified Chair's own conferences and shows **View submissions** for each. The author submission picker uses `GET /api/conferences?view=submission` for conference names, descriptions and deadlines. `GET /api/conferences/<conference_id>/submissions` checks the Chair role and filters by both conference ID and owner on the server. The response contains the paper title, submitting user's name and submission status.

The endpoint requires verified `g.claims` and returns 401 while the shared login integration is unavailable. When the auth branch lands, use its login verifier for the endpoint and verify bearer tokens on the conference catalog so it can identify the Chair's conferences. Use the shared authenticated API client for these calls. The backend tests pass verified identities through Flask's request context.

When integrating the paper submission writer, pass the selected `conferenceId` to the backend and persist it on `Submission` in the same transaction as the paper. Use the signed-in submitter's ID for `Submission.userId`. The Chair view reads `Submission.status`, so later review, decision and withdrawal workflows should update that submission's status.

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
