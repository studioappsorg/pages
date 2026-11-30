import { render } from 'preact';
import { App } from './app';
import { SessionGate } from './session';
import { startTheme } from './theme';

startTheme();
render(<SessionGate><App /></SessionGate>, document.getElementById('app')!);
