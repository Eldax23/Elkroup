import { useState } from 'react';
import { Link, Navigate } from 'react-router';
import labrador from '../../assets/pets/labrador.webp';
import tabby from '../../assets/pets/tabby.webp';
import { FormError } from '../../components/Field';
import { api, ApiError } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useSubmit } from '../../lib/useSubmit';
import { AccountPage } from './AccountPage';

export function CheckEmailPage() {
  const { user, reload } = useAuth();
  const [sent, setSent] = useState(false);
  const { onSubmit, sending, error } = useSubmit(async () => {
    setSent(false);
    try {
      await api('/auth/verify-email/resend/', { method: 'POST' });
      setSent(true);
    } catch (caught) {
      // he opened the link on another device , so the account here is old
      if (caught instanceof ApiError && caught.status === 400) await reload();
      else throw caught;
    }
  });

  if (user?.email_verified) return <Navigate to="/" replace />;
  return (
    <AccountPage title="Check your email" color="mint" pets={[labrador, tabby]}>
      <p>We sent a link to <strong>{user?.email}</strong>. Open it to confirm that the email is yours.</p>
      <p>You need it before you can ask a sitter or look after pets. If you can’t find it, look in the spam folder.</p>
      <form onSubmit={onSubmit}>
        <FormError error={error} />
        <p role="status">{sent && 'We sent you a new link.'}</p>
        <button className="button dark" type="submit" disabled={sending}>Send it again</button>
      </form>
      <p><Link to="/">Do it later</Link></p>
    </AccountPage>
  );
}
