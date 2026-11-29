import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const { keycloak } = vi.hoisted(() => ({
  keycloak: {
    authenticated: true,
    token: 'token-1',
    updateToken: vi.fn(),
    login: vi.fn(),
  },
}));

vi.mock('../../auth', () => ({ keycloak }));

import SubmissionPage from './SubmissionPage';

declare global {
  interface Window {
    __xss?: number;
  }
}

const PDF_REFERENCE = `${'a'.repeat(32)}.pdf`;

// The "<" is written as \u003c so IDE HTML inspections do not parse these XSS
// payloads as markup (missing alt, unresolvable src, script-URL links, ...).
// The runtime strings are unchanged and stay hostile.
const HOSTILE_METADATA = {
  title: '\u003cimg src=x onerror="window.__xss=1">',
  authors: '\u003csvg onload="window.__xss=2">\u003c/svg>',
  abstract: '\u003cscript>window.__xss=3\u003c/script>',
  summary: '\u003ciframe src="javascript:window.__xss=4">\u003c/iframe>',
  conclusion: '\u003ca href="javascript:window.__xss=5">click\u003c/a>',
};

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as Response;
}

function startSubmission(container: HTMLElement) {
  const input = container.querySelector('input[type="file"]') as HTMLInputElement;
  const file = new File(['%PDF-1.7'], 'paper.pdf', { type: 'application/pdf' });
  fireEvent.change(input, { target: { files: [file] } });
  fireEvent.click(screen.getByRole('button', { name: /next/i }));
}

function expectNoInjectedMarkup(container: HTMLElement) {
  expect(container.querySelector('img, iframe, object, embed, script')).toBeNull();
  expect(container.querySelector('svg[onload]')).toBeNull();
  expect(container.querySelector('a[href^="javascript:"]')).toBeNull();
  expect(window.__xss).toBeUndefined();
}

beforeEach(() => {
  delete window.__xss;
  keycloak.authenticated = true;
  keycloak.token = 'token-1';
  keycloak.updateToken.mockResolvedValue(true);
});

describe('SubmissionPage security', () => {
  it('shows extracted metadata as editable field values and authenticates every API call', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
      const url = String(input);
      if (url === '/api/papers/pdf') return jsonResponse({ pdf: PDF_REFERENCE }, 201);
      if (url === '/api/papers/extract-metadata') return jsonResponse(HOSTILE_METADATA);
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);

    const { container } = render(<SubmissionPage conferenceId="conference-1" />);
    startSubmission(container);
    await screen.findByRole('heading', { name: /review extracted information/i });

    expect(screen.getByLabelText(/^title/i)).toHaveValue(HOSTILE_METADATA.title);
    expect(screen.getByLabelText(/^author/i)).toHaveValue(HOSTILE_METADATA.authors);
    expect(screen.getByLabelText(/^abstract/i)).toHaveValue(HOSTILE_METADATA.abstract);
    expect(screen.getByLabelText(/^summary/i)).toHaveValue(HOSTILE_METADATA.summary);
    expect(screen.getByLabelText(/^conclusion/i)).toHaveValue(HOSTILE_METADATA.conclusion);
    expectNoInjectedMarkup(container);

    for (const [, init] of fetchMock.mock.calls) {
      expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer token-1');
    }
  });

  it('blocks submission until the author list is filled in', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
      const url = String(input);
      if (url === '/api/papers/pdf') return jsonResponse({ pdf: PDF_REFERENCE }, 201);
      if (url === '/api/papers/extract-metadata') {
        return jsonResponse({ title: 'Paper', authors: null, abstract: 'Abstract', summary: null, conclusion: null });
      }
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);

    const { container } = render(<SubmissionPage conferenceId="conference-1" />);
    startSubmission(container);
    await screen.findByRole('heading', { name: /review extracted information/i });

    const authors = screen.getByLabelText(/^author/i);
    expect(authors).toBeRequired();
    fireEvent.click(screen.getByRole('button', { name: /submit paper/i }));

    expect(await screen.findByText('At least one author is required.')).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => String(url) === '/api/papers')).toBe(false);
  });

  it('submits the fields edited on the review screen', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
      const url = String(input);
      if (url === '/api/papers/pdf') return jsonResponse({ pdf: PDF_REFERENCE }, 201);
      if (url === '/api/papers/extract-metadata') {
        return jsonResponse({ title: 'Old title', authors: 'Jane Doe', abstract: 'Old abstract', summary: null, conclusion: null });
      }
      if (url === '/api/papers') {
        return jsonResponse({ id: 'p-1', title: 'New title', createdAt: '2026-01-01T00:00:00Z', updatedAt: '2026-01-01T00:00:00Z' }, 201);
      }
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);

    const { container } = render(<SubmissionPage conferenceId="conference-1" />);
    startSubmission(container);
    await screen.findByRole('heading', { name: /review extracted information/i });

    fireEvent.change(screen.getByLabelText(/^title/i), { target: { value: 'New title' } });
    fireEvent.change(screen.getByLabelText(/^abstract/i), { target: { value: 'New abstract' } });
    fireEvent.click(screen.getByRole('button', { name: /submit paper/i }));

    await screen.findByRole('heading', { name: /paper submitted successfully/i });
    const submission = fetchMock.mock.calls.find(([url]) => String(url) === '/api/papers');
    expect(JSON.parse(String(submission?.[1]?.body))).toMatchObject({
      pdf: PDF_REFERENCE,
      conferenceId: 'conference-1',
      title: 'New title',
      abstract: 'New abstract',
      summary: null,
      conclusion: null,
      authors: 'Jane Doe',
    });
  });

  it('renders a server error as text instead of HTML', async () => {
    const hostileError = '\u003cimg src=x onerror="window.__xss=1">';
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse({ error: hostileError }, 400)));

    const { container } = render(<SubmissionPage conferenceId="conference-1" />);
    startSubmission(container);

    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain(hostileError);
    expectNoInjectedMarkup(container);
  });

  it('allows manual entry on the review form when AI metadata extraction times out with 503', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
      const url = String(input);
      if (url === '/api/papers/pdf') return jsonResponse({ pdf: PDF_REFERENCE }, 201);
      if (url === '/api/papers/extract-metadata') {
        return jsonResponse({ error: 'AI metadata extraction timed out' }, 503);
      }
      if (url === '/api/papers') {
        return jsonResponse({ id: 'p-2', title: 'Manual title', createdAt: '2026-01-01T00:00:00Z', updatedAt: '2026-01-01T00:00:00Z' }, 201);
      }
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);

    const { container } = render(<SubmissionPage conferenceId="conference-1" />);
    startSubmission(container);
    await screen.findByRole('heading', { name: /review extracted information/i });

    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('AI metadata extraction timed out');
    expect(alert.textContent).toContain('fill in the paper details manually');

    fireEvent.change(screen.getByLabelText(/^title/i), { target: { value: 'Manual title' } });
    fireEvent.change(screen.getByLabelText(/^author/i), { target: { value: 'Jane Doe' } });
    fireEvent.change(screen.getByLabelText(/^abstract/i), { target: { value: 'Manual abstract' } });
    fireEvent.click(screen.getByRole('button', { name: /submit paper/i }));

    await screen.findByRole('heading', { name: /paper submitted successfully/i });
  });
});

