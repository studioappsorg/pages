import { render } from 'preact';
import { configureUi, startFit } from '@studioapps/ui';
import { App } from './app';
import { navigate } from './router';
import { SessionGate } from './session';
import { startTheme } from './theme';
import { BASE } from './studio';

configureUi({ navigate, prefsPrefix: 'ps_ui_', basePath: BASE });

startTheme();
// Scaled to the window, like AstrologyStudio's Fit to screen.
startFit();
render(<SessionGate><App /></SessionGate>, document.getElementById('app')!);
