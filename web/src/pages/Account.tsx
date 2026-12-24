/** Account (0.38; from the menu under your name since 0.39): how you sign in. On Pages' own install only:
 * behind StudioHub it's the hub's. */

import { PageHeader } from '@studioapps/ui';
import { useSession } from '../session';
import { SignInSettings } from './SignIn';

export function Account() {
  const { user } = useSession();
  return (
    <>
      <PageHeader title="Account" intro={user.email} />
      <SignInSettings />
    </>
  );
}
