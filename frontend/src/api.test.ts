import { beforeEach, describe, expect, it, vi } from 'vitest';

const { keycloak } = vi.hoisted(() => ({
  keycloak: {
    authenticated: true,
    token: 'token-1',
    updateToken: vi.fn(),
    login: vi.fn(),
  },
}));

vi.mock('./auth', () => ({ keycloak }));

import { apiFetch } from './api';

function okResponse(): Response {
  return { ok: true, status: 200, json: async () => ({}) } as Response;
}

function headersOf(call: number): Headers {
  const init = vi.mocked(fetch).mock.calls[call][1];
  return new Headers(init?.headers);
}

beforeEach(() => {
  keycloak.authenticated = true;
  keycloak.token = 'token-1';
  keycloak.updateToken.mockResolvedValue(true);
  vi.stubGlobal('fetch', vi.fn(async () => okResponse()));
});

describe('apiFetch', () => {
  it('refreshes the token and sends it as a bearer header, never in the URL', async () => {
    await apiFetch('/api/papers');

    expect(keycloak.updateToken).toHaveBeenCalledWith(30);
    expect(vi.mocked(fetch).mock.calls[0][0]).toBe('/api/papers');
    expect(headersOf(0).get('Authorization')).toBe('Bearer token-1');
  });

  it('sends no credentials when the user is logged out', async () => {
    keycloak.authenticated = false;

    await apiFetch('/api/papers');

    expect(keycloak.updateToken).not.toHaveBeenCalled();
    expect(headersOf(0).has('Authorization')).toBe(false);
  });

  it('returns the user to login when the token cannot be refreshed', async () => {
    keycloak.updateToken.mockRejectedValueOnce(new Error('expired'));

    await apiFetch('/api/papers');

    expect(keycloak.login).toHaveBeenCalledOnce();
  });
});
