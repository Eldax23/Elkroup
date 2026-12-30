import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { App } from '../../App';
import { api } from '../../lib/api';
import { clearTokens, getTokens, saveTokens } from '../../lib/tokens';

const ali = { id: 1, username: 'ali', email: 'ali@example.com', email_verified: false };
const tokens = { access: 'a1', refresh: 'r1' };

type Call = { path: string; body: any; token: string | null };
type Answer = [status: number, body: unknown, headers?: Record<string, string>];

// a fake backend , each path has its own answer
let calls: Call[];
let answers: Record<string, Answer | ((call: Call) => Answer)>;

beforeEach(() => {
  calls = [];
  answers = { '/api/users/myprofile/': [200, ali], '/api/auth/logout/': [200, {}] };
  vi.stubGlobal('fetch', async (path: string, init: RequestInit) => {
    const token = new Headers(init.headers).get('Authorization');
    const call = { path, token, body: init.body ? JSON.parse(String(init.body)) : undefined };
    calls.push(call);
    const answer = answers[path];
    if (!answer) throw new TypeError('Failed to fetch');
    const [status, body, headers] = typeof answer === 'function' ? answer(call) : answer;
    return new Response(JSON.stringify(body), { status, headers });
  });
});

afterEach(() => {
  act(clearTokens);
  vi.unstubAllGlobals();
});

function Url() {
  const { pathname } = useLocation();
  return <output data-testid="url">{pathname}</output>;
}

function open(url: string) {
  render(<MemoryRouter initialEntries={[url]}><App /><Url /></MemoryRouter>);
  return userEvent.setup();
}

const url = () => screen.getByTestId('url').textContent;
const press = (user: ReturnType<typeof open>, name: string) => user.click(screen.getByRole('button', { name }));
const sentTo = (path: string) => calls.filter((call) => call.path === path);

async function logIn(user: ReturnType<typeof open>) {
  await user.type(screen.getByLabelText('Email'), 'ali@example.com');
  await user.type(screen.getByLabelText('Password'), 'secret-pass');
  await press(user, 'Log in');
}

test('signing up logs the user in and asks for the email', async () => {
  answers['/api/auth/register/'] = [201, { user: ali, tokens }];
  const user = open('/signup');
  await user.type(screen.getByLabelText('Username'), 'ali');
  await user.type(screen.getByLabelText('Email'), 'ali@example.com');
  await user.type(screen.getByLabelText('Password'), 'secret-pass');
  await press(user, 'Create account');
  expect(await screen.findByText('ali@example.com')).toBeTruthy();
  expect(url()).toBe('/check-email');
  expect(getTokens()).toEqual(tokens);
  expect(sentTo('/api/auth/register/')[0]?.body).toEqual({ username: 'ali', email: 'ali@example.com', password: 'secret-pass' });
});

test('the errors of the backend are next to their fields', async () => {
  answers['/api/auth/register/'] = [400, { username: ['this name is taken'] }];
  const user = open('/signup');
  await user.type(screen.getByLabelText('Username'), 'ali');
  await user.type(screen.getByLabelText('Email'), 'ali@example.com');
  await user.type(screen.getByLabelText('Password'), 'secret-pass');
  await press(user, 'Create account');
  expect(await screen.findByText('This name is taken.')).toBeTruthy();
  const username = screen.getByLabelText('Username');
  expect(username.getAttribute('aria-invalid')).toBe('true');
  expect(document.activeElement).toBe(username);
});

test('a wrong password is explained and keeps the user on the page', async () => {
  answers['/api/auth/login/'] = [401, { detail: 'No active account found with the given credentials' }];
  const user = open('/login');
  await logIn(user);
  expect((await screen.findByRole('alert')).textContent).toContain('don’t match');
  expect(url()).toBe('/login');
  expect(getTokens()).toBeNull();
});

test('too many attempts say how long to wait', async () => {
  answers['/api/auth/login/'] = [429, {}, { 'Retry-After': '601' }];
  const user = open('/login');
  await logIn(user);
  expect(await screen.findByText('Too many attempts. Try again in 11 minutes.')).toBeTruthy();
});

test('a page for members returns to itself after the login', async () => {
  answers['/api/auth/login/'] = [200, tokens];
  const user = open('/check-email');
  expect(url()).toBe('/login');
  await logIn(user);
  expect(await screen.findByRole('heading', { name: 'Check your email' })).toBeTruthy();
  expect(url()).toBe('/check-email');
});

test('logging out blocks the token and forgets it', async () => {
  saveTokens(tokens);
  const user = open('/');
  expect(await screen.findByText('ali')).toBeTruthy();
  await press(user, 'Log out');
  expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeTruthy();
  expect(url()).toBe('/login');
  expect(sentTo('/api/auth/logout/')[0]?.body).toEqual({ refresh: 'r1' });
  expect(getTokens()).toBeNull();
});

test('an expired token is renewed once for all the calls', async () => {
  saveTokens(tokens);
  answers['/api/pets/'] = ({ token }) => (token === 'Bearer a2' ? [200, ['pets']] : [401, {}]);
  answers['/api/auth/refresh/'] = [200, { access: 'a2' }];
  expect(await Promise.all([api('/pets/'), api('/pets/')])).toEqual([['pets'], ['pets']]);
  expect(sentTo('/api/auth/refresh/')).toHaveLength(1);
  expect(getTokens()).toEqual({ access: 'a2', refresh: 'r1' });
});

test('an ended session logs the user out', async () => {
  saveTokens(tokens);
  answers['/api/users/myprofile/'] = [401, {}];
  answers['/api/auth/refresh/'] = [401, {}];
  open('/');
  expect(await screen.findByRole('link', { name: 'Log in' })).toBeTruthy();
  expect(getTokens()).toBeNull();
});

test('a server that is down doesn’t log the user out', async () => {
  saveTokens(tokens);
  answers['/api/users/myprofile/'] = [503, {}];
  const user = open('/check-email');
  expect(await screen.findByText('We couldn’t load your account.')).toBeTruthy();
  expect(getTokens()).toEqual(tokens);
  answers['/api/users/myprofile/'] = [200, ali];
  await press(user, 'Try again');
  expect(await screen.findByText('ali@example.com')).toBeTruthy();
});

test('the link in the email waits for the button', async () => {
  answers['/api/auth/verify-email/'] = [200, { email_verified: true }];
  const user = open('/verify-email?uid=MQ&token=abc');
  expect(calls).toHaveLength(0);
  await press(user, 'Yes, confirm it');
  expect(await screen.findByRole('heading', { name: 'That’s confirmed' })).toBeTruthy();
  expect(calls[0]?.body).toEqual({ uid: 'MQ', token: 'abc' });
});

test('an old link in the email leads to a new one', async () => {
  answers['/api/auth/verify-email/'] = [400, { non_field_errors: ['the link is invalid or expired'] }];
  const user = open('/verify-email?uid=MQ&token=abc');
  await press(user, 'Yes, confirm it');
  expect((await screen.findByRole('link', { name: 'Get a new link' })).getAttribute('href')).toBe('/check-email');
});

test('a weak new password can be fixed without a new link', async () => {
  saveTokens(tokens);
  const path = '/api/auth/password-reset/confirm/';
  answers[path] = [400, { password: ['This password is too common.'] }];
  const user = open('/reset-password?uid=MQ&token=abc');
  await user.type(screen.getByLabelText('New password'), 'password');
  await press(user, 'Save password');
  expect(await screen.findByText('This password is too common.')).toBeTruthy();
  answers[path] = [200, {}];
  answers['/api/users/myprofile/'] = [401, {}];
  answers['/api/auth/refresh/'] = [401, {}];
  await press(user, 'Save password');
  expect(await screen.findByRole('heading', { name: 'All set' })).toBeTruthy();
  expect(sentTo(path)[1]?.body).toEqual({ uid: 'MQ', token: 'abc', password: 'password' });
  // the old session was ended by the backend
  expect(getTokens()).toBeNull();
});

test('asking for a new password doesn’t tell if the account exists', async () => {
  answers['/api/auth/password-reset/'] = [200, {}];
  const user = open('/forgot-password');
  await user.type(screen.getByLabelText('Email'), 'who@example.com');
  await press(user, 'Send me a link');
  expect((await screen.findByText(/has an account/)).textContent).toBe('If who@example.com has an account, we sent it a link to choose a new password.');
});

test('the eye shows the password and hides it again', async () => {
  const user = open('/signup');
  const password = screen.getByLabelText('Password');
  await user.type(password, 'secret-pass');
  expect(password.getAttribute('type')).toBe('password');
  await press(user, 'Show password');
  expect(password.getAttribute('type')).toBe('text');
  expect((password as HTMLInputElement).value).toBe('secret-pass');
  await press(user, 'Show password');
  expect(password.getAttribute('type')).toBe('password');
  // it only shows the password , it doesn't send the form
  expect(calls).toHaveLength(0);
});

test('the password is hidden again when the form is sent', async () => {
  answers['/api/auth/login/'] = [401, {}];
  const user = open('/login');
  await press(user, 'Show password');
  await logIn(user);
  await screen.findByText(/don’t match/);
  expect(screen.getByLabelText('Password').getAttribute('type')).toBe('password');
});

test('logging out doesn’t wait for the backend', async () => {
  saveTokens(tokens);
  const user = open('/');
  await screen.findByText('ali');
  vi.stubGlobal('fetch', () => new Promise(() => {}));
  await press(user, 'Log out');
  expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeTruthy();
  expect(getTokens()).toBeNull();
});

test('logging in again after logging out opens the home page', async () => {
  saveTokens(tokens);
  answers['/api/auth/login/'] = [200, tokens];
  const user = open('/nothing');
  await screen.findByText('ali');
  await press(user, 'Log out');
  await logIn(user);
  expect(await screen.findByText('ali')).toBeTruthy();
  expect(url()).toBe('/');
});

test('logging out with an expired token still blocks it', async () => {
  saveTokens(tokens);
  const user = open('/');
  await screen.findByText('ali');
  answers['/api/auth/logout/'] = ({ token }) => (token === 'Bearer a2' ? [200, {}] : [401, {}]);
  answers['/api/auth/refresh/'] = [200, { access: 'a2' }];
  await press(user, 'Log out');
  await vi.waitFor(() => expect(sentTo('/api/auth/logout/').at(-1)?.token).toBe('Bearer a2'));
  expect(getTokens()).toBeNull();
});

test('a call is never repeated with the token of another account', async () => {
  saveTokens(tokens);
  answers['/api/pets/'] = ({ token }) => {
    if (token !== 'Bearer a1') return [200, token];
    // the user changes the account from another tab while waiting
    saveTokens({ access: 'b1', refresh: 'r2' });
    return [401, {}];
  };
  answers['/api/auth/refresh/'] = ({ body }) => [200, { access: `new-${body.refresh}` }];
  expect(await api('/pets/')).toBe('Bearer new-r1');
  expect(getTokens()).toEqual({ access: 'b1', refresh: 'r2' });
});

test('an answer that isn’t from the backend can be tried again', async () => {
  saveTokens(tokens);
  vi.stubGlobal('fetch', async () => new Response('<html>pay for the wifi</html>'));
  open('/check-email');
  expect(await screen.findByRole('button', { name: 'Try again' })).toBeTruthy();
});

test('the login works when the browser doesn’t save anything', async () => {
  const setItem = vi.fn(() => { throw new Error('blocked'); });
  vi.stubGlobal('localStorage', { getItem: () => null, setItem, removeItem: () => {} });
  answers['/api/auth/login/'] = [200, tokens];
  const user = open('/login');
  await logIn(user);
  expect(await screen.findByText('ali')).toBeTruthy();
  expect(setItem).toHaveBeenCalled();
});

test('a new password for one account keeps the other one logged in', async () => {
  saveTokens(tokens);
  answers['/api/auth/password-reset/confirm/'] = [200, {}];
  const user = open('/reset-password?uid=Mg&token=abc');
  await user.type(screen.getByLabelText('New password'), 'secret-pass');
  await press(user, 'Save password');
  expect(await screen.findByRole('heading', { name: 'All set' })).toBeTruthy();
  expect(getTokens()).toEqual(tokens);
});
