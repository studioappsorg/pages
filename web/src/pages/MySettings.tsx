/** My settings (0.38): how you sign in, and how Pages looks to you. On Pages' own install only:
 * behind StudioHub both are the hub's. */

import { PageHeader, Tabs } from '@studioapps/ui';
import { useSession } from '../session';
import { Appearance } from './Appearance';
import { SignInSettings } from './SignIn';

export function MySettings({ address }: { address: string }) {
  const { user } = useSession();
  return (
    <>
      <PageHeader title="My settings" intro={user.email} />
      <Tabs label="My settings" address={address} tabs={[
        ['/me/sign-in', 'Sign-in', () => <SignInSettings />],
        ['/me/appearance', 'Appearance', () => <Appearance />],
      ]} />
    </>
  );
}
