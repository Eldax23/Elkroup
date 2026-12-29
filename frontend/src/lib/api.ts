import { clearTokens, getTokens, saveTokens, type Tokens } from './tokens';

const FALLBACK = 'Something went wrong on our side. Try again in a moment.';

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

type Options = { method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'; body?: unknown; anonymous?: boolean; session?: Tokens };

// calls the api with the token of the user , and gets a new one if it expired
export async function api<T>(path: string, { anonymous = false, session, ...options }: Options = {}): Promise<T> {
  // the same session until the end , even if the user changes the account while waiting
  const tokens = anonymous ? null : (session ?? getTokens());
  let response = await send(path, options, tokens?.access);
  if (response.status === 401 && tokens) {
    const renewed = await renewAccess(tokens);
    if (renewed) response = await send(path, options, renewed);
  }
  if (!response.ok) throw await readError(response);
  return response.status === 204 ? (undefined as T) : readBody<T>(response);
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

// the connection can stop in the middle , or something else can answer instead of the backend
async function readBody<T>(response: Response): Promise<T> {
  try {
    return await response.json();
  } catch {
    throw new ApiError(response.status, FALLBACK);
  }
}

// many calls can fail at the same time , so the ones of the same session wait for the same new token
const renewing = new Map<string, Promise<string | null>>();

function renewAccess(session: Tokens) {
  let renewal = renewing.get(session.refresh);
  if (!renewal) {
    renewal = renew(session).finally(() => renewing.delete(session.refresh));
    renewing.set(session.refresh, renewal);
  }
  return renewal;
}

async function renew(session: Tokens) {
  // the saved tokens are only used and changed if they still belong to this session
  const saved = () => {
    const tokens = getTokens();
    return tokens?.refresh === session.refresh ? tokens : null;
  };
  // another call or another tab already got a new one
  const newer = saved()?.access;
  if (newer && newer !== session.access) return newer;

  const response = await send('/auth/refresh/', { method: 'POST', body: { refresh: session.refresh } });
  if (response.status === 401) {
    if (saved()) clearTokens();
    return null;
  }
  // the server has a problem , that's not a reason to log the user out
  if (!response.ok) throw await readError(response);
  const { access } = await readBody<{ access: string }>(response);
  if (saved()) saveTokens({ ...session, access });
  return access;
}

async function readError(response: Response) {
  const seconds = Number(response.headers.get('Retry-After'));
  const retryAfter = seconds > 0 ? seconds : null;
  if (response.status === 429) return new ApiError(429, tooMany(retryAfter), {}, retryAfter);

  if (response.status >= 500) return new ApiError(response.status, FALLBACK);

  const body: unknown = await response.json().catch(() => null);
  if (typeof body !== 'object' || body === null) return new ApiError(response.status, FALLBACK);

  const { detail, non_field_errors: general, ...rest } = body as Record<string, unknown>;
  const fields: FieldErrors = {};
  for (const [name, errors] of Object.entries(rest)) {
    if (Array.isArray(errors)) fields[name] = errors.map((error) => sentence(String(error)));
  }
  const message = typeof detail === 'string' ? detail : Array.isArray(general) ? String(general[0]) : '';
  return new ApiError(response.status, message ? sentence(message) : Object.keys(fields).length ? '' : FALLBACK, fields);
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
