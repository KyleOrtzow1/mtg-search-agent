import '@fontsource-variable/ibm-plex-sans';
import '@fontsource/ibm-plex-mono/latin-400.css';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { takeGoogleReturn } from './auth/googleRedirect';
import { assertProductionEnv } from './config/env';
import './index.css';

assertProductionEnv();

const rootElement = document.getElementById('root');
if (!rootElement) throw new Error('Root element not found');

const googleReturn = takeGoogleReturn();

createRoot(rootElement).render(
	<StrictMode>
		<App googleReturn={googleReturn} />
	</StrictMode>
);
