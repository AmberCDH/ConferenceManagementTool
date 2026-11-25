# Paper submission API

The paper workflow follows the architecture diagram's layers:

| Diagram element | Module |
| --- | --- |
| `paperRoutes` | `backend/app/routes/papers.py` |
| `paperController` | `backend/app/controllers/paper_controller.py` |
| `SubmissionFacade` | `backend/app/services/submission_facade.py` |
| `PaperService` | `backend/app/services/paper_service.py` |
| `PaperRepository` | `backend/app/repositories/paper_repository.py` |
| `CreatePaper` | `backend/app/models/paper.py` |
| `Paper` table | `backend/app/models/schema.py` |

The facade delegates to focused modules: `pdf_upload.py` validates the client filename, size and signature; `pdf_storage.py` owns the upload directory, atomic writes, uploader binding and reference lookup; `pdf_metadata.py` owns the page and text limits plus the heading heuristics; `pdf_sandbox.py` runs that parsing in a child process with a time and memory limit.

## Authorization

Every paper endpoint requires a Keycloak access token: `Authorization: Bearer <token>`. The token's `sub` is the authenticated author; a `userId` form field is ignored and a `userId` JSON field is rejected. A stored paper can be fetched or edited only by its author; another authenticated user receives `403 forbidden`. Assigned-reviewer access is not implemented yet.

## Workflow

1. Upload the PDF with `POST /api/papers/pdf`, multipart field `pdf`.
2. Extract metadata with `POST /api/papers/extract-metadata` and the returned reference.
3. Review or change the metadata, then submit with `POST /api/papers`. Include the chosen `conferenceId` to create a pending conference submission in the same transaction as the paper. The server re-parses the PDF before writing and rejects a damaged file.
4. Fetch or update the stored paper with `GET` or `PATCH /api/papers/{id}`.

```sh
curl -H "Authorization: Bearer $TOKEN" \
  -F "pdf=@paper.pdf" http://localhost:5173/api/papers/pdf
# {"pdf":"3f2c...a1.pdf"}

curl -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"pdf":"3f2c...a1.pdf"}' \
  http://localhost:5173/api/papers/extract-metadata
# {"title":"...","authors":"...","abstract":"...","summary":null,"conclusion":"..."}

curl -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{
  "pdf": "3f2c...a1.pdf",
  "conferenceId": "selected-conference-id",
  "title": "Paper title",
  "abstract": "Paper abstract",
  "summary": "",
  "conclusion": "",
  "authors": "Jane Doe, John Roe"
}' http://localhost:5173/api/papers
```

The uploader, extractor and author are the token's `sub`; a payload that includes `userId` is rejected as an unknown field. The first successful submission links that `sub` to a `Users` row built from the token's `given_name`, `family_name` and `email` claims (falling back to `preferred_username` and then the subject), so no separate account call is needed. The uploader of a PDF and the author of the stored paper must match the same subject. `desicion` is assigned by the server (`pending`) and is not accepted from clients; the spelling follows the database and the class diagram. It is stored but not returned to authors: the outcome stays hidden until an authorized release, and no reviewer route exists yet.

Linked submissions to an unknown conference or a conference without a chair return 404. The deadline and the three-submission limit per author and conference per UTC day return 409 when reached. Legacy API callers that omit `conferenceId` can still create an unlinked paper.

## Response entity

A submitted paper is returned as:

```json
{
  "id": "uuid",
  "userId": "user-1",
  "pdf": "3f2c...a1.pdf",
  "title": "Paper title",
  "abstract": "Paper abstract",
  "summary": null,
  "conclusion": null,
  "authors": "Jane Doe, John Roe",
  "createdAt": "2026-11-12T12:00:00Z",
  "updatedAt": "2026-11-12T12:00:00Z"
}
```

`PATCH /api/papers/{id}` accepts any subset of `title`, `abstract`, `summary`, `conclusion` and `authors`. `authors` cannot be cleared: `null`, an empty string or a whitespace-only value returns `400 authors is required`. `userId`, `pdf`, `conferenceId` and `desicion` cannot be changed through the paper metadata endpoint. Chairs record private outcomes on the linked submission.

## Decision states

`Papers.desicion` follows a three-state model enforced by `PaperService`:

| State | Allowed next state |
| --- | --- |
| `pending` | `accepted` or `rejected` |
| `accepted` | none, terminal |
| `rejected` | none, terminal |

New papers start as `pending`. `PaperService.decide()` is the only writer of the column; it applies the transition table, treats a repeated state as a no-op and returns `None` for an unknown paper. No route exposes it yet: the reviewer role, its assignment check and the decision value set arrive with Keycloak.

## Validation and storage

- Uploads must have a `.pdf` filename, start with the `%PDF-` signature, and be at most 10 MB.
- File names and `userId` values containing Unicode direction controls (for example U+202E, which Windows uses to display a `.exe` as `.pdf`) are rejected.
- Extracted text is never used to resolve a path: every requester supplies a reference returned by the upload endpoint, and the reference is only valid for the user who uploaded it.
- `POST /api/papers` requires `pdf`, `title`, `abstract` and `authors`; `authors` is single-line and limited to 2,000 characters, and `PATCH` rejects a value that would clear it.
- Text fields reject control characters. Newlines and tabs are accepted in `abstract`, `summary` and `conclusion` only.
- Stored files use random UUID names, restrictive permissions and are written atomically under `UPLOAD_DIR`. They are not served as static content.
- Metadata extraction reads at most 10 pages and 200,000 characters, and rejects documents with more than 100 pages. It uses PDF document metadata first, then heading-based section extraction.
- Parsing runs in a child process limited to 10 seconds of CPU and 512 MB of address space (`PDF_EXTRACTION_MEMORY_BYTES` overrides the memory limit). Failures, crashes and timeouts return the same generic error, so parser diagnostics stay server-side.
- A file with a valid signature but an unreadable body is stored, but metadata extraction and submission both reject it with 400 `could not read the uploaded PDF`, and no paper row is written. A scanned PDF with no text layer still submits: extraction returns empty fields and the author supplies the metadata manually.
- The API returns JSON errors with an `error` field. Invalid input returns 400, a database constraint violation returns a generic 422, and an unknown paper returns 404. The backend log names the violated constraint. Unknown-field errors list at most three shortened names.
- The uploader is the token's `sub`; the client cannot choose it. `GET` and `PATCH` return `403` for a different authenticated user. Assigned-reviewer access and authorized downloads are still pending.

`CreatePaper.authors` is required on submission and is stored in the `Papers.authors` column added by migration `0003`; the original Task 2.1 table did not include it. Revision `0004` fills missing authors with the uploader's account name and makes the column `NOT NULL`, so the database rejects a paper without an author list.

## Frontend workflow

`frontend/src/features/submissions/` implements the submission wizard behind the **Submissions** tab (`#submissions`). The page keeps the choice of file, the upload reference and the metadata fields, and walks through four screens:

1. **Submit a Paper** – drop zone or file picker. The chosen file is validated client-side for the `.pdf` extension and the 10 MB limit; `Next` starts the upload.
2. **Processing Your Paper** – upload and extraction run in sequence with a phase stepper. `Cancel` aborts the in-flight request with an `AbortController`.
3. **Review Extracted Information** – the extracted values appear directly in editable fields (title, authors, abstract, summary, conclusion) beside a PDF preview, so they can be checked and corrected without switching screens. Title, authors and abstract are required; limits mirror `backend/app/models/paper.py`. An empty optional field is sent as `null`. `Back` and `Change File` return to the file picker.
4. **Paper Submitted Successfully** – shows the new paper id and submission time.

All requests use `apiFetch`, so they carry the Keycloak token, and the page asks the user to log in when `keycloak.authenticated` is false. The API calls live in `paperApi.ts`: `uploadPdf` (`POST /api/papers/pdf`), `extractMetadata` (`POST /api/papers/extract-metadata`) and `submitPaper` (`POST /api/papers`). Errors are read from the JSON `error` field and shown inline.

Reusable components are in `frontend/src/components/`: `Button`, `Field` (`TextField`, `TextAreaField`), `Notice`, `FileDrop`, `ProgressSteps` and `Icon`. Their styles are in the paper submission block of `frontend/src/styles.css`.
