import { Navigate, Outlet, useLocation } from 'react-router';
import { useAuth } from '../lib/auth';
import styles from './access.module.css';

// pages that need an account , the login returns to them
export function MembersOnly() {
  const { status, reload } = useAuth();
  const location = useLocation();
  if (status === 'out') return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  if (status === 'loading') return <p className={styles.message} role="status">One moment…</p>;
  if (status === 'error') {
    return (
      <div className={styles.message} role="alert">
        <p>We couldn’t load your account.</p>
        <button className="button dark" type="button" onClick={reload}>Try again</button>
      </div>
    );
  }
  return <Outlet />;
}

// the login and sign up pages , for someone who already has a session they only send him forward
export function GuestsOnly({ to }: { to: string }) {
  const { status } = useAuth();
  const { state } = useLocation();
  if (status !== 'out') return <Navigate to={state?.from ?? to} replace />;
  return <Outlet />;
}
