import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import { createElement, act } from 'react';
import { createRoot } from 'react-dom/client';
import { JSDOM } from 'jsdom';
import { createServer } from 'vite';

let vite, ConferenceSubmissions, dom;
before(async () => {
  dom = new JSDOM('<!doctype html><html><body></body></html>');
  globalThis.window = dom.window;
  globalThis.document = dom.window.document;
  globalThis.IS_REACT_ACT_ENVIRONMENT = true;
  vite = await createServer({ configFile: false, optimizeDeps: { noDiscovery: true },
    server: { middlewareMode: true, ws: false } });
  ({ default: ConferenceSubmissions } = await vite.ssrLoadModule('/src/features/conferences/ConferenceSubmissions.tsx'));
});
after(async () => { await vite?.close(); dom?.window.close(); });

async function mount(status = 'pending', recordedPaper) {
  const container = document.createElement('div');
  document.body.append(container);
  const root = createRoot(container);
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (url, options) => {
    if (url !== '/api/conferences/conference/submissions') return originalFetch(url, options);
    return Response.json({
      conference: { id: 'conference', name: 'Conference' },
      submissions: [
        { id: 'submission', paperTitle: 'Paper', paperVersion: 'v2', recordedPaper, authorName: 'Author', status },
        { id: 'other', paperTitle: 'Other paper', paperVersion: 'other-version', authorName: 'Other author', status: 'pending' },
      ],
    });
  };
  try {
    await act(async () => root.render(createElement(ConferenceSubmissions, { conferenceId: 'conference' })));
  } finally {
    globalThis.fetch = originalFetch;
  }
  return { container, close: async () => { await act(async () => root.unmount()); container.remove(); } };
}
async function submit(container) {
  await act(async () => {
    const select = container.querySelector('select');
    select.value = 'rejected';
    select.dispatchEvent(new window.Event('change', { bubbles: true }));
  });
  await act(async () => container.querySelector('form').dispatchEvent(
    new window.Event('submit', { bubbles: true, cancelable: true })));
}

test('US-09 saves selected decision and confirms only after the server responds', async (t) => {
  let resolve, request;
  t.mock.method(globalThis, 'fetch', (url, options) => {
    request = { url, options };
    return new Promise(done => { resolve = done; });
  });
  const view = await mount();
  try {
    await submit(view.container);
    assert.equal(view.container.querySelector('button').disabled, true);
    assert.equal(view.container.querySelector('tbody tr').cells[2].textContent, 'Pending');
    assert.doesNotMatch(view.container.textContent, /Decision recorded/);
    assert.deepEqual(JSON.parse(request.options.body), { decision: 'rejected', paperVersion: 'v2' });
    assert.equal(request.options.method, 'PUT');
    await act(async () => resolve(new Response(JSON.stringify({ submission: { id: 'submission', status: 'rejected', recordedPaper: { title: 'Paper', version: 'v2' } } }), { status: 200 })));
    const rows = view.container.querySelectorAll('tbody tr');
    assert.equal(rows[0].cells[2].textContent, 'Rejected');
    assert.equal(rows[1].cells[2].textContent, 'Pending');
    assert.match(view.container.textContent, /Decision recorded. Not yet released to authors/);
  } finally { await view.close(); }
});

test('failed saves show a reference without success or a status change', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => new Response(JSON.stringify({ error: 'Internal detail', referenceId: 'ref-123' }), { status: 503 }));
  const view = await mount();
  try {
    await submit(view.container);
    assert.equal(view.container.querySelector('tbody tr').cells[2].textContent, 'Pending');
    assert.match(view.container.querySelector('[role="alert"]').textContent, /ref-123/);
    assert.doesNotMatch(view.container.textContent, /Decision recorded|Internal detail/);
    assert.equal(view.container.querySelector('button').disabled, false);
  } finally { await view.close(); }
});

test('a failed retry clears the previous success immediately and keeps the saved status', async (t) => {
  let calls = 0;
  let finishRetry;
  t.mock.method(globalThis, 'fetch', async () => {
    if (++calls === 1) return Response.json({ submission: { id: 'submission', status: 'rejected', recordedPaper: { title: 'Paper', version: 'v2' } } });
    return new Promise(resolve => { finishRetry = resolve; });
  });
  const view = await mount();
  try {
    await submit(view.container);
    assert.match(view.container.textContent, /Decision recorded/);

    await act(async () => view.container.querySelector('form').dispatchEvent(
      new window.Event('submit', { bubbles: true, cancelable: true }),
    ));
    assert.doesNotMatch(view.container.textContent, /Decision recorded/);
    assert.match(view.container.textContent, /Saving/);

    await act(async () => finishRetry(Response.json({ referenceId: 'ref-retry' }, { status: 503 })));
    assert.match(view.container.querySelector('[role="alert"]').textContent, /ref-retry/);
    assert.doesNotMatch(view.container.textContent, /Decision recorded/);
    assert.equal(view.container.querySelector('tbody tr').cells[2].textContent, 'Rejected');
  } finally { await view.close(); }
});

test('an expired login preserves the reference shown to the chair', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => Response.json(
    { error: 'Unauthorized', referenceId: 'ref-login' }, { status: 401 },
  ));
  const view = await mount();
  try {
    await submit(view.container);
    const alert = view.container.querySelector('[role="alert"]').textContent;
    assert.match(alert, /log in/i);
    assert.match(alert, /ref-login/);
  } finally { await view.close(); }
});

test('withdrawn submissions cannot be decided', async () => {
  const view = await mount('withdrawn');
  try {
    assert.equal(view.container.querySelector('button').disabled, true);
    assert.equal(view.container.querySelector('select').disabled, true);
  } finally { await view.close(); }
});

test('an existing decision is identified with its earlier paper version', async () => {
  const view = await mount('accepted', { title: 'Original paper', version: 'v1' });
  try {
    assert.match(view.container.querySelector('tbody tr').cells[2].textContent,
      /Accepted.*Recorded for an earlier version of Original paper/);
  } finally { await view.close(); }
});

test('legacy decisions indicate the reviewed version is unavailable', async () => {
  const view = await mount('accepted');
  try {
    assert.match(view.container.querySelector('tbody tr').cells[2].textContent,
      /Accepted.*Reviewed version unavailable/);
  } finally { await view.close(); }
});
