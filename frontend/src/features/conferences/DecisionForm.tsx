import { useState } from 'react';
import type { FormEvent } from 'react';
import { ConferenceRequestError, recordDecision } from './conferenceApi';
import type { ConferenceSubmission, Decision, SavedDecision } from './conferenceApi';

export function DecisionForm({ conferenceId, submission, onSaved }: {
  conferenceId: string;
  submission: Pick<ConferenceSubmission, 'id' | 'status' | 'decisionReleasedAt' | 'paperVersion'>;
  onSaved: (decision: SavedDecision) => void;
}) {
  const [decision, setDecision] = useState<Decision | ''>('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const unavailable = submission.status === 'withdrawn' || Boolean(submission.decisionReleasedAt);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!decision || saving || unavailable) return;
    setSaving(true);
    setError('');
    setSaved(false);
    try {
      const result = await recordDecision(conferenceId, submission.id, decision, submission.paperVersion);
      onSaved(result);
      setSaved(true);
    } catch (failure: unknown) {
      setError(failure instanceof ConferenceRequestError ? failure.message : 'Could not save the decision. Please retry.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} className="decision-form">
      <label htmlFor={'decision-' + submission.id}>Decision</label>
      <select id={'decision-' + submission.id} value={decision} disabled={saving || unavailable}
        onChange={(event) => { setDecision(event.target.value as Decision | ''); setSaved(false); setError(''); }} required>
        <option value="">Select decision</option>
        <option value="accepted">Accepted</option>
        <option value="rejected">Rejected</option>
      </select>
      <button type="submit" disabled={saving || unavailable || !decision}>
        {saving ? 'Saving…' : 'Save decision'}
      </button>
      {unavailable && <p>{submission.status === 'withdrawn' ? 'Submission withdrawn.' : 'Decision already released.'}</p>}
      {saved && <p role="status">Decision recorded. Not yet released to authors.</p>}
      {error && <p role="alert">{error}</p>}
    </form>
  );
}
