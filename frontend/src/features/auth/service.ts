import { apiClient } from '../../shared/api/client';
import type { Credentials, Registration, SessionResponse, User } from './model';

export const authService = {
  register: (input: Registration) =>
    apiClient.request<User>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(input),
    }),
  login: (input: Credentials) =>
    apiClient.request<SessionResponse>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify(input),
    }),
  me: (token: string) => apiClient.request<User>('/api/auth/me', {}, token),
  logout: (token: string) =>
    apiClient.request<void>(
      '/api/auth/logout',
      { method: 'POST' },
      token,
    ),
};
