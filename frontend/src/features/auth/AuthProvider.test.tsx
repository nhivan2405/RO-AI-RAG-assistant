import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider, useAuth } from './AuthProvider';

function State() {
  const { user, loading, login, logout } = useAuth();
  return <><span>{loading ? 'loading' : user?.email ?? 'guest'}</span><button onClick={() => void login({ email: 'owner@example.edu', password: 'password123' })}>login</button><button onClick={() => void logout()}>logout</button></>;
}

const session = { access_token: 'token', token_type: 'bearer', expires_at: '2099-01-01T00:00:00Z', user: { id: 'u1', email: 'owner@example.edu' } };

beforeEach(() => sessionStorage.clear());
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); });

describe('AuthProvider', () => {
  it('restores a valid session through /me', async () => {
    sessionStorage.setItem('ro-ai-session', JSON.stringify(session));
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify(session.user), { status: 200 })));
    render(<AuthProvider><State /></AuthProvider>);
    expect(screen.getByText('loading')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText('owner@example.edu')).toBeInTheDocument());
  });
  it('removes an expired session before requesting /me', () => {
    sessionStorage.setItem('ro-ai-session', JSON.stringify({ ...session, expires_at: '2000-01-01T00:00:00Z' }));
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    render(<AuthProvider><State /></AuthProvider>);
    expect(screen.getByText('guest')).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(sessionStorage.getItem('ro-ai-session')).toBeNull();
  });
  it('clears a revoked session on /me failure', async () => {
    sessionStorage.setItem('ro-ai-session', JSON.stringify(session));
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: 'revoked' }), { status: 401 })));
    render(<AuthProvider><State /></AuthProvider>);
    await waitFor(() => expect(screen.getByText('guest')).toBeInTheDocument());
    expect(sessionStorage.getItem('ro-ai-session')).toBeNull();
  });
  it('logs in and revokes the session on logout', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify(session), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(session.user), { status: 200 }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal('fetch', fetchMock);
    render(<AuthProvider><State /></AuthProvider>);
    fireEvent.click(screen.getByRole('button', { name: 'login' }));
    await waitFor(() => expect(screen.getByText('owner@example.edu')).toBeInTheDocument());
    expect(sessionStorage.getItem('ro-ai-session')).toContain('owner@example.edu');
    fireEvent.click(screen.getByRole('button', { name: 'logout' }));
    await waitFor(() => expect(screen.getByText('guest')).toBeInTheDocument());
    expect(sessionStorage.getItem('ro-ai-session')).toBeNull();
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });
});
