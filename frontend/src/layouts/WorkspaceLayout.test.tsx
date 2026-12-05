import type { ReactNode } from 'react';
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { WorkspaceLayout } from './WorkspaceLayout';

vi.mock('../features/documents/DocumentsProvider', () => ({ DocumentsProvider: ({ children }: { children: ReactNode }) => children }));
vi.mock('../features/conversations/ConversationsProvider', () => ({
  ConversationsProvider: ({ children }: { children: ReactNode }) => children,
  useConversations: () => ({ conversations: [], loading: false, error: '' }),
}));
vi.mock('../features/preferences/AccountMenu', () => ({ AccountMenu: () => <button>Tài khoản</button> }));

describe('workspace navigation', () => {
  it('keeps document navigation and history without a duplicate guide link or header title', () => {
    render(<MemoryRouter><Routes><Route element={<WorkspaceLayout />}><Route path="/" element={<p>Nội dung</p>} /></Route></Routes></MemoryRouter>);
    const sidebar = screen.getByRole('complementary', { name: 'Điều hướng chính' });
    expect(within(sidebar).getByRole('link', { name: 'Thư viện tài liệu' })).toBeInTheDocument();
    expect(within(sidebar).queryByRole('link', { name: 'Hướng dẫn Rô AI' })).not.toBeInTheDocument();
    expect(within(sidebar).getByRole('button', { name: 'Cuộc trò chuyện mới' })).toBeInTheDocument();
    expect(within(sidebar).getByRole('region', { name: 'Lịch sử hội thoại' })).toBeInTheDocument();
    expect(within(sidebar).queryByText('FIE · HCMUTE')).not.toBeInTheDocument();
    expect(screen.getAllByText('Rô AI')).toHaveLength(1);
    expect(screen.getByText('Nội dung')).toBeInTheDocument();
  });
});
