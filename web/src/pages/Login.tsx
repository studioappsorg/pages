import { useState } from 'preact/hooks';
import { api, type SessionInfo } from '../api';
import { BrandMark } from '../nav';
import { Button, Field, Notice, useSubmit } from '../ui';

export function Login({ onDone }: { onDone: (session: SessionInfo) => void }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const { busy, error, onSubmit } = useSubmit(async () => onDone(await api.login(email, password)));
  return (
    <main class="auth">
      <form class="card auth__card" onSubmit={onSubmit}>
        <BrandMark />
        <h1>Log in</h1>
        {error && <Notice tone="error">{error}</Notice>}
        <Field label="Email" type="email" value={email} onValue={setEmail} autoComplete="username" required />
        <Field label="Password" type="password" value={password} onValue={setPassword}
               autoComplete="current-password" required />
        <Button type="submit" variant="primary" busy={busy}>Log in</Button>
      </form>
    </main>
  );
}
