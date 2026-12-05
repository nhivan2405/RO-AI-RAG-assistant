import { afterEach, describe, expect, it, vi } from 'vitest';
import { documentService } from './service';

afterEach(() => vi.unstubAllGlobals());

describe('document service', () => {
  it('uploads multipart without overriding its boundary and uses bearer token', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ document: { id: 'd1' }, reused: false }), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);
    await documentService.upload('owner-token', new File(['text'], 'notes.txt', { type: 'text/plain' }));
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain('/api/documents');
    expect(init.body).toBeInstanceOf(FormData);
    expect((init.headers as Headers).get('Content-Type')).toBeNull();
    expect((init.headers as Headers).get('Authorization')).toBe('Bearer owner-token');
  });
  it('uses caller token for each account and does not send user_id', async () => {
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(new Response(JSON.stringify({ documents: [] }), { status: 200 })));
    vi.stubGlobal('fetch', fetchMock);
    await documentService.list('account-a');
    await documentService.list('account-b');
    const first = fetchMock.mock.calls[0][1] as RequestInit;
    const second = fetchMock.mock.calls[1][1] as RequestInit;
    expect((first.headers as Headers).get('Authorization')).toBe('Bearer account-a');
    expect((second.headers as Headers).get('Authorization')).toBe('Bearer account-b');
    expect(first.body).toBeUndefined();
  });
  it('supports duplicate reuse, indexing and deletion without changing the document ID', async () => {
    const operation = { document: { id: 'd1', status: 'stored' }, reused: true };
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify(operation), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ document: { id: 'd1', status: 'indexed' }, reused: false }), { status: 200 }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal('fetch', fetchMock);
    const uploaded = await documentService.upload('owner', new File(['same'], 'copy.txt'));
    const indexed = await documentService.index('owner', uploaded.document.id);
    await documentService.delete('owner', indexed.document.id);
    expect(uploaded.reused).toBe(true);
    expect(indexed.document.id).toBe('d1');
    expect(fetchMock.mock.calls[1][0]).toContain('/api/documents/d1/index');
    expect((fetchMock.mock.calls[2][1] as RequestInit).method).toBe('DELETE');
  });
});
