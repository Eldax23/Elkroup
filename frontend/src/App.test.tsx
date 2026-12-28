import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation, useNavigate } from 'react-router';
import { expect, test, vi } from 'vitest';
import { App } from './App';

function Url() {
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  return (
    <>
      <output data-testid="url">{pathname + search}</output>
      <button onClick={() => navigate(-1)}>Back</button>
    </>
  );
}

function open(url: string) {
  render(<MemoryRouter initialEntries={[url]}><App /><Url /></MemoryRouter>);
  return userEvent.setup();
}

const url = () => screen.getByTestId('url').textContent;

test('the search sends the filters that the api expects', async () => {
  const user = open('/');
  await user.selectOptions(screen.getByLabelText('Where do you live?'), 'Port Said');
  await user.selectOptions(screen.getByLabelText('Who needs a sitter?'), 'Rabbit');
  await user.type(screen.getByLabelText(/Highest price/), '250');
  await user.click(screen.getByRole('button', { name: 'See sitters' }));
  expect(url()).toBe('/sitters?governorate=port_said&species=rabbit&max_price=250');
});

test('an empty price is left out of the search', async () => {
  const user = open('/');
  await user.click(screen.getByRole('button', { name: 'See sitters' }));
  expect(url()).toBe('/sitters?governorate=cairo&species=cat');
});

test('each kind of pet opens its own search', async () => {
  const user = open('/');
  await user.click(screen.getByRole('link', { name: 'Dogs' }));
  expect(url()).toBe('/sitters?species=dog');
});

test('an unknown page has a way back home', async () => {
  const user = open('/nothing');
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('There’s nothing here');
  await user.click(screen.getByRole('link', { name: 'Go to the home page' }));
  expect(url()).toBe('/');
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Who’s watching the cat?');
});

test('changing the page works when the browser returns a promise from scrollTo', async () => {
  // the new versions of chrome do , and react crashes if an effect returns it
  const scrollTo = vi.spyOn(window, 'scrollTo').mockReturnValue(Promise.resolve() as never);
  const user = open('/');
  await user.click(screen.getByRole('link', { name: 'Log in' }));
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('There’s nothing here');
  expect(scrollTo).toHaveBeenLastCalledWith(0, 0);
  scrollTo.mockRestore();
});

test('going back keeps the scroll position of the browser', async () => {
  const scrollTo = vi.spyOn(window, 'scrollTo').mockReturnValue(undefined);
  const user = open('/');
  await user.click(screen.getByRole('link', { name: 'Become a sitter' }));
  expect(scrollTo).toHaveBeenCalledTimes(1);
  await user.click(screen.getByRole('button', { name: 'Back' }));
  expect(url()).toBe('/');
  expect(scrollTo).toHaveBeenCalledTimes(1);
  scrollTo.mockRestore();
});
