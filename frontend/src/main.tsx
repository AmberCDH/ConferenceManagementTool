import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { initAuth } from './auth';
import './styles.css';

// Activate Keycloak before React so the app 
// already knows whether the user is logged 
// in on first render
initAuth().then(() => {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
});