# Application database

The Task 2.1 ERD defines five application tables. SQLAlchemy models are in [schema.py](../backend/app/models/schema.py). Keycloak manages the tables in the red box separately.

## Tables

Each table has a `varchar(255)` primary key called `ID` and two timestamp columns called `createdAt` and `updatedAt`.

| Table | Other columns |
| --- | --- |
| `Users` | `firstname`, `lastname`, `email` |
| `Conference` | `userId` → `Users.ID`, `deadline`, `website`, `title`, `description`, `reviewDeadline` |
| `Submission` | `userId` → `Users.ID`, `paperId` → `Papers.ID`, `conferenceId` → `Conference.ID`, `status`, `decisionReleasedAt`, `decision_revision_id` → `decision_paper_revision.ID` |
| `Papers` | `userId` → `Users.ID`, `pdf`, `title`, `abstract`, `summary`, `conclusion`, `authors`, `desicion` |
| `Feedback` | `userId` → `Users.ID`, `paperId` → `Papers.ID`, `score`, `commentary` |

SQL names preserve the ERD's spelling and case, including `Papers.desicion`. The Python model exposes that column as `Paper.decision`. Quote names containing uppercase letters when writing SQL, for example `SELECT "ID" FROM "Users";`.

Conference deadlines are stored as UTC timestamps. `deadline` is the submission deadline. The US-05 migration adds `reviewDeadline`, which is required when creating a conference and may be null on older rows. When present, it must be later than `deadline`.

`Conference.userId` is nullable in revision `0004_allow_unowned_conferences` for rows created before login was required. New rows always store the authenticated subject; rows that predate the change keep their ownerless state.

PostgreSQL uses unbounded `varchar` for the diagram's `varchar(max)` and `text` for `mediumtext`. `Feedback.score` is an integer.

Revision `0006_submission_conference` implements the one-to-many relationship shown in the ERD. It moves each existing `Conference.SubmissionId` link to the indexed `Submission.conferenceId` column. Legacy submissions without a conference stay unlinked. If multiple conferences point to the same legacy submission, the migration stops so the team can resolve the link. Downgrading stops if a conference has multiple submissions because the old schema can store only one.

`Submission.status` defaults to `pending`. The migration copies an existing accepted or rejected paper decision only when the linked paper identifies one submission. Status changes should write to the submission for the selected conference.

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

## US-09 private decisions and audit history

Revision `0006_private_decisions` adds nullable `Submission.decisionReleasedAt` and the
`decision_audit` table. Existing outcomes remain unreleased; this migration does not
infer release permission or invent historical audit events.

Audit columns are `ID`, `actor_id` (foreign key to `Users.ID`), `submission_id` (foreign
key to `Submission.ID`), `action` (`accepted` or `rejected`, enforced by a check
constraint), and `created_at` (UTC). Decision updates and audit inserts share one
transaction. There is no application endpoint to modify or delete audit records.
Revision `0007_decision_paper_revisions` assigns version identifiers to existing
papers and stores reviewed metadata and the PDF reference in `decision_paper_revision`.
The submission points to its current decision revision and each new audit row
points to the revision for that action. Earlier audit rows retain their original
fields with a null revision reference. A downgrade stops if it would discard
recorded revisions or audit history. Migration tests use a disposable PostgreSQL database.

## Conference deadline audit

Revision `0007_conference_deadline_audit` adds an audit table for recorded deadline
changes. Each row references the conference and the authenticated actor and
stores the action and its UTC timestamp. A downgrade refuses to discard recorded
audit entries.

Revision `0008_merge_deadlines_and_us09` joins the deadline and decision migrations
so databases that already applied either branch can upgrade to the same head.
