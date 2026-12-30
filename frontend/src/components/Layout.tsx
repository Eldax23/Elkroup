import { Link, NavLink, Outlet, useNavigate } from 'react-router';
import { useAuth } from '../lib/auth';
import styles from './Layout.module.css';

export function Layout() {
  const { status, user, logout } = useAuth();
  const navigate = useNavigate();

  function leave() {
    // it logs out here right away , and tells the backend after that
    void logout();
    navigate('/login');
  }

  return (
    <>
      <a className={styles.skip} href="#content">Skip to the content</a>
      <header className="sun">
        <div className={`container ${styles.bar}`}>
          <Link className={styles.logo} to="/">Elkroup</Link>
          <nav className={styles.nav} aria-label="Main">
            <NavLink to="/sitters">Find a sitter</NavLink>
          </nav>
          {user && <span className={styles.user}>{user.username}</span>}
          {/* nothing while loading , so it doesn't jump from one to the other */}
          {status === 'out' && <Link className={`button dark ${styles.login}`} to="/login">Log in</Link>}
          {(status === 'in' || status === 'error') && (
            <button className={`button dark ${styles.login}`} type="button" onClick={leave}>Log out</button>
          )}
        </div>
      </header>
      {user && !user.email_verified && (
        <p className={`pink ${styles.notice}`}>
          Your email isn’t confirmed yet. <Link to="/check-email">Confirm it</Link>
        </p>
      )}
      <main id="content" tabIndex={-1}>
        <Outlet />
      </main>
      <footer className={styles.footer}>
        <div className={`container ${styles.footerRow}`}>
          <span className={styles.logo}>Elkroup</span>
          <span>Pet sitting in Egypt. Your address is never shown on the site.</span>
        </div>
      </footer>
    </>
  );
}
