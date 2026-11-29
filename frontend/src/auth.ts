import Keycloak from 'keycloak-js';

export const keycloak = new Keycloak({
  url: 'http://localhost:8080',
  realm: 'cmt',
  clientId: 'frontend',
});

// Initialize before rendering; keep the UI available if Keycloak is unreachable.
export async function initAuth(): Promise<void> {
  try {
    await keycloak.init({
      onLoad: 'check-sso',
      pkceMethod: 'S256',
      responseMode: 'query',
      checkLoginIframe: false,
    });
  } catch (error) {
    console.error('Keycloak could not be initialised; continuing without login.', error);
  }
}
