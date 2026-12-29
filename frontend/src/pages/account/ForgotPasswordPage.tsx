import { useState } from 'react';
import { Link } from 'react-router';
import labrador from '../../assets/pets/labrador.webp';
import longhair from '../../assets/pets/longhair.webp';
import { Field, FormError } from '../../components/Field';
import { api } from '../../lib/api';
import { useSubmit } from '../../lib/useSubmit';
import { AccountPage } from './AccountPage';

export function ForgotPasswordPage() {
  const [sentTo, setSentTo] = useState<string | null>(null);
  const { onSubmit, sending, error } = useSubmit(async ({ email = '' }) => {
    await api('/auth/password-reset/', { method: 'POST', body: { email }, anonymous: true });
    setSentTo(email);
  });

  if (sentTo) {
    return (
      <AccountPage title="Check your email" color="sky" pets={[labrador, longhair]}>
        {/* the backend doesn't say if the email has an account , so this can't either */}
        <p role="status">If <strong>{sentTo}</strong> has an account, we sent it a link to choose a new password.</p>
        <Link className="button dark" to="/login">Back to log in</Link>
      </AccountPage>
    );
  }
  return (
    <AccountPage title="It happens" color="sky" pets={[labrador, longhair]}>
      <p>Tell us your email, and we’ll send you a link to choose a new password.</p>
      <form onSubmit={onSubmit}>
        <FormError error={error} />
        <Field label="Email" name="email" type="email" autoComplete="email" required error={error} />
        <button className="button" type="submit" disabled={sending}>Send me a link</button>
      </form>
      <p><Link to="/login">Back to log in</Link></p>
    </AccountPage>
  );
}
