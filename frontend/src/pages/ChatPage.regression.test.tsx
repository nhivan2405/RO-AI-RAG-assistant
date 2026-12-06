import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ChatPage } from './ChatPage';
import { conversationService } from '../features/conversations/service';

const restoreSelection = vi.fn();
const documentState = { selectedIds: [] as string[], documents: [], loading: false, busy: false, error: '', notice: '', upload: vi.fn(), restoreSelection, clearNotice: vi.fn() };
vi.mock('../features/auth/AuthProvider', () => ({ useAuth: () => ({ token: 'token', user: { id: 'owner' } }) }));
vi.mock('../features/conversations/ConversationsProvider', () => ({ useConversations: () => ({ refresh: vi.fn() }) }));
vi.mock('../features/documents/DocumentsProvider', () => ({ useDocuments: () => documentState }));
vi.mock('../features/conversations/service', () => ({ conversationService: { history: vi.fn(), send: vi.fn() } }));

function Switch() {
  const navigate = useNavigate();
  return <><button onClick={() => navigate('/')}>Cuộc trò chuyện mới</button><button onClick={() => navigate('/conversations/c2')}>Chuyển hội thoại</button></>;
}

function mount(path = '/') {
  return render(<MemoryRouter initialEntries={[path]}><Switch /><Routes><Route path="/" element={<ChatPage />} /><Route path="/conversations/:conversationId" element={<ChatPage />} /></Routes></MemoryRouter>);
}

beforeEach(() => {
  vi.clearAllMocks();
  sessionStorage.clear();
  documentState.selectedIds = [];
  vi.mocked(conversationService.history).mockImplementation(async (_, id) => ({ conversation: { id, title: id, created_at: '', updated_at: '' }, messages: id === 'c1' ? [{ id: 'm1', role: 'user', content: 'Nội dung cũ', citations: [], created_at: '' }] : [] }));
});

describe('chat route regression', () => {
  it('uses the guide welcome for home and New Chat without cards or an empty record', async () => {
    const { unmount } = mount();
    expect(screen.getByText('Xin chào, mình là Rô.')).toBeInTheDocument();
    expect(screen.getByText('Xem hướng dẫn sử dụng')).toBeInTheDocument();
    expect(screen.queryByText('Hỏi đáp tài liệu')).not.toBeInTheDocument();
    unmount();
    mount('/conversations/c1');
    expect(await screen.findByText('Nội dung cũ')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Cuộc trò chuyện mới'));
    expect(await screen.findByText('Xem hướng dẫn sử dụng')).toBeInTheDocument();
    expect(restoreSelection).toHaveBeenCalledWith([]);
    expect(conversationService.send).not.toHaveBeenCalled();
  });

  it('resets draft and sources when New Chat is clicked on home', async () => {
    mount();
    const input = screen.getByLabelText('Đặt câu hỏi cho Rô AI');
    fireEvent.change(input, { target: { value: 'Bản nháp cũ' } });
    fireEvent.click(screen.getByText('Cuộc trò chuyện mới'));
    expect(input).toHaveValue('');
    expect(restoreSelection).toHaveBeenLastCalledWith([]);
  });

  it('restores an active conversation and shows welcome for an empty one', async () => {
    const { unmount } = mount('/conversations/c1');
    expect(await screen.findByText('Nội dung cũ')).toBeInTheDocument();
    unmount();
    mount('/conversations/c1');
    expect(await screen.findByText('Nội dung cũ')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Chuyển hội thoại'));
    await waitFor(() => expect(screen.queryByText('Nội dung cũ')).not.toBeInTheDocument());
    expect(await screen.findByText('Xem hướng dẫn sử dụng')).toBeInTheDocument();
  });

  it('sends currently selected sources without forcing an explicit learning intent', async () => {
    documentState.selectedIds = ['d1', 'd2'];
    vi.mocked(conversationService.send).mockResolvedValue({
      conversation: { id: 'c1', title: 'Bài học', created_at: '', updated_at: '' },
      user_message: { id: 'u1', role: 'user', content: 'Câu hỏi', citations: [], created_at: '' },
      assistant_message: { id: 'a1', role: 'assistant', content: 'Trả lời [1]', citations: [], created_at: '' },
    });
    mount('/conversations/c1');
    await screen.findByText('Nội dung cũ');
    documentState.selectedIds = ['d2'];
    fireEvent.change(screen.getByLabelText('Đặt câu hỏi cho Rô AI'), { target: { value: 'Giải thích nội dung này' } });
    fireEvent.click(screen.getByRole('button', { name: 'Gửi' }));
    await waitFor(() => expect(conversationService.send).toHaveBeenCalledWith('token', {
      question: 'Giải thích nội dung này', document_ids: ['d2'], conversation_id: 'c1',
    }, expect.any(AbortSignal)));
  });
});
