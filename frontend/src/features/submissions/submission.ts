import type { ExtractedMetadata, PaperFields, PaperPayload } from './paperApi';

export const MAX_PDF_BYTES = 10 * 1024 * 1024;

export const EMPTY_FIELDS: PaperFields = {
  title: '',
  authors: '',
  abstract: '',
  summary: '',
  conclusion: '',
};

type FieldName = keyof PaperFields;

export type FieldErrors = Partial<Record<FieldName, string>>;

// Mirrors the limits enforced by backend/app/models/paper.py.
const LIMITS: Record<FieldName, number> = {
  title: 255,
  authors: 2_000,
  abstract: 50_000,
  summary: 50_000,
  conclusion: 50_000,
};

export function fieldsFromMetadata(metadata: ExtractedMetadata): PaperFields {
  return {
    title: metadata.title ?? '',
    authors: metadata.authors ?? '',
    abstract: metadata.abstract ?? '',
    summary: metadata.summary ?? '',
    conclusion: metadata.conclusion ?? '',
  };
}

export function fieldErrors(fields: PaperFields): FieldErrors {
  const errors: FieldErrors = {};
  for (const name of Object.keys(LIMITS) as FieldName[]) {
    const value = fields[name].trim();
    if (name === 'title' && !value) {
      errors.title = 'A title is required.';
    } else if (name === 'abstract' && !value) {
      errors.abstract = 'An abstract is required.';
    } else if (name === 'authors' && !value) {
      errors.authors = 'At least one author is required.';
    } else if (value.length > LIMITS[name]) {
      errors[name] = `Use at most ${LIMITS[name].toLocaleString()} characters.`;
    }
  }
  return errors;
}

export function payloadFrom(fields: PaperFields): PaperPayload {
  return {
    title: fields.title.trim(),
    abstract: fields.abstract.trim(),
    summary: optional(fields.summary),
    conclusion: optional(fields.conclusion),
    authors: fields.authors.trim(),
  };
}

export function pdfProblem(file: File): string | null {
  if (!file.name.toLowerCase().endsWith('.pdf')) return 'Only PDF files are accepted.';
  if (file.size === 0) return 'The selected PDF is empty.';
  if (file.size > MAX_PDF_BYTES) return 'The PDF must be at most 10 MB.';
  return null;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatSubmittedAt(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

function optional(value: string): string | null {
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}
