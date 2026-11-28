import { useState } from 'react';
import type { FormEvent } from 'react';
import { ConferenceRequestError } from './conferenceApi';
import type { Conference, ConferenceDeadlines, FieldErrors } from './conferenceApi';
import DeadlineFields from './DeadlineFields';
import { deadlineFields, formatLocalDeadlineInput, parseLocalDeadline, readDeadlineFields } from './deadlines';

export default function EditConferenceDeadlines({ conference, saving, onSave, onCancel }: {
  conference: Conference;
  saving: boolean;
  onSave: (changes: Partial<ConferenceDeadlines>) => Promise<void>;
  onCancel: () => void;
}) {
  const [error, setError] = useState('');
  const [fields, setFields] = useState<FieldErrors>({});
  const initial = {
    submissionDeadline: formatLocalDeadlineInput(new Date(conference.submissionDeadline)),
    reviewDeadline: conference.reviewDeadline ? formatLocalDeadlineInput(new Date(conference.reviewDeadline)) : '',
  };

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;

    const values = readDeadlineFields(new FormData(event.currentTarget));
    const changes: Partial<ConferenceDeadlines> = {};
    const errors: FieldErrors = {};
    for (const { name } of deadlineFields) {
      // Keep the exact stored instant for untouched values, including seconds and offsets.
      if (values[name] && values[name] === initial[name]) continue;
      const { date, error: fieldError } = parseLocalDeadline(values[name]);
      if (date) changes[name] = date.toISOString();
      else errors[name] = fieldError;
    }
    setFields(errors);
    setError('');
    if (Object.keys(errors).length > 0) {
      setError('Check the highlighted fields.');
      return;
    }
    if (Object.keys(changes).length === 0) {
      setError('Change at least one deadline before saving.');
      return;
    }

    try {
      await onSave(changes);
    } catch (failure) {
      if (failure instanceof ConferenceRequestError) {
        setError(failure.message);
        setFields(failure.fields);
      } else {
        setError('Could not confirm the save. Reload the conference list before trying again.');
      }
    }
  }

  return (
    <form className="conference-form" aria-label={'Edit deadlines for ' + conference.name} onSubmit={submit}>
      <DeadlineFields errors={fields} values={initial} disabled={saving} />
      <div className="deadline-editor-actions">
        <button className="conference-submit" type="submit" disabled={saving}>
          {saving ? 'Saving…' : 'Save deadlines'}
        </button>
        <button className="deadline-edit-button" type="button" disabled={saving} onClick={onCancel}>Cancel</button>
      </div>
      {error && <p className="field-error" role="alert">{error}</p>}
    </form>
  );
}
