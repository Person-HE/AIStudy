const TOKEN_KEY = 'access_token';
const REFRESH_TOKEN_KEY = 'refresh_token';

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function setRefreshToken(token: string): void {
  localStorage.setItem(REFRESH_TOKEN_KEY, token);
}

export function clearTokens(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
}

export function isAuthenticated(): boolean {
  return !!getToken();
}

async function refreshAccessToken(): Promise<boolean> {
  const refreshToken = getRefreshToken();
  if (!refreshToken) return false;

  try {
    const res = await fetch('/api/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!res.ok) return false;
    const data = await res.json();
    setToken(data.access_token);
    if (data.refresh_token) setRefreshToken(data.refresh_token);
    return true;
  } catch {
    return false;
  }
}

function handleUnauthorized(): void {
  clearTokens();
  // Auto-register a default user if not authenticated
  // This ensures the app works without a login page
  autoRegisterDefaultUser();
}

async function autoRegisterDefaultUser(): Promise<void> {
  try {
    const res = await fetch('/api/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        username: 'moji_user',
        email: 'moji@study.local',
        password: 'moji2026',
      }),
    });
    if (res.ok) {
      const data = await res.json();
      setToken(data.access_token);
      setRefreshToken(data.refresh_token);
      window.location.reload();
    } else {
      // User might already exist, try login
      const loginRes = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: 'moji_user',
          password: 'moji2026',
        }),
      });
      if (loginRes.ok) {
        const data = await loginRes.json();
        setToken(data.access_token);
        setRefreshToken(data.refresh_token);
        window.location.reload();
      }
    }
  } catch {
    // Silently fail
  }
}

export interface RequestOptions extends Omit<RequestInit, 'body'> {
  body?: Record<string, any>;
  params?: Record<string, string>;
}

export async function httpClient<T>(
  url: string,
  options: RequestOptions = {}
): Promise<T> {
  const { body, params, headers: customHeaders, ...rest } = options;

  // Build URL with query params
  let fullUrl = url;
  if (params) {
    const searchParams = new URLSearchParams(params);
    fullUrl += `?${searchParams.toString()}`;
  }

  // Build headers
  const headers: Record<string, string> = {
    'Content-Type': 'application/json; charset=utf-8',
    ...(customHeaders as Record<string, string>),
  };

  const token = getToken();
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const fetchOptions: RequestInit = {
    ...rest,
    headers,
  };

  if (body) {
    fetchOptions.body = JSON.stringify(body);
  }

  let response = await fetch(fullUrl, fetchOptions);

  // Handle 401 - try refresh token once
  if (response.status === 401) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      headers['Authorization'] = `Bearer ${getToken()}`;
      response = await fetch(fullUrl, { ...fetchOptions, headers });
      if (response.status === 401) {
        handleUnauthorized();
        throw new Error('Unauthorized');
      }
    } else {
      handleUnauthorized();
      throw new Error('Unauthorized');
    }
  }

  // Handle 204 No Content
  if (response.status === 204) {
    return undefined as T;
  }

  if (!response.ok) {
    const errorBody = await response.text().catch(() => '');
    throw new Error(`API Error ${response.status}: ${errorBody || response.statusText}`);
  }

  return response.json();
}
