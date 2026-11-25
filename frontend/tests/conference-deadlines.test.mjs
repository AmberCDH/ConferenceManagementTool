import assert from 'node:assert/strict';
import { test } from 'node:test';
process.env.TZ = 'Europe/Amsterdam';
const { formatConferenceDeadline, validateConferenceDeadlines } =
  await import('../src/features/conferences/deadlines.ts');

const deadlines = {
  submissionDeadline: '2028-02-09T14:30',
  reviewDeadline: '2028-02-09T15:00',
};

test('displays the complete date as dd/mm/yyyy and keeps the local time', () => {
  const text = formatConferenceDeadline(new Date('2028-02-09T13:30:00Z'));
  assert.match(text, /^09\/02\/2028\b/);
  assert.match(text, /14:30/);
});

test('converts deadlines entered in local time to UTC for the API', () => {
  assert.deepEqual(
    validateConferenceDeadlines(deadlines, Date.parse('2028-02-09T13:29:00Z')),
    { deadlines: { submissionDeadline: '2028-02-09T13:30:00.000Z', reviewDeadline: '2028-02-09T14:00:00.000Z' } },
  );
});

test('rejects a submission deadline that expires while the form is open', () => {
  for (const submittedAt of ['2028-02-09T13:30:00Z', '2028-02-09T13:32:00Z']) {
    assert.deepEqual(validateConferenceDeadlines(deadlines, Date.parse(submittedAt)), {
      errors: { submissionDeadline: 'The deadline must be in the future.' },
    });
  }
});

test('rejects a review deadline that is equal to or earlier than the submission deadline', () => {
  for (const reviewDeadline of [deadlines.submissionDeadline, '2028-02-09T14:29']) {
    assert.deepEqual(
      validateConferenceDeadlines({ ...deadlines, reviewDeadline }, Date.parse('2028-02-09T13:00:00Z')),
      { errors: { reviewDeadline: 'The review deadline must be later than the submission deadline.' } },
    );
  }
});

test('rejects a time skipped when daylight saving starts', () => {
  assert.deepEqual(
    validateConferenceDeadlines({
      submissionDeadline: '2028-03-26T02:30', reviewDeadline: '2028-03-26T04:00',
    }, Date.parse('2028-03-25T12:00:00Z')),
    { errors: { submissionDeadline: 'Enter a valid local date and time.' } },
  );
});
