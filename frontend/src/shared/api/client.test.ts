import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiClient, ApiError } from './client';

afterEach(() => vi.unstubAllGlobals());

describe('ApiClient', () => {
  it('sends bearer token and JSON', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ id: 'u1' }), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);
    await new ApiClient('http://localhost:8000').request('/api/auth/me', { method: 'POST', body: '{}' }, 'private-token');
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect((init.headers as Headers).get('Authorization')).toBe('Bearer private-token');
    expect((init.headers as Headers).get('Content-Type')).toBe('application/json');
  });
  it('returns safe connection error', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('private network details')));
    await expect(new ApiClient().request('/api/auth/me')).rejects.toThrow('Không thể kết nối máy chủ');
  });
  it('preserves HTTP status for expired sessions', async () => {
    const expired = vi.fn();
    window.addEventListener('ro-ai-session-expired', expired, { once: true });
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: 'Expired' }), { status: 401 })));
    await expect(new ApiClient().request('/api/auth/me', {}, 'expired-token')).rejects.toMatchObject({ status: 401, name: ApiError.name });
    expect(expired).toHaveBeenCalledTimes(1);
  });
});
