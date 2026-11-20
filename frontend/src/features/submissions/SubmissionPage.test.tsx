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

const HOSTILE_METADATA = {
  title: '<img src=x onerror="window.__xss=1">',
  authors: '<svg onload="window.__xss=2"></svg>',
  abstract: '<script>window.__xss=3</script>',
  summary: '<iframe src="javascript:window.__xss=4"></iframe>',
  conclusion: '<a href="javascript:window.__xss=5">click</a>',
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
  it('renders extracted metadata as text and authenticates every API call', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
      const url = String(input);
      if (url === '/api/papers/pdf') return jsonResponse({ pdf: PDF_REFERENCE }, 201);
      if (url === '/api/papers/extract-metadata') return jsonResponse(HOSTILE_METADATA);
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);

    const { container } = render(<SubmissionPage />);
    startSubmission(container);
    await screen.findByRole('heading', { name: /review extracted information/i });

    expect(container.textContent).toContain(HOSTILE_METADATA.title);
    expect(container.textContent).toContain(HOSTILE_METADATA.abstract);
    expectNoInjectedMarkup(container);

    for (const [, init] of fetchMock.mock.calls) {
      expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer token-1');
    }
  });

  it('renders a server error as text instead of HTML', async () => {
    const hostileError = '<img src=x onerror="window.__xss=1">';
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse({ error: hostileError }, 400)));

    const { container } = render(<SubmissionPage />);
    startSubmission(container);

    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain(hostileError);
    expectNoInjectedMarkup(container);
  });
});
