import type { ReactNode } from 'react';
import { Link } from 'react-router';
import styles from './AccountPage.module.css';

type Props = {
  title: string;
  color: 'sun' | 'pink' | 'mint' | 'sky';
  // the photos are cut at their right side , the first one is flipped to fit the left of the page
  pets: [string, string];
  children: ReactNode;
};

// a white card between two pets , for everything about getting into the account
export function AccountPage({ title, color, pets, children }: Props) {
  return (
    <main id="content" className={`${color} ${styles.page}`}>
      <title>{`${title} | Elkroup`}</title>
      <img className={styles.left} src={pets[0]} alt="" />
      <img className={styles.right} src={pets[1]} alt="" />
      <div className={styles.card}>
        <Link className={styles.logo} to="/">Elkroup</Link>
        <h1>{title}</h1>
        {children}
      </div>
    </main>
  );
}
