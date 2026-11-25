# Application database

The Task 2.1 ERD defines five application tables. SQLAlchemy models are in [schema.py](../backend/app/models/schema.py). Keycloak manages the tables in the red box separately.

## Tables

Each table has a `varchar(255)` primary key called `ID` and two timestamp columns called `createdAt` and `updatedAt`.

| Table | Other columns |
| --- | --- |
| `Users` | `firstname`, `lastname`, `email` |
| `Conference` | `userId` → `Users.ID`, `SubmissionId` → `Submission.ID`, `deadline`, `website`, `title`, `description`, `reviewDeadline` |
| `Submission` | `userId` → `Users.ID`, `paperId` → `Papers.ID` |
| `Papers` | `userId` → `Users.ID`, `pdf`, `title`, `abstract`, `summary`, `conclusion`, `authors`, `desicion` |
| `Feedback` | `userId` → `Users.ID`, `paperId` → `Papers.ID`, `score`, `commentary` |

SQL names preserve the ERD's spelling and case, including `Papers.desicion`. The Python model exposes that column as `Paper.decision`. Quote names containing uppercase letters when writing SQL, for example `SELECT "ID" FROM "Users";`.

Conference deadlines are stored as UTC timestamps. `deadline` is the submission deadline. The US-05 migration adds `reviewDeadline`, which is required when creating a conference and may be null on older rows. When present, it must be later than `deadline`.

`Conference.userId` is nullable in revision `0004_allow_unowned_conferences` for rows created before login was required. New rows always store the authenticated subject; rows that predate the change keep their ownerless state.

PostgreSQL uses unbounded `varchar` for the diagram's `varchar(max)` and `text` for `mediumtext`. `Feedback.score` is an integer.

The migration follows the diagram's listed foreign-key columns. A `Conference` row therefore has a single optional `SubmissionId`, although the relationship line in the ERD suggests one conference can have many submissions. If the team needs that relationship, update the ERD and schema together in a later migration.

## Apply migrations

From the repository root, with Docker running:

```sh
docker compose exec backend alembic upgrade head
docker compose exec backend alembic current
docker compose exec backend alembic check
```

Revision `0002` replaces the earlier schema with the five ERD tables. It checks that every affected table is empty before dropping any table. If a previous database contains records, the migration stops and leaves the existing data in place. Agree on a data conversion before migrating a populated database.

Revision `0003` adds the `Papers.authors` column used by the paper submission API. Revision `0004` backfills papers that have no authors with the uploader's account name and makes the column `NOT NULL`; the API also requires a non-empty value on create and rejects clearing it on update. Downgrading `0004` only relaxes the column again and does not undo the backfill.

## Run schema tests

```sh
docker compose -f compose.test.yaml up --build --abort-on-container-exit --exit-code-from tests
docker compose -f compose.test.yaml down --volumes
```

The tests use a disposable PostgreSQL database. They verify the table and column names, foreign keys, model consistency, and that migration stops when an earlier table contains data.
