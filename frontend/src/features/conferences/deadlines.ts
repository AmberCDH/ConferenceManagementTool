import type { ConferenceInput, FieldErrors } from './conferenceApi';

type DeadlineValues = Pick<ConferenceInput, 'submissionDeadline' | 'reviewDeadline'>;
type DeadlineField = keyof DeadlineValues;
type DeadlineValidation = { deadlines: DeadlineValues; errors?: never }
  | { errors: FieldErrors; deadlines?: never };

const deadlineFormat = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  timeZoneName: 'short',
});

export function formatConferenceDeadline(date: Date): string {
  return deadlineFormat.format(date);
}

export function validateConferenceDeadlines(values: DeadlineValues, now: number): DeadlineValidation {
  const errors: FieldErrors = {};
  const submission = readFutureDeadline(values.submissionDeadline, 'submissionDeadline', now, errors);
  const review = readFutureDeadline(values.reviewDeadline, 'reviewDeadline', now, errors);

  if (!submission || !review) return { errors };
  if (review <= submission) {
    return { errors: { reviewDeadline: 'The review deadline must be later than the submission deadline.' } };
  }

  return {
    deadlines: {
      submissionDeadline: submission.toISOString(),
      reviewDeadline: review.toISOString(),
    },
  };
}

function readFutureDeadline(value: string, field: DeadlineField, now: number, errors: FieldErrors): Date | null {
  const date = new Date(value);
  const timestamp = date.getTime();
  if (!Number.isFinite(timestamp)) {
    errors[field] = 'Enter a valid local date and time.';
    return null;
  }
  // Check the local clock time, since Date shifts nonexistent times during a daylight-saving change.
  const localTime = new Date(timestamp - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
  if (localTime !== value) {
    errors[field] = 'Enter a valid local date and time.';
    return null;
  }
  if (timestamp <= now) {
    errors[field] = 'The deadline must be in the future.';
    return null;
  }
  return date;
}
