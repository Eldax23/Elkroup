import { useState, type FormEvent } from 'react';
import { ApiError } from './api';

// runs a form , and keeps its errors until it's sent again
export function useSubmit(send: (values: Record<string, string>) => Promise<unknown>) {
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sending) return;
    const form = event.currentTarget;
    const values = Object.fromEntries([...new FormData(form)].map(([name, value]) => [name, String(value)]));
    setSending(true);
    setError(null);
    try {
      await send(values);
    } catch (caught) {
      if (!(caught instanceof ApiError)) throw caught;
      setError(caught);
      // the keyboard goes to the first field that has to be fixed
      const field = [...form.elements].find((element) => (element as HTMLInputElement).name in caught.fields);
      if (field) (field as HTMLInputElement).focus();
    } finally {
      setSending(false);
    }
  }

  return { onSubmit, sending, error };
}
