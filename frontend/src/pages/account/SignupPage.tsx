import { Link, useLocation } from 'react-router';
import longhair from '../../assets/pets/longhair.webp';
import tabby from '../../assets/pets/tabby.webp';
import { Field, FormError } from '../../components/Field';
import { useAuth } from '../../lib/auth';
import { useSubmit } from '../../lib/useSubmit';
import { AccountPage } from './AccountPage';

export function SignupPage() {
  const { register } = useAuth();
  const { state } = useLocation();
  const { onSubmit, sending, error } = useSubmit(({ username = '', email = '', password = '' }) => (
    register({ username, email, password })
  ));

  // the login asks for the email , so that's what the password managers should save
  return (
    <AccountPage title="Nice to meet you" color="pink" pets={[longhair, tabby]}>
      <form onSubmit={onSubmit}>
        <FormError error={error} />
        <Field label="Username" name="username" autoComplete="nickname" maxLength={150} required error={error} />
        <Field label="Email" name="email" type="email" autoComplete="username" maxLength={254} hint="We’ll send you a link to confirm it." required error={error} />
        <Field label="Password" name="password" type="password" autoComplete="new-password" hint="At least 8 characters, and not only numbers." required error={error} />
        <button className="button" type="submit" disabled={sending}>Create account</button>
      </form>
      <p>Already have one? <Link to="/login" state={state}>Log in</Link></p>
    </AccountPage>
  );
}
