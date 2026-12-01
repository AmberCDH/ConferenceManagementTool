import { useEffect, useState } from 'react';
import { keycloak } from '../../auth';
import ConferenceForm from './ConferenceForm';
import EditConferenceDeadlines from './EditConferenceDeadlines';
import { ConferenceRequestError, getConferences, updateConferenceDeadlines } from './conferenceApi';
import type { Conference, ConferenceCatalog, ConferenceDeadlines } from './conferenceApi';
import { formatConferenceDeadline } from './deadlines';

type ConferenceListProps = {
  forSubmission?: boolean;
  selectedId?: string;
};

export default function ConferenceList({ forSubmission = false, selectedId }: ConferenceListProps) {
  const [catalog, setCatalog] = useState<ConferenceCatalog | null>(null);
  const [loadError, setLoadError] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [savingDeadlines, setSavingDeadlines] = useState(false);
  const [confirmation, setConfirmation] = useState('');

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
      conferences: sortConferences([...previous.conferences, conference]),
    });
  }

  async function saveDeadlines(conferenceId: string, changes: Partial<ConferenceDeadlines>) {
    setSavingDeadlines(true);
    try {
      const updated = await updateConferenceDeadlines(conferenceId, changes);
      setCatalog((previous) => previous && {
        ...previous,
        conferences: sortConferences(previous.conferences.map((conference) =>
          conference.id === updated.id ? updated : conference)),
      });
      setEditingId(null);
      setConfirmation('Deadlines updated for ' + updated.name + '.');
    } finally {
      setSavingDeadlines(false);
    }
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
        {confirmation && <p role="status">{confirmation}</p>}
        {catalog.conferences.length === 0 ? <p>No conferences to show.</p> : (
          <ul className="conference-list">
            {catalog.conferences.map((conference) => (
              <li key={conference.id}>
                <ConferenceDetails conference={conference} showSubmissionActions />
                {conference.canViewSubmissions && !forSubmission && (
                  editingId === conference.id
                    ? <EditConferenceDeadlines conference={conference} saving={savingDeadlines}
                        onSave={(changes) => saveDeadlines(conference.id, changes)}
                        onCancel={() => setEditingId(null)} />
                    : <button className="deadline-edit-button" type="button" disabled={savingDeadlines}
                        aria-label={'Edit deadlines for ' + conference.name}
                        onClick={() => { setConfirmation(''); setEditingId(conference.id); }}>
                        Edit deadlines
                      </button>
                )}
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
      {conference.reviewDeadline && (
        <p>Review deadline <time dateTime={conference.reviewDeadline}>
          {formatConferenceDeadline(new Date(conference.reviewDeadline))}
        </time></p>
      )}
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

function sortConferences(conferences: Conference[]): Conference[] {
  return conferences.sort((first, second) =>
    Date.parse(first.submissionDeadline) - Date.parse(second.submissionDeadline)
    || first.name.localeCompare(second.name));
}
