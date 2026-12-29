import { useId, type InputHTMLAttributes } from 'react';
import type { ApiError } from '../lib/api';
import styles from './Field.module.css';

type Props = InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  name: string;
  hint?: string;
  error: ApiError | null;
};

// an input with its label , hint and what the backend said about it
export function Field({ label, name, hint, error, ...input }: Props) {
  const id = useId();
  const errors = error?.fields[name];
  const described = [hint && `${id}-hint`, errors && `${id}-error`].filter(Boolean).join(' ');
  return (
    <div>
      <label htmlFor={id}>{label}</label>
      <input id={id} name={name} aria-invalid={errors ? true : undefined} aria-describedby={described || undefined} {...input} />
      {hint && <p id={`${id}-hint`} className={styles.hint}>{hint}</p>}
      {errors && <p id={`${id}-error`} className={styles.error}>{errors.join(' ')}</p>}
    </div>
  );
}

// the errors that aren't about one field
export function FormError({ error }: { error: ApiError | null }) {
  return <div role="alert">{error?.message && <p className={styles.formError}>{error.message}</p>}</div>;
}
