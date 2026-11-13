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

The facade delegates to three focused modules: `pdf_upload.py` validates the client filename, size and signature; `pdf_storage.py` owns the upload directory, atomic writes and reference lookup; `pdf_metadata.py` owns the page and text limits plus the heading heuristics.

## Workflow

1. Upload the PDF with `POST /api/papers/pdf`, multipart field `pdf`.
2. Extract metadata with `POST /api/papers/extract-metadata`.
3. Review or change the metadata, then submit with `POST /api/papers`.
4. Fetch or update the stored paper with `GET` or `PATCH /api/papers/{id}`.

```sh
curl -F "pdf=@paper.pdf" http://localhost:5173/api/papers/pdf
# {"pdf":"3f2c...a1.pdf"}

curl -H "Content-Type: application/json" \
  -d '{"pdf":"3f2c...a1.pdf"}' \
  http://localhost:5173/api/papers/extract-metadata
# {"title":"...","authors":"...","abstract":"...","summary":null,"conclusion":"..."}

curl -H "Content-Type: application/json" -d '{
  "userId": "user-1",
  "pdf": "3f2c...a1.pdf",
  "title": "Paper title",
  "abstract": "Paper abstract",
  "summary": "",
  "conclusion": "",
  "authors": "Jane Doe, John Roe",
  "desicion": "pending"
}' http://localhost:5173/api/papers
```

`userId` must reference an existing `Users.ID` row; there is no account API yet. The `desicion` spelling follows the database and class diagram.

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

`PATCH /api/papers/{id}` accepts any subset of `title`, `abstract`, `summary`, `conclusion`, `authors` and `desicion`. `userId` and `pdf` are immutable; upload and submit again to replace them.

## Validation and storage

- Uploads must have a `.pdf` filename, start with the `%PDF-` signature, and be at most 10 MB.
- File names containing Unicode direction controls (for example U+202E, which Windows uses to display a `.exe` as `.pdf`) are rejected.
- Stored files use random UUID names, restrictive permissions and are written atomically under `UPLOAD_DIR`. They are not served as static content.
- Metadata extraction reads at most 10 pages and 200,000 characters. It uses PDF document metadata first, then heading-based section extraction.
- A file with a valid signature but an unreadable body is stored and then rejected by metadata extraction with 400 `could not read the uploaded PDF`.
- The API returns JSON errors with an `error` field. Invalid input returns 400, an unknown user returns 422, and an unknown paper returns 404.
- No authentication or ownership check is implemented yet. Do not expose these endpoints publicly.

`CreatePaper.authors` is stored in the nullable `Papers.authors` column added by migration `0003`; the original Task 2.1 table did not include it.
