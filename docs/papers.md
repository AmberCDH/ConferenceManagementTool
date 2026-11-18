# Paper submission API

The paper workflow follows the architecture diagram's layers:

| Diagram element | Module |
| --- | --- |
| `paperRoutes` | `backend/app/routes/papers.py` |
| `paperController` | `backend/app/controllers/paper_controller.py` |
| `SubmissionFacade` | `backend/app/services/submission_facade.py` |
| `AIExtractionService` | `backend/app/services/ai_extraction_service.py` |
| `OllamaAdapter` | `backend/app/services/ollama_adapter.py` |
| `PaperService` | `backend/app/services/paper_service.py` |
| `PaperRepository` | `backend/app/repositories/paper_repository.py` |
| `CreatePaper` / `ExtractedMetadata` | `backend/app/models/paper.py` |
| `Paper` table | `backend/app/models/schema.py` |

The facade delegates to focused modules: `pdf_upload.py` validates the client filename, size and signature; `pdf_storage.py` owns the upload directory, atomic writes, uploader binding and reference lookup; `ai_extraction_service.py` and `ollama_adapter.py` extract metadata via an LLM when `OLLAMA_BASE_URL` and `OLLAMA_MODEL` are configured; `pdf_metadata.py` owns the page and text limits plus the heading heuristics used as a fallback; `pdf_sandbox.py` runs that parsing in a child process with a time and memory limit.

## Workflow

1. Upload the PDF with `POST /api/papers/pdf`, multipart fields `pdf` and `userId`.
2. Extract metadata with `POST /api/papers/extract-metadata` and the same `userId`.
3. Review or change the metadata, then submit with `POST /api/papers`.
4. Fetch or update the stored paper with `GET` or `PATCH /api/papers/{id}`.

```sh
curl -F "pdf=@paper.pdf" -F "userId=user-1" http://localhost:5173/api/papers/pdf
# {"pdf":"3f2c...a1.pdf"}

curl -H "Content-Type: application/json" \
  -d '{"pdf":"3f2c...a1.pdf","userId":"user-1"}' \
  http://localhost:5173/api/papers/extract-metadata
# {"title":"...","authors":"...","abstract":"...","summary":null,"conclusion":"..."}

curl -H "Content-Type: application/json" -d '{
  "userId": "user-1",
  "pdf": "3f2c...a1.pdf",
  "title": "Paper title",
  "abstract": "Paper abstract",
  "summary": "",
  "conclusion": "",
  "authors": "Jane Doe, John Roe"
}' http://localhost:5173/api/papers
```

`userId` must reference an existing `Users.ID` row; there is no account API yet. The uploader of a PDF and the `userId` of extraction, submission and the stored paper must match. `desicion` is assigned by the server (`pending`) and is not accepted from clients; the spelling follows the database and the class diagram.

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
  "desicion": "pending",
  "createdAt": "2026-11-12T12:00:00Z",
  "updatedAt": "2026-11-12T12:00:00Z"
}
```

`PATCH /api/papers/{id}` accepts any subset of `title`, `abstract`, `summary`, `conclusion` and `authors`. `userId`, `pdf` and `desicion` are not writable; reviewer roles will change the decision later.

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
- Text fields reject control characters. Newlines and tabs are accepted in `abstract`, `summary` and `conclusion` only.
- Stored files use random UUID names, restrictive permissions and are written atomically under `UPLOAD_DIR`. They are not served as static content.
- Metadata extraction reads at most 10 pages and 200,000 characters, and rejects documents with more than 100 pages. It uses PDF document metadata first, then heading-based section extraction.
- Parsing runs in a child process limited to 10 seconds of CPU and 512 MB of address space (`PDF_EXTRACTION_MEMORY_BYTES` overrides the memory limit). Failures, crashes and timeouts return the same generic error, so parser diagnostics stay server-side.
- A file with a valid signature but an unreadable body is stored and then rejected by metadata extraction with 400 `could not read the uploaded PDF`.
- The API returns JSON errors with an `error` field. Invalid input returns 400, an unknown user returns a generic 422, and an unknown paper returns 404. Unknown-field errors list at most three shortened names.
- The uploader is checked against the stored upload, but the client still chooses `userId` until Keycloak authentication is wired in. Do not expose these endpoints publicly.

`CreatePaper.authors` is stored in the nullable `Papers.authors` column added by migration `0003`; the original Task 2.1 table did not include it.
