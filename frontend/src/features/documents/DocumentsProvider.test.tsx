import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { DocumentsProvider, useDocuments } from './DocumentsProvider';
import { documentService } from './service';

vi.mock('../auth/AuthProvider', () => ({ useAuth: () => ({ token: 'token' }) }));
vi.mock('./service', () => ({ documentService: { list: vi.fn(), delete: vi.fn() } }));

const record = { id: 'd1', filename: 'test.txt', status: 'indexed', mime_type: 'text/plain', size_bytes: 10, index_chunk_count: 1, indexed_at: '', created_at: '', updated_at: '' };

function Controls() {
  const { selectedIds, notice, restoreSelection, remove } = useDocuments();
  return <><button onClick={() => restoreSelection(['d1'])}>Chọn</button><button onClick={() => restoreSelection([])}>Cuộc trò chuyện mới</button><button onClick={() => void remove('d1')}>Xóa</button><span data-testid="selection">{selectedIds.join(',')}</span><span>{notice}</span></>;
}

beforeEach(() => {
  vi.clearAllMocks();
  sessionStorage.clear();
  vi.mocked(documentService.list).mockResolvedValue({ documents: [record] });
  vi.mocked(documentService.delete).mockResolvedValue(undefined);
});

describe('document deletion', () => {
  it('clears active sources for New Chat without changing stored conversations', async () => {
    sessionStorage.setItem('ro-ai-conversation-documents:owner:c1', JSON.stringify(['d1']));
    render(<DocumentsProvider><Controls /></DocumentsProvider>);
    await waitFor(() => expect(documentService.list).toHaveBeenCalled());
    fireEvent.click(screen.getByText('Chọn'));
    expect(screen.getByTestId('selection')).toHaveTextContent('d1');
    fireEvent.click(screen.getByText('Cuộc trò chuyện mới'));
    expect(screen.getByTestId('selection')).toBeEmptyDOMElement();
    expect(sessionStorage.getItem('ro-ai-conversation-documents:owner:c1')).toBe('["d1"]');
  });
  it('clears selected and persisted conversation references', async () => {
    sessionStorage.setItem('ro-ai-conversation-documents:owner:c1', JSON.stringify(['d1', 'd2']));
    render(<DocumentsProvider><Controls /></DocumentsProvider>);
    await waitFor(() => expect(documentService.list).toHaveBeenCalled());
    fireEvent.click(screen.getByText('Chọn'));
    expect(screen.getByTestId('selection')).toHaveTextContent('d1');
    fireEvent.click(screen.getByText('Xóa'));
    await waitFor(() => expect(screen.getByTestId('selection')).toBeEmptyDOMElement());
    expect(JSON.parse(sessionStorage.getItem('ro-ai-conversation-documents:owner:c1') ?? '')).toEqual(['d2']);
    expect(screen.getByText('Đã xóa tài liệu khỏi thư viện.')).toBeInTheDocument();
  });
});
