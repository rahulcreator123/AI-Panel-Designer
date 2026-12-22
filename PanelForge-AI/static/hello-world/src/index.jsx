import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';

const appRoot = document.getElementById('root');
if (!appRoot) throw new Error('PanelForge AI could not find its app root.');

createRoot(appRoot).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
