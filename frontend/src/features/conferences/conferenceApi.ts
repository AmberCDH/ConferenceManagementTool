import { apiFetch } from '../../api';

export type Conference = {
  id: string;
  name: string;
  description: string;
  submissionDeadline: string;
  reviewDeadline?: string | null;
  canViewSubmissions?: boolean;
};

export type ConferenceCatalog = {
  conferences: Conference[];
  canCreate: boolean;
};

export type ConferenceInput = Pick<Conference, 'name' | 'description' | 'submissionDeadline'>
  & { reviewDeadline: string };
export type ConferenceDeadlines = Pick<ConferenceInput, 'submissionDeadline' | 'reviewDeadline'>;
export type ConferenceField = keyof ConferenceInput;
export type FieldErrors = Partial<Record<ConferenceField, string>>;

export type Decision = 'accepted' | 'rejected';
export type RecordedPaper = { title: string; version: string };
export type SavedDecision = { id: string; status: Decision; recordedPaper: RecordedPaper };

export type ConferenceSubmission = {
  id: string;
  paperTitle: string;
  paperVersion: string;
  recordedPaper?: RecordedPaper;
  authorName: string;
  status: string;
  decisionReleasedAt?: string | null;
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
const LOGIN_REQUIRED = 'Log in and try again.';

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

export async function updateConferenceDeadlines(
  conferenceId: string,
  deadlines: Partial<ConferenceDeadlines>,
): Promise<Conference> {
  const response = await apiFetch(endpoint + '/' + encodeURIComponent(conferenceId) + '/deadlines', {
    method: 'PATCH',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(deadlines),
  });
  const data = await readResponse<{ conference: Conference }>(response, 'Could not save the deadlines. Please retry.');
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
  const data: { error?: string; fields?: FieldErrors; referenceId?: string } = await response.json().catch(() => ({}));
  let message = fallbackMessage;
  if (response.status === 401) message = LOGIN_REQUIRED;
  else if (response.status < 500 && data.error) message = data.error;
  throw new ConferenceRequestError(message + (data.referenceId ? ' Reference: ' + data.referenceId : ''), data.fields);
}

export async function recordDecision(
  conferenceId: string,
  submissionId: string,
  decision: Decision,
  paperVersion: string,
): Promise<SavedDecision> {
  const response = await apiFetch(endpoint + '/' + encodeURIComponent(conferenceId)
    + '/submissions/' + encodeURIComponent(submissionId) + '/decision', {
    method: 'PUT', headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify({ decision, paperVersion }),
  });
  const data = await readResponse<{ submission: SavedDecision }>(response, 'Could not save the decision. Please retry.');
  return data.submission;
}
