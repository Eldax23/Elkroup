import { useEffect, useId, useRef, useState, type InputHTMLAttributes } from 'react';
import type { ApiError } from '../lib/api';
import styles from './Field.module.css';

type Props = InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  name: string;
  hint?: string;
  error: ApiError | null;
};

// an input with its label , hint and what the backend said about it
export function Field({ label, name, hint, error, type, ...rest }: Props) {
  const id = useId();
  const [shown, setShown] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  // hidden again when the form is sent , because browsers can remember what is written in a normal input
  useEffect(() => {
    const form = input.current?.form;
    const hide = () => setShown(false);
    form?.addEventListener('submit', hide);
    return () => form?.removeEventListener('submit', hide);
  }, []);

  const errors = error?.fields[name];
  const described = [hint && `${id}-hint`, errors && `${id}-error`].filter(Boolean).join(' ');
  const props = { id, name, 'aria-invalid': errors ? true : undefined, 'aria-describedby': described || undefined, ...rest };
  return (
    <div>
      <label htmlFor={id}>{label}</label>
      {type === 'password' ? (
        <div className={styles.password}>
          <input ref={input} {...props} type={shown ? 'text' : 'password'} autoCapitalize="none" autoCorrect="off" spellCheck={false} />
          <button className={styles.eye} type="button" aria-label="Show password" aria-pressed={shown} onClick={() => setShown(!shown)}>
            <Eye crossed={shown} />
          </button>
        </div>
      ) : <input {...props} type={type} />}
      {hint && <p id={`${id}-hint`} className={styles.hint}>{hint}</p>}
      {errors && <p id={`${id}-error`} className={styles.error}>{errors.join(' ')}</p>}
    </div>
  );
}

function Eye({ crossed }: { crossed: boolean }) {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M2 12c2.5-4.5 6-7 10-7s7.5 2.5 10 7c-2.5 4.5-6 7-10 7s-7.5-2.5-10-7z" />
      <circle cx="12" cy="12" r="3" />
      {crossed && <path d="M4 20 20 4" />}
    </svg>
  );
}

// the errors that aren't about one field
export function FormError({ error }: { error: ApiError | null }) {
  return <div role="alert">{error?.message && <p className={styles.formError}>{error.message}</p>}</div>;
}
