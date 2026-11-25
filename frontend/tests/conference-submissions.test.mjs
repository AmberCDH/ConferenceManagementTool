import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';

let vite;
let SubmissionTable;

before(async () => {
  vite = await createServer({
    configFile: false,
    optimizeDeps: { noDiscovery: true },
    server: { middlewareMode: true, ws: false },
  });
  ({ SubmissionTable } = await vite.ssrLoadModule('/src/features/conferences/ConferenceSubmissions.tsx'));
});

after(async () => {
  await vite?.close();
});

test('shows a clear empty state for an owned conference without submissions', () => {
  const html = renderToStaticMarkup(createElement(SubmissionTable, { submissions: [], conferenceId: 'conference', onSaved: assert.fail }));
  assert.match(html, /No submissions yet/);
  assert.doesNotMatch(html, /<table/);
});

test('shows the title, submitting author and status for each submission', () => {
  const html = renderToStaticMarkup(createElement(SubmissionTable, {
    conferenceId: 'conference',
    onSaved: assert.fail,
    submissions: [
      { id: '1', paperTitle: 'First paper', authorName: 'Ada Author', status: 'pending' },
      { id: '2', paperTitle: 'Second paper', authorName: 'Alex Author', status: 'under_review' },
    ],
  }));
  assert.match(html, /<th[^>]*>Paper title<\/th>/);
  assert.match(html, /<th[^>]*>Author<\/th>/);
  assert.match(html, /<th[^>]*>Status<\/th>/);
  assert.match(html, /First paper.*Ada Author.*Pending/);
  assert.match(html, /Second paper.*Alex Author.*Under review/);
});
