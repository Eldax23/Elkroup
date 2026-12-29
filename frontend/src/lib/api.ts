import { clearTokens, getTokens, saveTokens } from './tokens';

// what the backend says about each field , ex: { email: ['Enter a valid email address.'] }
export type FieldErrors = Record<string, string[]>;

export class ApiError extends Error {
  constructor(
    // 0 if the server couldn't be reached
    readonly status: number,
    message: string,
    readonly fields: FieldErrors = {},
    // how many seconds to wait after too many attempts
    readonly retryAfter: number | null = null,
  ) {
    super(message);
  }
}

type Options = { method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'; body?: unknown; anonymous?: boolean };

// calls the api with the token of the user , and gets a new one if it expired
export async function api<T>(path: string, { anonymous = false, ...options }: Options = {}): Promise<T> {
  const access = anonymous ? undefined : getTokens()?.access;
  let response = await send(path, options, access);
  if (response.status === 401 && access) {
    const renewed = await renewAccess(access);
    if (renewed) response = await send(path, options, renewed);
  }
  if (!response.ok) throw await readError(response);
  return response.status === 204 ? (undefined as T) : response.json();
}

async function send(path: string, { method = 'GET', body }: Options, access?: string) {
  const headers = new Headers();
  if (body !== undefined) headers.set('Content-Type', 'application/json');
  if (access) headers.set('Authorization', `Bearer ${access}`);
  try {
    return await fetch(`/api${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError(0, 'We couldn’t reach Elkroup. Check your connection and try again.');
  }
}

// many calls can fail at the same time , so they all wait for the same new token
let renewing: Promise<string | null> | null = null;

function renewAccess(expired: string) {
  renewing ??= renew(expired).finally(() => { renewing = null; });
  return renewing;
}

async function renew(expired: string) {
  const tokens = getTokens();
  if (!tokens) return null;
  // another call or another tab already got a new one
  if (tokens.access !== expired) return tokens.access;

  const response = await send('/auth/refresh/', { method: 'POST', body: { refresh: tokens.refresh } });
  // the user logged out or changed the account while waiting
  if (getTokens()?.refresh !== tokens.refresh) return null;
  if (response.status === 401) {
    clearTokens();
    return null;
  }
  // the server has a problem , that's not a reason to log the user out
  if (!response.ok) throw await readError(response);
  const { access } = (await response.json()) as { access: string };
  saveTokens({ ...tokens, access });
  return access;
}

async function readError(response: Response) {
  const seconds = Number(response.headers.get('Retry-After'));
  const retryAfter = seconds > 0 ? seconds : null;
  if (response.status === 429) return new ApiError(429, tooMany(retryAfter), {}, retryAfter);

  const fallback = 'Something went wrong on our side. Try again in a moment.';
  if (response.status >= 500) return new ApiError(response.status, fallback);

  const body: unknown = await response.json().catch(() => null);
  if (typeof body !== 'object' || body === null) return new ApiError(response.status, fallback);

  const { detail, non_field_errors: general, ...rest } = body as Record<string, unknown>;
  const fields: FieldErrors = {};
  for (const [name, errors] of Object.entries(rest)) {
    if (Array.isArray(errors)) fields[name] = errors.map((error) => sentence(String(error)));
  }
  const message = typeof detail === 'string' ? detail : Array.isArray(general) ? String(general[0]) : '';
  return new ApiError(response.status, message ? sentence(message) : Object.keys(fields).length ? '' : fallback, fields);
}

function tooMany(seconds: number | null) {
  if (seconds === null) return 'Too many attempts. Try again later.';
  const minutes = Math.ceil(seconds / 60);
  return `Too many attempts. Try again in ${minutes} ${minutes === 1 ? 'minute' : 'minutes'}.`;
}

// the backend writes its errors like "the link is invalid"
function sentence(text: string) {
  const start = text.charAt(0).toUpperCase() + text.slice(1).replaceAll(' , ', ', ');
  return /[.!?]$/.test(start) ? start : `${start}.`;
}
