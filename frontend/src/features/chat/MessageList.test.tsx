import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { MessageList } from './MessageList';
import type { Message } from '../conversations/model';

const citation = { citation_id: 2, document_id: 'd1', filename: 'handbook.pdf', excerpt: 'Bằng chứng', page: 35, section: null, chunk_id: 'c2' };

describe('chat message evidence', () => {
  it('shows only the supplied citation subset [2]', () => {
    const message: Message = { id: 'm1', role: 'assistant', content: 'Câu trả lời [2]', citations: [citation], retrieved_chunk_count: 4, created_at: '' };
    render(<MessageList messages={[message]} pendingQuestion="" sending={false} />);
    expect(screen.getAllByText('[2] handbook.pdf')).toHaveLength(1);
    expect(screen.queryByText('[1] handbook.pdf')).not.toBeInTheDocument();
    expect(screen.getByText('Đã truy xuất 4 đoạn · Trích dẫn 1 nguồn')).toBeInTheDocument();
  });
  it('expands the cited source with its original page metadata', () => {
    render(<MessageList messages={[{ id: 'm4', role: 'assistant', content: 'Có căn cứ [2]', citations: [citation], created_at: '' }]} pendingQuestion="" sending={false} />);
    fireEvent.click(screen.getByText('Xem 1 nguồn trích dẫn'));
    expect(screen.getByText('Trang 35')).toBeVisible();
    expect(screen.getByText('Bằng chứng')).toBeVisible();
  });
  it('keeps insufficient evidence separate from fallback', () => {
    const message: Message = { id: 'm2', role: 'assistant', content: 'Không tìm thấy đủ thông tin trong tài liệu được cung cấp.', citations: [citation], created_at: '' };
    render(<MessageList messages={[message]} pendingQuestion="" sending={false} />);
    expect(screen.queryByLabelText('Nguồn trích dẫn')).not.toBeInTheDocument();
    expect(screen.queryByText(/Trích xuất từ nguồn/)).not.toBeInTheDocument();
  });
  it('labels extractive fallback and preserves its evidence', () => {
    const message: Message = { id: 'm3', role: 'assistant', content: 'Trích xuất từ tài liệu (Gemini tạm thời không khả dụng):\n[2] Bằng chứng', citations: [citation], retrieved_chunk_count: 1, created_at: '' };
    render(<MessageList messages={[message]} pendingQuestion="" sending={false} />);
    expect(screen.getByText(/Trích xuất từ nguồn/)).toBeInTheDocument();
    expect(screen.getAllByText('[2] handbook.pdf')).toHaveLength(1);
  });
  it('shows an accessible pending assistant response with three animated dots', () => {
    const { container } = render(<MessageList messages={[]} pendingQuestion="Question" sending />);
    expect(screen.getByRole('status')).toBeInTheDocument();
    expect(screen.getByText('Rô AI đang tạo câu trả lời')).toBeInTheDocument();
    expect(container.querySelectorAll('[aria-hidden="true"] i')).toHaveLength(3);
  });
});
