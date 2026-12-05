import { afterEach, describe, expect, it, vi } from 'vitest';
import { conversationService } from './service';

afterEach(() => vi.unstubAllGlobals());

describe('conversation service', () => {
  it('sends only selected documents, question and conversation ID', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ conversation: { id: 'c1' } }), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);
    await conversationService.send('owner-token', { question: 'Câu hỏi', document_ids: ['d2'], conversation_id: 'c1' });
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(JSON.parse(init.body as string)).toEqual({ question: 'Câu hỏi', document_ids: ['d2'], conversation_id: 'c1' });
    expect((init.headers as Headers).get('Authorization')).toBe('Bearer owner-token');
  });
  it('propagates cross-account 404 and forbidden session 401', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'not found' }), { status: 404 })).mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'expired' }), { status: 401 })));
    await expect(conversationService.history('account-b', 'account-a-conversation')).rejects.toMatchObject({ status: 404 });
    await expect(conversationService.list('expired-token')).rejects.toMatchObject({ status: 401 });
  });
  it('restores persisted messages and citations without changing citation IDs', async () => {
    const history = { conversation: { id: 'c1' }, messages: [{ id: 'm1', role: 'assistant', content: 'Kết quả [2]', citations: [{ citation_id: 2, filename: 'notes.pdf' }] }] };
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify(history), { status: 200 })));
    const restored = await conversationService.history('owner', 'c1');
    expect(restored.messages[0].citations[0].citation_id).toBe(2);
    expect(restored.messages[0].content).toContain('[2]');
  });
  it('renames through the authenticated conversation endpoint', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ id: 'c1', title: 'Bài học' }), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);
    const result = await conversationService.rename('owner-token', 'c1', 'Bài học');
    expect(result.title).toBe('Bài học');
    expect(fetchMock.mock.calls[0][0]).toContain('/api/conversations/c1');
    expect(fetchMock.mock.calls[0][1]).toMatchObject({ method: 'PATCH', body: JSON.stringify({ title: 'Bài học' }) });
    expect((fetchMock.mock.calls[0][1].headers as Headers).get('Authorization')).toBe('Bearer owner-token');
  });
});
