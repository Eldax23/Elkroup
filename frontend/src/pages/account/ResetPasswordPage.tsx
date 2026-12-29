import { useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import labrador from '../../assets/pets/labrador.webp';
import longhair from '../../assets/pets/longhair.webp';
import { Field, FormError } from '../../components/Field';
import { api, ApiError } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useSubmit } from '../../lib/useSubmit';
import { AccountPage } from './AccountPage';

export function ResetPasswordPage() {
  const { reload } = useAuth();
  const [params] = useSearchParams();
  const [result, setResult] = useState<'waiting' | 'done' | 'invalid'>('waiting');
  const { onSubmit, sending, error } = useSubmit(async ({ password = '' }) => {
    try {
      await api('/auth/password-reset/confirm/', {
        method: 'POST',
        body: { uid: params.get('uid') ?? '', token: params.get('token') ?? '', password },
        anonymous: true,
      });
    } catch (caught) {
      // the password has its own error , anything else is about the link
      if (!(caught instanceof ApiError) || caught.status !== 400 || caught.fields.password) throw caught;
      setResult('invalid');
      return;
    }
    // the backend ended all the sessions of this account , this finds out if the one here was one of them
    await reload();
    setResult('done');
  });

  if (result === 'done') {
    return (
      <AccountPage title="All set" color="sky" pets={[labrador, longhair]}>
        <p role="status">Your password is changed. Log in with the new one.</p>
        <Link className="button" to="/login">Log in</Link>
      </AccountPage>
    );
  }
  if (result === 'invalid') {
    return (
      <AccountPage title="This link doesn’t work" color="sky" pets={[labrador, longhair]}>
        <p role="alert">It’s old, or it was already used.</p>
        <Link className="button" to="/forgot-password">Get a new link</Link>
      </AccountPage>
    );
  }
  return (
    <AccountPage title="Choose a new password" color="sky" pets={[labrador, longhair]}>
      <p>You will be logged out from all your devices.</p>
      <form onSubmit={onSubmit}>
        <FormError error={error} />
        <Field label="New password" name="password" type="password" autoComplete="new-password" maxLength={128} hint="At least 8 characters, and not only numbers." required error={error} />
        <button className="button" type="submit" disabled={sending}>Save password</button>
      </form>
    </AccountPage>
  );
}
