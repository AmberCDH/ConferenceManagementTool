import { keycloak } from './auth';

// Add the current Keycloak bearer token to authenticated API requests.
export async function apiFetch(input: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  if (keycloak.authenticated) {
    try {
      await keycloak.updateToken(30); // refresh if it expires within 30 seconds
    } catch {
      await keycloak.login(); // Restart the login flow if token refresh fails.
    }
    headers.set('Authorization', `Bearer ${keycloak.token}`);
  }
  return fetch(input, { ...init, headers });
}

export async function getReadiness(): Promise<boolean> {
  const response = await fetch('/api/ready', {
    signal: AbortSignal.timeout(5000),
    headers: { Accept: 'application/json' },
  });

  if (!response.ok) return false;
  const data: unknown = await response.json();
  return typeof data === 'object' && data !== null
    && 'status' in data && data.status === 'ok';
}
