import { Link, useLocation } from 'react-router';
import labrador from '../../assets/pets/labrador.webp';
import longhair from '../../assets/pets/longhair.webp';
import { Field, FormError } from '../../components/Field';
import { ApiError } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useSubmit } from '../../lib/useSubmit';
import { AccountPage } from './AccountPage';

export function LoginPage() {
  const { login } = useAuth();
  const { state } = useLocation();
  const { onSubmit, sending, error } = useSubmit(async ({ email = '', password = '' }) => {
    try {
      await login(email, password);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        throw new ApiError(401, 'That email and password don’t match. Check them and try again.');
      }
      throw caught;
    }
  });

  return (
    <AccountPage title="Welcome back" color="sun" pets={[labrador, longhair]}>
      <form onSubmit={onSubmit}>
        <FormError error={error} />
        <Field label="Email" name="email" type="email" autoComplete="username" required error={error} />
        <Field label="Password" name="password" type="password" autoComplete="current-password" required error={error} />
        <button className="button" type="submit" disabled={sending}>Log in</button>
      </form>
      <p><Link to="/forgot-password">Forgot your password?</Link></p>
      <p>New here? <Link to="/signup" state={state}>Create an account</Link></p>
    </AccountPage>
  );
}
