import { render } from 'preact';
import { configureUi } from '@studioapps/ui';
import { App } from './app';
import { navigate } from './router';
import { SessionGate } from './session';
import { startTheme } from './theme';
import { BASE } from './studio';

configureUi({ navigate, prefsPrefix: 'ps_ui_', basePath: BASE });

startTheme();
render(<SessionGate><App /></SessionGate>, document.getElementById('app')!);
