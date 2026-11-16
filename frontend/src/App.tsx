import { useEffect, useState } from 'react';
import { getReadiness } from './api';
import ConferenceList from './features/conferences/ConferenceList';
import ConferenceSubmissions from './features/conferences/ConferenceSubmissions';
import HomePage from './features/home/HomePage';

const sections = [
  {
    id: 'conferences', name: 'Conferences',
    description: 'Set up conferences, define deadlines, and organize the program committee.',
    tasks: ['Update deadlines', 'Manage the program committee'],
  },
  {
    id: 'submissions', name: 'Submissions',
    description: 'Submit a paper, manage co-authors, and track its progress.',
    tasks: ['Upload a paper as a PDF', 'Add co-authors', 'Track or withdraw a submission'],
  },
  {
    id: 'reviews', name: 'Reviews',
    description: 'Assign papers to reviewers and collect scores and feedback.',
    tasks: ['Assign reviewers to papers', 'Open assigned papers', 'Submit scores and written feedback'],
  },
  {
    id: 'decisions', name: 'Decisions',
    description: 'Record acceptance decisions and share outcomes with authors.',
    tasks: ['Record an acceptance or rejection', 'Release decisions and feedback', 'View the outcome of a submission'],
  },
] as const;

type ConnectionState = 'checking' | 'connected' | 'unavailable';

const connectionLabels: Record<ConnectionState, string> = {
  checking: 'Checking database connection…',
  connected: 'Database connected',
  unavailable: 'Database unavailable',
};

export default function App() {
  const [location, setLocation] = useState(() => window.location.hash.slice(1));
  const [connection, setConnection] = useState<ConnectionState>('checking');
  const [attempt, setAttempt] = useState(0);
  const [page, query] = location.split('?', 2);
  const section = sections.find(({ id }) => id === page);
  const params = new URLSearchParams(query);
  const selectedConference = params.get('conference');
  const submissionsConference = page === 'conferences' ? params.get('submissions') : null;

  useEffect(() => {
    function onNavigate() {
      setLocation(window.location.hash.slice(1));
      window.scrollTo(0, 0);
    }
    window.addEventListener('hashchange', onNavigate);
    return () => window.removeEventListener('hashchange', onNavigate);
  }, []);

  useEffect(() => {
    document.title = section ? `${section.name} | Conference Management Tool` : 'Conference Management Tool';
  }, [section]);

  useEffect(() => {
    let active = true;
    getReadiness()
      .then((ready) => {
        if (active) setConnection(ready ? 'connected' : 'unavailable');
      })
      .catch(() => {
        if (active) setConnection('unavailable');
      });
    return () => { active = false; };
  }, [attempt]);

  return (
    <div className="site">
      <header className="site-header">
        <div className="frame header-inner">
          <a className="brand" href="#home" aria-label="Conference Management Tool home">
            <span className="brand-mark" aria-hidden="true"><i /><i /><i /><i /></span>
            <span>Conference<span className="brand-secondary"> Management Tool</span></span>
          </a>
          <nav aria-label="Main navigation">
            {sections.map(({ id, name }) => (
              <a key={id} href={`#${id}`} aria-current={section?.id === id ? 'page' : undefined}>{name}</a>
            ))}
          </nav>
        </div>
      </header>

      <main className="frame">
        {section ? (
          <section className="feature-page" aria-labelledby="page-title">
            <a className="back-link" href="#home">← Back to home</a>
            <h1 id="page-title">{section.name}</h1>
            <p className="intro">{section.description}</p>
            {section.id === 'conferences' && (submissionsConference
              ? <ConferenceSubmissions key={submissionsConference} conferenceId={submissionsConference} />
              : <ConferenceList />)}
            {section.id === 'submissions' && (
              <ConferenceList forSubmission selectedId={selectedConference ?? undefined} />
            )}
            {!submissionsConference && (
              <div className="feature-plan">
                <h2>Planned features</h2>
                <ul>{section.tasks.map((task) => <li key={task}>{task}</li>)}</ul>
              </div>
            )}
          </section>
        ) : (
          <HomePage sections={sections} />
        )}
      </main>

      <footer className="frame site-footer">
        <span role="status" className={`connection ${connection}`}>{connectionLabels[connection]}</span>
        {connection === 'unavailable' && (
          <button className="retry" onClick={() => {
            setConnection('checking');
            setAttempt((value) => value + 1);
          }}>Check again</button>
        )}
      </footer>
    </div>
  );
}
