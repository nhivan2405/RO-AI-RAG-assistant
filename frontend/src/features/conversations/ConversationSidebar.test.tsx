import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ConversationSidebar } from './ConversationSidebar';

const actions = vi.hoisted(() => ({ rename: vi.fn().mockResolvedValue(undefined), remove: vi.fn().mockResolvedValue(undefined) }));
vi.mock('./ConversationsProvider', () => ({ useConversations: () => ({
  conversations: [{ id: 'c1', title: 'Bài học', created_at: '', updated_at: '' }],
  loading: false, error: '', ...actions,
}) }));

afterEach(() => { vi.restoreAllMocks(); actions.rename.mockClear(); actions.remove.mockClear(); });

describe('sidebar conversation actions', () => {
  it('renames and requires confirmation before deleting', async () => {
    vi.spyOn(window, 'prompt').mockReturnValue('Tên mới');
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
    render(<MemoryRouter initialEntries={['/conversations/c1']}><Routes><Route path="/conversations/:conversationId" element={<ConversationSidebar close={vi.fn()} />} /></Routes></MemoryRouter>);
    fireEvent.click(screen.getByRole('button', { name: 'Đổi tên Bài học' }));
    await waitFor(() => expect(actions.rename).toHaveBeenCalledWith('c1', 'Tên mới'));
    fireEvent.click(screen.getByRole('button', { name: 'Xóa Bài học' }));
    expect(confirm).toHaveBeenCalled();
    expect(actions.remove).not.toHaveBeenCalled();
    confirm.mockReturnValue(true);
    fireEvent.click(screen.getByRole('button', { name: 'Xóa Bài học' }));
    await waitFor(() => expect(actions.remove).toHaveBeenCalledWith('c1'));
  });
});
