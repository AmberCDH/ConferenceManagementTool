import { useEffect, useState } from 'react';
import { apiFetch } from '../../api';
import { keycloak } from '../../auth';

// Temporary test component: asks the backend who the logged-in user is.
export default function WhoAmI() {
  const [text, setText] = useState('');

  useEffect(() => {
    if (!keycloak.authenticated) return;
    apiFetch('/api/me')
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error(String(response.status)))))
      .then((me) => setText(`Backend recognises you as ${me.username}`))
      .catch((error) => setText(`Backend check failed (${error.message})`));
  }, []);

  return keycloak.authenticated ? <p role="status">{text}</p> : null;
}