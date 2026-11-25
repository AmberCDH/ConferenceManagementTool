import { apiFetch } from '../../api';

export type Conference = {
  id: string;
  name: string;
  description: string;
  submissionDeadline: string;
  canViewSubmissions?: boolean;
};

export type ConferenceCatalog = {
  conferences: Conference[];
  canCreate: boolean;
};

export type ConferenceInput = Pick<Conference, 'name' | 'description' | 'submissionDeadline'>
  & { reviewDeadline: string };
export type ConferenceField = keyof ConferenceInput;
export type FieldErrors = Partial<Record<ConferenceField, string>>;

export type ConferenceSubmission = {
  id: string;
  paperTitle: string;
  authorName: string;
  status: string;
};

export type ConferenceSubmissionsResponse = {
  conference: Pick<Conference, 'id' | 'name'>;
  submissions: ConferenceSubmission[];
};

export class ConferenceRequestError extends Error {
  constructor(message: string, public readonly fields: FieldErrors = {}) {
    super(message);
  }
}

const endpoint = '/api/conferences';
const LOGIN_REQUIRED = 'Log in to view and create conferences.';

export async function getConferences(signal: AbortSignal, forSubmission = false): Promise<ConferenceCatalog> {
  const url = forSubmission ? endpoint + '?view=submission' : endpoint;
  const response = await apiFetch(url, { signal, headers: { Accept: 'application/json' } });
  return readResponse<ConferenceCatalog>(response, 'Could not load conferences.');
}

export async function createConference(conference: ConferenceInput): Promise<Conference> {
  const response = await apiFetch(endpoint, {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(conference),
  });
  const data = await readResponse<{ conference: Conference }>(response, 'Could not save the conference.');
  return data.conference;
}

export async function getConferenceSubmissions(
  conferenceId: string,
  signal: AbortSignal,
): Promise<ConferenceSubmissionsResponse> {
  const response = await apiFetch(endpoint + '/' + encodeURIComponent(conferenceId) + '/submissions', {
    signal, headers: { Accept: 'application/json' },
  });
  return readResponse<ConferenceSubmissionsResponse>(response, 'Could not load conference submissions.');
}

async function readResponse<T>(response: Response, fallbackMessage: string): Promise<T> {
  if (response.ok) return response.json();
  const data: { error?: string; fields?: FieldErrors } = await response.json().catch(() => ({}));
  if (response.status === 401) throw new ConferenceRequestError(LOGIN_REQUIRED, data.fields);
  throw new ConferenceRequestError(response.status < 500 && data.error ? data.error : fallbackMessage, data.fields);
}
