import { apiFetch } from '../../api';

export type PaperFields = {
  title: string;
  authors: string;
  abstract: string;
  summary: string;
  conclusion: string;
};

export type ExtractedMetadata = {
  title: string | null;
  authors: string | null;
  abstract: string | null;
  summary: string | null;
  conclusion: string | null;
};

export type SubmittedPaper = {
  id: string;
  title: string;
  createdAt: string;
  updatedAt: string;
};

export type PaperPayload = {
  title: string;
  abstract: string;
  summary: string | null;
  conclusion: string | null;
  authors: string;
};

export class PaperApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = 'PaperApiError';
    this.status = status;
  }
}

async function request<T>(input: string, init: RequestInit): Promise<T> {
  const response = await apiFetch(input, init);
  if (!response.ok) {
    let message = response.status === 413
      ? 'The PDF must be at most 10 MB.'
      : `The request failed (${response.status}).`;
    try {
      const body: unknown = await response.json();
      if (typeof body === 'object' && body !== null && 'error' in body && typeof body.error === 'string') {
        message = body.error;
      }
    } catch {
      // Keep the fallback message when the body is not JSON.
    }
    if (response.status === 401) message = 'Your session has ended. Log in and try again.';
    throw new PaperApiError(message, response.status);
  }
  return response.json() as Promise<T>;
}

export function uploadPdf(file: File, signal?: AbortSignal): Promise<string> {
  const form = new FormData();
  form.append('pdf', file);
  return request<{ pdf: string }>('/api/papers/pdf', { method: 'POST', body: form, signal })
    .then(({ pdf }) => pdf);
}

export function extractMetadata(pdf: string, signal?: AbortSignal): Promise<ExtractedMetadata> {
  return request<ExtractedMetadata>('/api/papers/extract-metadata', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pdf }),
    signal,
  });
}

export function submitPaper(
  pdf: string,
  payload: PaperPayload & { conferenceId: string },
  signal?: AbortSignal,
): Promise<SubmittedPaper> {
  return request<SubmittedPaper>('/api/papers', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pdf, ...payload }),
    signal,
  });
}
