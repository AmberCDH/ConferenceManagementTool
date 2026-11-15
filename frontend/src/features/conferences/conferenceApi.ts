export type Conference = {
  id: string;
  name: string;
  description: string;
  submissionDeadline: string;
};

export type ConferenceCatalog = {
  conferences: Conference[];
  canCreate: boolean;
};

export type ConferenceInput = Omit<Conference, 'id'> & { reviewDeadline: string };
export type ConferenceField = keyof ConferenceInput;
export type FieldErrors = Partial<Record<ConferenceField, string>>;

export class ConferenceRequestError extends Error {
  constructor(message: string, public readonly fields: FieldErrors = {}) {
    super(message);
  }
}

const endpoint = '/api/conferences';

// TODO(auth): use the shared authenticated apiFetch helper for both requests.
export async function getConferences(signal: AbortSignal): Promise<ConferenceCatalog> {
  const response = await fetch(endpoint, { signal, headers: { Accept: 'application/json' } });
  return readResponse<ConferenceCatalog>(response, 'Could not load conferences.');
}

export async function createConference(conference: ConferenceInput): Promise<Conference> {
  const response = await fetch(endpoint, {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(conference),
  });
  const data = await readResponse<{ conference: Conference }>(response, 'Could not save the conference.');
  return data.conference;
}

async function readResponse<T>(response: Response, fallbackMessage: string): Promise<T> {
  if (response.ok) return response.json();
  const data: { error?: string; fields?: FieldErrors } = await response.json().catch(() => ({}));
  throw new ConferenceRequestError(response.status < 500 && data.error ? data.error : fallbackMessage, data.fields);
}
