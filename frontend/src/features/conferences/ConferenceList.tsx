import { useEffect, useState } from 'react';

type Conference = {
  id: number;
  name: string;
  description: string;
};

type ConferenceResponse = { conferences: Conference[] };

export default function ConferenceList() {
  const [conferences, setConferences] = useState<Conference[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();

    async function loadConferences() {
      try {
        const response = await fetch('/api/conferences', { signal: controller.signal });
        if (!response.ok) throw new Error('Conference request failed');
        const data: ConferenceResponse = await response.json();
        setConferences(data.conferences);
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      }
    }

    void loadConferences();
    return () => controller.abort();
  }, []);

  return (
    <section className="feature-plan" aria-labelledby="conference-list-title">
      <h2 id="conference-list-title">Example conferences</h2>
      {failed ? <p role="status">Could not load conferences.</p>
        : conferences === null ? <p role="status">Loading conferences…</p>
          : conferences.length === 0 ? <p>No conferences to show.</p>
            : (
              <ul>
                {conferences.map(({ id, name, description }) => (
                  <li key={id}><strong>{name}</strong><p>{description}</p></li>
                ))}
              </ul>
            )}
    </section>
  );
}
