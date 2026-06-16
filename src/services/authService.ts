import { httpClient, setToken, setRefreshToken, getToken, clearTokens, isAuthenticated } from './httpClient';

export const AuthService = {
  async login(username: string, password: string): Promise<{ access_token: string; refresh_token: string }> {
    const data = await httpClient<{ access_token: string; refresh_token: string }>('/api/auth/login', {
      method: 'POST',
      body: { username, password },
    });
    setToken(data.access_token);
    setRefreshToken(data.refresh_token);
    return data;
  },

  async register(username: string, email: string, password: string): Promise<{ access_token: string; refresh_token: string }> {
    const data = await httpClient<{ access_token: string; refresh_token: string }>('/api/auth/register', {
      method: 'POST',
      body: { username, email, password },
    });
    setToken(data.access_token);
    setRefreshToken(data.refresh_token);
    return data;
  },

  getToken,
  setToken,
  clearToken: clearTokens,
  isAuthenticated,
};
