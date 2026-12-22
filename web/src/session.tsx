/**
 * Who's signed in. On start-up the app asks the server; until there's a session it shows
 * Setup (a brand-new install) or Login instead of the app.
 */

import { createContext, type ComponentChildren } from 'preact';
import { useContext, useEffect, useState } from 'preact/hooks';
import { api, setCsrf, signedOut, type SessionInfo, type User } from './api';
import { startLook } from './look';
import { linkPage, LinkPage, SignIn } from './pages/SignIn';
import { Setup } from './pages/Setup';
import { appPath, HUB } from './studio';

interface SessionValue {
  user: User;
  signOut: () => Promise<void>;
}

const SessionContext = createContext<SessionValue | null>(null);

export function useSession(): SessionValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error('useSession() used outside a signed-in screen');
  return value;
}

type State = { kind: 'loading' } | { kind: 'setup' } | { kind: 'login' } | { kind: 'link'; purpose: 'invite' | 'reset' } | { kind: 'in'; user: User };

export function SessionGate({ children }: { children: ComponentChildren }) {
  const [state, setState] = useState<State>({ kind: 'loading' });

  const signedIn = (info: SessionInfo) => {
    setCsrf(info.csrf);
    setState({ kind: 'in', user: info.user });
    if (!HUB) startLook(); // each person's own colours, kept for them on the server
  };

  useEffect(() => {
    // A link by email (an invitation, a forgotten password) is for whoever has it, signed in or not.
    const purpose = HUB ? null : linkPage(appPath(location.pathname));
    if (purpose) return setState({ kind: 'link', purpose });
    api.me().then(signedIn, async () => {
      try {
        const status = await api.authStatus();
        setState({ kind: status.needs_setup ? 'setup' : 'login' });
      } catch {
        setState({ kind: 'login' });
      }
    });
    const onSignedOut = () => setState({ kind: 'login' });
    signedOut.addEventListener('signed-out', onSignedOut);
    return () => signedOut.removeEventListener('signed-out', onSignedOut);
  }, []);

  if (state.kind === 'loading') return null;
  if (state.kind === 'setup') return <Setup onDone={signedIn} />;
  if (state.kind === 'link') return <LinkPage purpose={state.purpose} onDone={signedIn} />;
  if (state.kind === 'login') return <SignIn onDone={signedIn} />;
  const signOut = async () => {
    try {
      await api.logout();
    } finally {
      setCsrf('');
      setState({ kind: 'login' });
    }
  };
  return <SessionContext.Provider value={{ user: state.user, signOut }}>{children}</SessionContext.Provider>;
}
