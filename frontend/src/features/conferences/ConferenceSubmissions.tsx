import { useEffect, useState } from 'react';
import { DecisionForm } from './DecisionForm';
import { ConferenceRequestError, getConferenceSubmissions } from './conferenceApi';
import type { ConferenceSubmission, ConferenceSubmissionsResponse, SavedDecision } from './conferenceApi';

export default function ConferenceSubmissions({ conferenceId }: { conferenceId: string }) {
  const [data, setData] = useState<ConferenceSubmissionsResponse | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    getConferenceSubmissions(conferenceId, controller.signal)
      .then((response) => {
        if (!controller.signal.aborted) setData(response);
      })
      .catch((failure: unknown) => {
        if (controller.signal.aborted) return;
        setError(failure instanceof ConferenceRequestError
          ? failure.message
          : 'Could not load conference submissions.');
      });
    return () => controller.abort();
  }, [conferenceId]);

  function updateDecision(decision: SavedDecision) {
    setData((current) => current && {
      ...current,
      submissions: current.submissions.map((item) => item.id === decision.id ? { ...item, ...decision } : item),
    });
  }

  return (
    <section className="feature-plan" aria-labelledby="conference-submissions-title">
      <a className="back-link" href="#conferences">← Back to conferences</a>
      <h2 id="conference-submissions-title">{data?.conference.name ?? 'Conference submissions'}</h2>
      {error ? <p role="alert">{error}</p>
        : data ? <SubmissionTable submissions={data.submissions} conferenceId={conferenceId} onSaved={updateDecision} />
          : <p role="status">Loading submissions…</p>}
    </section>
  );
}

export function SubmissionTable({ submissions, conferenceId, onSaved }: {
  submissions: ConferenceSubmission[];
  conferenceId: string;
  onSaved: (decision: SavedDecision) => void;
}) {
  if (submissions.length === 0) return <p role="status">No submissions yet</p>;

  return (
    <div className="conference-submissions-table">
      <table aria-label="Conference submissions">
        <thead>
          <tr>
            <th scope="col">Paper title</th>
            <th scope="col">Author</th>
            <th scope="col">Status</th>
            <th scope="col">Record decision</th>
          </tr>
        </thead>
        <tbody>
          {submissions.map((submission) => (
            <tr key={submission.id}>
              <td>{submission.paperTitle}</td>
              <td>{submission.authorName}</td>
              <td><SubmissionStatus submission={submission} /></td>
              <td>
                <DecisionForm conferenceId={conferenceId} submission={submission} onSaved={onSaved} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SubmissionStatus({ submission }: { submission: ConferenceSubmission }) {
  const { status, recordedPaper, paperVersion } = submission;
  let reviewNote = '';
  if (recordedPaper && recordedPaper.version !== paperVersion) {
    reviewNote = 'Recorded for an earlier version of ' + recordedPaper.title;
  } else if (!recordedPaper && (status === 'accepted' || status === 'rejected')) {
    reviewNote = 'Reviewed version unavailable.';
  }
  return <>
    {formatStatus(status)}
    {reviewNote && <div className="recorded-paper">{reviewNote}</div>}
  </>;
}

function formatStatus(status: string): string {
  const label = status.replaceAll('_', ' ');
  return label.charAt(0).toUpperCase() + label.slice(1);
}
