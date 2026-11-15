import { useState } from 'react';
import type { FormEvent } from 'react';
import { ConferenceRequestError, createConference } from './conferenceApi';
import type { Conference, FieldErrors } from './conferenceApi';

type ConferenceFormProps = {
  onCreated: (conference: Conference) => void;
};

const deadlineFields = [
  { name: 'submissionDeadline', label: 'Submission deadline' },
  { name: 'reviewDeadline', label: 'Review deadline' },
] as const;

export default function ConferenceForm({ onCreated }: ConferenceFormProps) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [fields, setFields] = useState<FieldErrors>({});
  const [confirmation, setConfirmation] = useState('');

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;

    const form = event.currentTarget;
    const data = new FormData(form);
    setSaving(true);
    setError('');
    setFields({});
    setConfirmation('');

    try {
      const conference = await createConference({
        name: String(data.get('name') ?? ''),
        description: String(data.get('description') ?? ''),
        submissionDeadline: utcDeadline(data.get('submissionDeadline')),
        reviewDeadline: utcDeadline(data.get('reviewDeadline')),
      });
      form.reset();
      onCreated(conference);
      setConfirmation(conference.name + ' was created successfully.');
    } catch (failure) {
      if (failure instanceof ConferenceRequestError) {
        setError(failure.message);
        setFields(failure.fields);
      } else {
        setError('Could not confirm the save. Reload the conference list before trying again.');
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="feature-plan" aria-labelledby="create-conference-title">
      <h2 id="create-conference-title">Create a conference</h2>
      <form className="conference-form" onSubmit={submit}>
        <label>
          Name
          <input name="name" required maxLength={255} aria-invalid={Boolean(fields.name)}
            aria-describedby={fields.name ? 'conference-name-error' : undefined} />
        </label>
        {fields.name && <p id="conference-name-error" className="field-error">{fields.name}</p>}
        <label>
          Description
          <textarea name="description" required maxLength={255} rows={3}
            aria-invalid={Boolean(fields.description)}
            aria-describedby={fields.description ? 'conference-description-error' : undefined} />
        </label>
        {fields.description && (
          <p id="conference-description-error" className="field-error">{fields.description}</p>
        )}
        <fieldset className="conference-deadlines" aria-describedby="conference-time-zone">
          <legend>Deadlines</legend>
          <p id="conference-time-zone">Enter both deadlines in UTC.</p>
          {deadlineFields.map(({ name, label }) => (
            <div key={name}>
              <label>
                {label}
                <input type="datetime-local" name={name} required aria-invalid={Boolean(fields[name])}
                  aria-describedby={fields[name] ? name + '-error' : undefined} />
              </label>
              {fields[name] && <p id={name + '-error'} className="field-error">{fields[name]}</p>}
            </div>
          ))}
        </fieldset>
        <button className="conference-submit" type="submit" disabled={saving}>
          {saving ? 'Saving…' : 'Create conference'}
        </button>
        {error && <p className="field-error" role="alert">{error}</p>}
        {confirmation && <p role="status">{confirmation}</p>}
      </form>
    </section>
  );
}

function utcDeadline(value: FormDataEntryValue | null): string {
  // The form asks for UTC, so the browser's local time zone does not affect the date.
  return value ? String(value) + 'Z' : '';
}
