import type { FormEvent } from 'react';
import { useNavigate } from 'react-router';
import { GOVERNORATES, MAX_NIGHTLY_PRICE, SPECIES } from '../lib/options';
import styles from './SitterSearch.module.css';

// the filters are kept in the url , so a search can be shared and the back button works
export function SitterSearch() {
  const navigate = useNavigate();

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const filters = new URLSearchParams();
    for (const [name, value] of new FormData(event.currentTarget)) {
      if (value) filters.set(name, String(value));
    }
    navigate(`/sitters?${filters}`);
  }

  return (
    <form className={styles.form} onSubmit={search} aria-label="Find a sitter">
      <div>
        <label htmlFor="governorate">Where do you live?</label>
        <select id="governorate" name="governorate" defaultValue="cairo">
          {Object.entries(GOVERNORATES).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
        </select>
      </div>
      <div>
        <label htmlFor="species">Who needs a sitter?</label>
        <select id="species" name="species" defaultValue="cat">
          {Object.entries(SPECIES).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
        </select>
      </div>
      <div>
        <label htmlFor="max_price">Highest price a night, in EGP</label>
        <input id="max_price" name="max_price" type="number" min={1} max={MAX_NIGHTLY_PRICE} placeholder="Any price" />
      </div>
      <button className="button" type="submit">See sitters</button>
    </form>
  );
}
