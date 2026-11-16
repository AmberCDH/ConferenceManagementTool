import { useEffect, useState } from 'react';
import { ConferenceRequestError, getConferenceSubmissions } from './conferenceApi';
import type { ConferenceSubmission, ConferenceSubmissionsResponse } from './conferenceApi';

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

  return (
    <section className="feature-plan" aria-labelledby="conference-submissions-title">
      <a className="back-link" href="#conferences">← Back to conferences</a>
      <h2 id="conference-submissions-title">{data?.conference.name ?? 'Conference submissions'}</h2>
      {error ? <p role="alert">{error}</p>
        : data ? <SubmissionTable submissions={data.submissions} />
          : <p role="status">Loading submissions…</p>}
    </section>
  );
}

export function SubmissionTable({ submissions }: { submissions: ConferenceSubmission[] }) {
  if (submissions.length === 0) return <p role="status">No submissions yet</p>;

  return (
    <div className="conference-submissions-table">
      <table aria-label="Conference submissions">
        <thead>
          <tr>
            <th scope="col">Paper title</th>
            <th scope="col">Author</th>
            <th scope="col">Status</th>
          </tr>
        </thead>
        <tbody>
          {submissions.map(({ id, paperTitle, authorName, status }) => (
            <tr key={id}>
              <td>{paperTitle}</td>
              <td>{authorName}</td>
              <td>{formatStatus(status)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function formatStatus(status: string): string {
  const label = status.replaceAll('_', ' ');
  return label.charAt(0).toUpperCase() + label.slice(1);
}
