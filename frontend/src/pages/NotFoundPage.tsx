import { Link } from 'react-router';
import tabby from '../assets/pets/tabby.webp';
import styles from './NotFoundPage.module.css';

export function NotFoundPage() {
  return (
    <section className={`mint ${styles.page}`}>
      <title>Page not found | Elkroup</title>
      <div className={`container ${styles.text}`}>
        <h1>There’s nothing here</h1>
        <p>He looked everywhere. The page was moved, or it isn’t ready yet.</p>
        <Link className="button dark" to="/">Go to the home page</Link>
      </div>
      <img className={styles.pet} src={tabby} alt="" width={604} height={509} />
    </section>
  );
}
