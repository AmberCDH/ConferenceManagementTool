import { useEffect, useState } from 'react';
import { keycloak } from '../../auth';
import ConferenceForm from './ConferenceForm';
import { ConferenceRequestError, getConferences } from './conferenceApi';
import type { Conference, ConferenceCatalog } from './conferenceApi';
import { formatConferenceDeadline } from './deadlines';

type ConferenceListProps = {
  forSubmission?: boolean;
  selectedId?: string;
};

export default function ConferenceList({ forSubmission = false, selectedId }: ConferenceListProps) {
  const [catalog, setCatalog] = useState<ConferenceCatalog | null>(null);
  const [loadError, setLoadError] = useState('');

  useEffect(() => {
    if (!keycloak.authenticated) return;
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

  if (!keycloak.authenticated) {
    return (
      <section className="feature-plan" aria-labelledby="conference-login-title">
        <h2 id="conference-login-title">Conferences</h2>
        <p>Log in to view conferences and to create one if you are a chair.</p>
        <button type="button" onClick={() => keycloak.login()}>Log in</button>
      </section>
    );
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
      {!forSubmission && (catalog.canCreate
        ? <ConferenceForm onCreated={addConference} />
        : <p className="feature-plan">Only chairs can create a conference.</p>)}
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
      <p>Submission deadline <time dateTime={conference.submissionDeadline}>{formatConferenceDeadline(deadline)}</time></p>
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
