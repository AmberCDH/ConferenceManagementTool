import type { ConferenceDeadlines, FieldErrors } from './conferenceApi';

type DeadlineField = keyof ConferenceDeadlines;

export const deadlineFields = [
  { name: 'submissionDeadline', label: 'Submission deadline' },
  { name: 'reviewDeadline', label: 'Review deadline' },
] as const;
type DeadlineValidation = { deadlines: ConferenceDeadlines; errors?: never }
  | { errors: FieldErrors; deadlines?: never };
type ParsedLocalDeadline = { date: Date; error?: never } | { date?: never; error: string };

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

export function validateConferenceDeadlines(values: ConferenceDeadlines, now: number): DeadlineValidation {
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

export function readDeadlineFields(form: FormData): ConferenceDeadlines {
  return {
    submissionDeadline: String(form.get('submissionDeadline') ?? ''),
    reviewDeadline: String(form.get('reviewDeadline') ?? ''),
  };
}

export function formatLocalDeadlineInput(value: Date): string {
  return new Date(value.getTime() - value.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

export function parseLocalDeadline(value: string): ParsedLocalDeadline {
  const date = new Date(value);
  // Reject clock times skipped during a daylight-saving transition.
  if (!Number.isFinite(date.getTime()) || formatLocalDeadlineInput(date) !== value) {
    return { error: 'Enter a valid local date and time.' };
  }

  // Date picks the earlier occurrence when the clock goes back. Check whether
  // the next offset maps a second instant to the same local minute.
  const nextDay = new Date(date.getTime() + 24 * 60 * 60_000);
  const offsetChange = nextDay.getTimezoneOffset() - date.getTimezoneOffset();
  if (offsetChange > 0 && formatLocalDeadlineInput(new Date(date.getTime() + offsetChange * 60_000)) === value) {
    return { error: 'This local time occurs twice when the clocks change. Choose a different time.' };
  }
  return { date };
}

function readFutureDeadline(value: string, field: DeadlineField, now: number, errors: FieldErrors): Date | null {
  const { date, error } = parseLocalDeadline(value);
  if (!date) {
    errors[field] = error;
    return null;
  }
  if (date.getTime() <= now) {
    errors[field] = 'The deadline must be in the future.';
    return null;
  }
  return date;
}
