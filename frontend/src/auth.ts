import Keycloak from 'keycloak-js';

export const keycloak = new Keycloak({
  url: 'http://localhost:8080',
  realm: 'cmt',
  clientId: 'frontend',
});

// Runs once, before React starts. Never throws: the app must stay usable
// even if Keycloak is down.
export async function initAuth(): Promise<void> {
  try {
    await keycloak.init({
      onLoad: 'check-sso',
      pkceMethod: 'S256',
      responseMode: 'query',
      checkLoginIframe: false,
    });
  } catch (error) {
    console.error('Keycloak could not be initialised; continuing without login.', error); // Need to consider what to do in this case!!
  }
}