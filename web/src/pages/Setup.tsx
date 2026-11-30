import { useState } from 'preact/hooks';
import { api, type SessionInfo } from '../api';
import { BrandMark } from '../nav';
import { Button, Field, Notice, useSubmit } from '../ui';

/** The first screen of a new install: whoever fills this in becomes its owner. */
export function Setup({ onDone }: { onDone: (session: SessionInfo) => void }) {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const { busy, error, onSubmit } = useSubmit(async () => onDone(await api.setup(email, name, password)));
  return (
    <main class="auth">
      <form class="card auth__card" onSubmit={onSubmit}>
        <BrandMark />
        <h1>Welcome</h1>
        <p class="muted">Create the owner's login for this PublishStudio.</p>
        {error && <Notice tone="error">{error}</Notice>}
        <Field label="Your name" value={name} onValue={setName} autoComplete="name" />
        <Field label="Email" type="email" value={email} onValue={setEmail} autoComplete="username" required />
        <Field label="Password" type="password" value={password} onValue={setPassword}
               autoComplete="new-password" hint="At least 10 characters." required />
        <Button type="submit" variant="primary" busy={busy}>Create login</Button>
      </form>
    </main>
  );
}
