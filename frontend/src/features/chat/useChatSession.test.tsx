import { act, renderHook } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { useChatSession } from './useChatSession';

vi.mock('../auth/AuthProvider', () => ({ useAuth: () => ({ token: 'owner-token' }) }));
vi.mock('../conversations/ConversationsProvider', () => ({ useConversations: () => ({ refresh: vi.fn().mockResolvedValue(undefined) }) }));
afterEach(() => vi.unstubAllGlobals());

describe('chat send controller', () => {
  it('prevents duplicate requests while a response is pending', async () => {
    let resolve!: (response: Response) => void;
    const pending = new Promise<Response>(next => { resolve = next; });
    const fetchMock = vi.fn().mockReturnValue(pending);
    vi.stubGlobal('fetch', fetchMock);
    const { result } = renderHook(() => useChatSession(), { wrapper: MemoryRouter });
    let first!: Promise<boolean>;
    act(() => { first = result.current.send('Câu hỏi', ['d1']); });
    let second!: boolean;
    await act(async () => { second = await result.current.send('Câu hỏi', ['d1']); });
    expect(second).toBe(false);
    await act(async () => {
      resolve(new Response(JSON.stringify({ conversation: { id: 'c1' }, user_message: { id: 'u1' }, assistant_message: { id: 'a1' } }), { status: 200 }));
      await first;
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
  it('aborts the pending API request when the chat view is unmounted', async () => {
    let requestSignal!: AbortSignal;
    const fetchMock = vi.fn((_input: RequestInfo | URL, init?: RequestInit) => new Promise<Response>((_resolve, reject) => {
      requestSignal = init?.signal as AbortSignal;
      requestSignal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')));
    }));
    vi.stubGlobal('fetch', fetchMock);
    const { result, unmount } = renderHook(() => useChatSession(), { wrapper: MemoryRouter });
    let pending!: Promise<boolean>;
    act(() => { pending = result.current.send('Question', ['d1']); });
    expect(result.current.sending).toBe(true);
    await act(async () => { unmount(); await pending; });
    expect(requestSignal.aborted).toBe(true);
  });
});
