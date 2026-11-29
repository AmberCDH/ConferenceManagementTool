# Authentication (Keycloak)

Login and registration are handled by [Keycloak](https://www.keycloak.org/), which runs as a service in `compose.yaml`. The application never sees or stores passwords.

**Current status:** users can register, log in and log out. `GET /api/me` and every paper and conference endpoint require a login. Conference creation and deadline changes, submission lists, and decision recording require the `chair` realm role and enforce conference ownership where applicable. Paper fetch and update are author-only. Reviewer assignment/access and decision release to authors are not implemented.

## How it works

1. The user clicks **Log in** or **Register**. The browser is redirected to Keycloak (`http://localhost:8080`).
2. The user registers or signs in on the Keycloak page.
3. Keycloak redirects back to the frontend with a one-time code. `keycloak-js` exchanges it for an **access token**, using PKCE.
4. The frontend sends the token with API requests: `Authorization: Bearer <token>` (`apiFetch` in `frontend/src/api.ts`).
5. Flask checks the token's signature, issuer, expiry, and authorized client (`azp`) using Keycloak's public keys (`@login_required` in `backend/app/auth/auth.py`). It does not validate the token audience (`aud`).

The backend never reads Keycloak's database. It only downloads Keycloak's public keys over HTTP, and everything else it needs (user id, username, email) is inside the token.

| What | Where |
| --- | --- |
| Keycloak service | `compose.yaml` (service `keycloak`) |
| Realm definition (clients, settings; no users) | `infra/keycloak/import/cmt-realm.json` |
| Keycloak's own database | database `keycloak` in the `db` service (separate from `cmt`) |
| Frontend Keycloak setup | `frontend/src/auth.ts`, `frontend/src/main.tsx` |
| Frontend API helper that adds the token | `frontend/src/api.ts` (`apiFetch`) |
| Backend token check | `backend/app/auth/auth.py` |
| Backend RBAC & ownership policies | `backend/app/auth/rbac.py` (see [role-management.md](role-management.md)) |
| Example protected route | `backend/app/routes/me.py` |
| Settings | `backend/app/config.py` |

Keycloak stores its data in a separate database (`keycloak`), so it does not interfere with the application schema or `alembic check` on `cmt`.

## Setup

### New clone

```sh
if [ ! -f .env ]; then
  cp .env.example .env
fi
docker compose up --build -d
docker compose exec backend alembic upgrade head
```

On Windows PowerShell, use the guarded setup below instead; it leaves an existing `.env` untouched:

```powershell
if (-not (Test-Path -LiteralPath .env -PathType Leaf)) {
  Copy-Item .env.example .env
}
docker compose up --build -d
docker compose exec backend alembic upgrade head
```

Keep `.env` local and do not commit it.

On the first start, PostgreSQL creates the `keycloak` database (`infra/postgres/init/`) and Keycloak imports the `cmt` realm. Keycloak needs a short while to start; check with `docker compose logs -f keycloak`.

### Existing clone (database volume already exists)

PostgreSQL runs its init scripts only when the data volume is created, so create the database once by hand:

```sh
git pull
docker compose up -d db
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "CREATE DATABASE keycloak;"'
docker compose up --build -d
```

"database already exists" can be ignored.

### Try it

1. Open <http://localhost:5173>.
2. Click **Register** and create an account. **Use a fake email and a throwaway password.**
3. You are returned to the app, logged in. The footer shows "Backend recognises you as <username>".
4. Check that protection works: `curl.exe -i http://localhost:5173/api/me` must return `401` (use `curl.exe` rather than PowerShell's `curl` alias).
5. Conference creation requires the `chair` realm role, which new accounts do not get automatically. In the admin console open **Users**, select your account, then **Role mapping → Assign role → chair**. Without it the Conferences page shows the list but not the creation form, and `POST /api/conferences` returns `403`.

Every developer runs their own Keycloak, so accounts are not shared between machines.

### Keycloak admin console

<http://localhost:8080/admin>, log in with user `admin` and the password configured by `KC_ADMIN_PASSWORD` in your local `.env`. The bootstrap credentials are used only when Keycloak first initializes its database. Application users live in the **cmt** realm; the **master** realm is only for administering Keycloak. Do not create application users in `master`.

## Using authentication in code

### Backend: protect a route

```python
from flask import Blueprint, g
from app.auth import login_required

bp = Blueprint("example", __name__, url_prefix="/api")

@bp.get("/example")
@login_required
def example():
    user_id = g.claims["sub"]          # stable, unique user id
    username = g.claims.get("preferred_username")
    return {"user": username}
```

- Use `sub` as the identifier for your own database records. Usernames and emails can change; `sub` does not.
- A missing, expired or invalid token returns `401` with `{"error": "Unauthorized"}`. The reason is logged ("Token rejected: ...") without the token itself.
- `@login_required` only proves *who* the user is. The backend must enforce authorization too; current chair operations check both the `chair` role and conference ownership.
- Tests that call protected routes must pass `KEYCLOAK_ISSUER`, `KEYCLOAK_JWKS_URL` and `KEYCLOAK_CLIENT_ID` in `test_config`, and should mock the key lookup.

### Frontend: call the API with the token

```ts
import { apiFetch } from './api';

const response = await apiFetch('/api/example');
```

`apiFetch` behaves like `fetch` but adds the token and refreshes it when it is about to expire. Plain `fetch` sends no token. In components, `keycloak.authenticated` and `keycloak.tokenParsed?.preferred_username` (from `frontend/src/auth.ts`) tell you whether and who is logged in.

Hiding a button in the frontend is not a security measure. The backend must enforce every rule.

## Configuration

| Setting | Where | Default | Meaning |
| --- | --- | --- | --- |
| `KC_ADMIN_PASSWORD` | `.env` | Set in the local environment template | First admin password. Only used when Keycloak first initializes its database. |
| `KEYCLOAK_ISSUER` | environment, read in `config.py` | `http://localhost:8080/realms/cmt` | The address *browsers* use. Must equal the `iss` claim in tokens. |
| `KEYCLOAK_JWKS_URL` | environment, read in `config.py` | `http://keycloak:8080/realms/cmt/protocol/openid-connect/certs` | The address the *backend container* uses to fetch Keycloak's public keys. |
| `KEYCLOAK_CLIENT_ID` | environment, read in `config.py` | `frontend` | Client ID used by the frontend. |
| `KEYCLOAK_ALLOWED_CLIENTS` | environment, read in `config.py` | `frontend,bruno-local` | Comma-separated client IDs allowed to call the API. `bruno-local` is for local Bruno testing only; set `KEYCLOAK_ALLOWED_CLIENTS=frontend` outside development. |
| Keycloak URL, realm, client id | `frontend/src/auth.ts` | `http://localhost:8080`, `cmt`, `frontend` | Frontend connection settings. |

There are two Keycloak addresses because `localhost` inside the backend container means the backend itself, not Keycloak. `KC_HOSTNAME: http://localhost:8080` in `compose.yaml` makes Keycloak always put the browser address in tokens.

The backend supports overriding `KEYCLOAK_ISSUER`, `KEYCLOAK_JWKS_URL`, `KEYCLOAK_CLIENT_ID`, and `KEYCLOAK_ALLOWED_CLIENTS`, but `compose.yaml` does not pass those variables from `.env` into the backend container. In the documented Compose setup, the backend therefore uses its application defaults. Changing those values in `.env` alone does not override them.

### Changed frontend port

The imported client only allows `http://localhost:5173`. If you set `FRONTEND_PORT` to something else, add `http://localhost:<port>/*` to **Valid redirect URIs** and **Valid post logout redirect URIs**, and `http://localhost:<port>` to **Web origins**, under Clients → `frontend` in the `cmt` realm. This is a local change and is not shared with the team.

## Changing the Keycloak configuration (realm)

The realm is imported **only if it does not exist yet**, so editing the JSON does nothing on a machine that already has the realm. Workflow:

1. Make the change in the admin console of your local Keycloak.
2. Export: Realm settings → Action → **Partial export** (include clients and roles/groups). Replace `infra/keycloak/import/cmt-realm.json`.
3. Review the diff before committing. It must contain no users, passwords, real email addresses or secrets.
4. Commit the JSON together with any code change that depends on it.
5. Everyone else resets their Keycloak database after pulling:

```sh
docker compose stop keycloak
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "DROP DATABASE keycloak;" -c "CREATE DATABASE keycloak;"'
docker compose up -d keycloak
```

This deletes the local Keycloak accounts (register again) but leaves the application database `cmt` untouched. Check the database name before running it.

**Team rule:** realm changes go through the JSON file. A setting changed only in someone's console is lost for everyone else.

## Useful commands

```sh
docker compose ps                    # are all services up?
docker compose logs -f keycloak      # Keycloak log
docker compose logs backend          # includes "Token rejected: ..." lines
docker compose restart keycloak
docker compose down                  # stop, keep data
```

Do not use `docker compose down -v` unless you want to delete **all** data, including the application database, papers and the Keycloak accounts.

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| Keycloak error "Invalid redirect URI" | Frontend port differs from the client's redirect URIs (see Changed frontend port). |
| Login loop, or CORS error in the browser console | Client **Web origins** is missing or wrong. |
| Keycloak container keeps restarting | The `keycloak` database does not exist (existing clone: create it, see Setup). Check `docker compose logs keycloak`. |
| Port 8080 already in use | Another program or an old standalone Keycloak container is running. |
| Footer says "Backend check failed (401)" | Read `docker compose logs backend`. "Invalid issuer" means tokens do not carry `http://localhost:8080/realms/cmt`; check `KC_HOSTNAME` and `KEYCLOAK_ISSUER`. |
| Backend log shows a connection error to `keycloak` | Keycloak is not running yet, or `KEYCLOAK_JWKS_URL` is wrong. |
| Page is blank | Check the browser console. A Keycloak start-up failure is logged there; the app should still render without login. |
| Realm settings missing after a pull | Reset the Keycloak database (see Changing the Keycloak configuration). |

## Limitations (development only)

- Keycloak runs in `start-dev` mode over plain HTTP with an easily guessed admin password. Ports are bound to `127.0.0.1` only. Do not expose them.
- Keycloak connects to PostgreSQL as the same user as the application. A dedicated, restricted role would be needed beyond local development.
- Self-registration is on, but email verification and password reset by email are off, because no mail server is configured.
- The backend checks signature, issuer, expiry and the issuing client (`azp`). It does not check the token audience (`aud`).
- Tokens are valid until they expire (minutes) even if the user is deleted or logged out elsewhere.
- Tokens are kept in memory only, so a page reload triggers a quick redirect to Keycloak and back to restore the session.
- The application creates a `Users` profile on a user's first paper submission or, for a chair, first conference creation. Paper submission can fall back to the username or subject when name/email claims are missing; conference creation requires first name, last name, and email and returns `422` if they are missing. Names and emails are captured at profile creation and are not refreshed afterwards; there is no account-management API.

A production deployment needs at least: Keycloak in production mode (`start`) with HTTPS and a real hostname, strong credentials from a secret store, a dedicated database role, exact redirect URIs (no wildcards), email verification with a mail server, and an audience check.

## Open decisions

- **Role scope.** Keycloak provides global realm roles (such as `chair`), while dynamic application roles (`chair`, `author`, `reviewer`) and resource-ownership checks are stored in PostgreSQL (`Roles`, `UsersRoles`) and enforced by `RoleService` in `backend/app/auth/rbac.py`. See [role-management.md](role-management.md) for details. Reviewer assignment endpoints are still pending.
- **Realm drift.** Agree who maintains `cmt-realm.json`.
