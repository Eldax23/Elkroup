import { useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import labrador from '../../assets/pets/labrador.webp';
import tabby from '../../assets/pets/tabby.webp';
import { FormError } from '../../components/Field';
import { api, ApiError } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useSubmit } from '../../lib/useSubmit';
import { AccountPage } from './AccountPage';

// opened from the link in the email , maybe on a device without a session
export function VerifyEmailPage() {
  const { reload } = useAuth();
  const [params] = useSearchParams();
  const [result, setResult] = useState<'waiting' | 'done' | 'invalid'>('waiting');
  const { onSubmit, sending, error } = useSubmit(async () => {
    try {
      await api('/auth/verify-email/', {
        method: 'POST', body: { uid: params.get('uid') ?? '', token: params.get('token') ?? '' }, anonymous: true,
      });
      setResult('done');
      await reload();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 400) setResult('invalid');
      else throw caught;
    }
  });

  if (result === 'done') {
    return (
      <AccountPage title="That’s confirmed" color="mint" pets={[labrador, tabby]}>
        <p role="status">Your email is confirmed. Everything on Elkroup is open to you now.</p>
        <Link className="button" to="/">Go to the home page</Link>
      </AccountPage>
    );
  }
  if (result === 'invalid') {
    return (
      <AccountPage title="This link doesn’t work" color="mint" pets={[labrador, tabby]}>
        <p role="alert">It’s old, or it was already used. If your email isn’t confirmed yet, ask for a new link.</p>
        <Link className="button" to="/check-email">Get a new link</Link>
      </AccountPage>
    );
  }
  // some email apps open the links by themselves to check them , so it waits for the button
  return (
    <AccountPage title="Is this your email?" color="mint" pets={[labrador, tabby]}>
      <p>Press the button to finish confirming it.</p>
      <form onSubmit={onSubmit}>
        <FormError error={error} />
        <button className="button" type="submit" disabled={sending}>Yes, confirm it</button>
      </form>
    </AccountPage>
  );
}
