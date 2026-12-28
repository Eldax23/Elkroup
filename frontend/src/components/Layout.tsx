import { useEffect } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigationType } from 'react-router';
import styles from './Layout.module.css';

export function Layout() {
  const { pathname } = useLocation();
  const navigationType = useNavigationType();

  // a new page starts from the top , but going back returns to where the user was
  useEffect(() => {
    // not returned , because some browsers return a promise and react would treat it as the cleanup
    if (navigationType !== 'POP') window.scrollTo(0, 0);
  }, [pathname, navigationType]);

  return (
    <>
      <a className={styles.skip} href="#content">Skip to the content</a>
      <header className="sun">
        <div className={`container ${styles.bar}`}>
          <Link className={styles.logo} to="/">Elkroup</Link>
          <nav className={styles.nav} aria-label="Main">
            <NavLink to="/sitters">Find a sitter</NavLink>
          </nav>
          <Link className={`button dark ${styles.login}`} to="/login">Log in</Link>
        </div>
      </header>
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
