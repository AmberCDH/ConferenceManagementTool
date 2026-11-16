import { useEffect, useState } from 'react';
import ConferenceForm from './ConferenceForm';
import { ConferenceRequestError, getConferences } from './conferenceApi';
import type { Conference, ConferenceCatalog } from './conferenceApi';

const deadlineFormat = new Intl.DateTimeFormat(undefined, {
  year: 'numeric',
  month: 'short',
  day: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
  timeZone: 'UTC',
  timeZoneName: 'short',
});

type ConferenceListProps = {
  forSubmission?: boolean;
  selectedId?: string;
};

export default function ConferenceList({ forSubmission = false, selectedId }: ConferenceListProps) {
  const [catalog, setCatalog] = useState<ConferenceCatalog | null>(null);
  const [loadError, setLoadError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    getConferences(controller.signal, forSubmission)
      .then((data) => { if (!controller.signal.aborted) setCatalog(data); })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setLoadError(error instanceof ConferenceRequestError
          ? error.message
          : 'Could not load conferences. Try reloading the page.');
      });
    return () => controller.abort();
  }, [forSubmission]);

  function addConference(conference: Conference) {
    setCatalog((previous) => previous && {
      ...previous,
      conferences: [...previous.conferences, conference].sort((first, second) =>
        Date.parse(first.submissionDeadline) - Date.parse(second.submissionDeadline)
        || first.name.localeCompare(second.name)),
    });
  }

  if (loadError) return <p className="feature-plan" role="status">{loadError}</p>;
  if (!catalog) return <p className="feature-plan" role="status">Loading conferences…</p>;

  if (selectedId !== undefined) {
    const selected = catalog.conferences.find((conference) => conference.id === selectedId);
    return (
      <section className="feature-plan" aria-labelledby="selected-conference-title">
        <h2 id="selected-conference-title">Selected conference</h2>
        {selected
          ? <ConferenceDetails conference={selected} />
          : <p>This conference could not be found.</p>}
        <a href="#submissions">Choose a conference</a>
      </section>
    );
  }

  return (
    <>
      {catalog.canCreate && <ConferenceForm onCreated={addConference} />}
      <section className="feature-plan" aria-labelledby="conference-list-title">
        <h2 id="conference-list-title">{forSubmission ? 'Choose a conference' : 'Conferences'}</h2>
        {catalog.conferences.length === 0 ? <p>No conferences to show.</p> : (
          <ul className="conference-list">
            {catalog.conferences.map((conference) => (
              <li key={conference.id}>
                <ConferenceDetails conference={conference} showSubmissionActions />
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

function ConferenceDetails({ conference, showSubmissionActions = false }: {
  conference: Conference;
  showSubmissionActions?: boolean;
}) {
  const deadline = new Date(conference.submissionDeadline);
  const submissionsOpen = deadline.getTime() > Date.now();
  return (
    <div className="conference-details">
      <h3>{conference.name}</h3>
      <p className="conference-description">{conference.description}</p>
      <p>Submission deadline <time dateTime={conference.submissionDeadline}>{deadlineFormat.format(deadline)}</time></p>
      {conference.canViewSubmissions && showSubmissionActions && (
        <a href={'#conferences?submissions=' + encodeURIComponent(conference.id)}
          aria-label={'View submissions for ' + conference.name}>
          View submissions
        </a>
      )}
      {submissionsOpen && showSubmissionActions && (
        <a href={'#submissions?conference=' + encodeURIComponent(conference.id)}
          aria-label={'Go to submissions for ' + conference.name}>
          Go to submissions
        </a>
      )}
      {!submissionsOpen && <p>Submissions closed</p>}
    </div>
  );
}
