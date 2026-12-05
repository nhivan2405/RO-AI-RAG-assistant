import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ChatComposer } from './ChatComposer';

describe('chat composer', () => {
  it('sends with Enter and keeps Shift+Enter for newline', async () => {
    const onSend = vi.fn().mockResolvedValue(true);
    const setDraft = vi.fn();
    render(<ChatComposer draft="Câu hỏi" setDraft={setDraft} onSend={onSend} sending={false} />);
    fireEvent.keyDown(screen.getByRole('textbox'), { key: 'Enter', shiftKey: true });
    expect(onSend).not.toHaveBeenCalled();
    fireEvent.keyDown(screen.getByRole('textbox'), { key: 'Enter' });
    await waitFor(() => expect(onSend).toHaveBeenCalledWith('Câu hỏi'));
  });
  it('blocks empty and in-progress submissions', () => {
    const onSend = vi.fn();
    const { rerender } = render(<ChatComposer draft=" " setDraft={vi.fn()} onSend={onSend} sending={false} />);
    expect(screen.getByRole('button', { name: 'Gửi' })).toBeDisabled();
    rerender(<ChatComposer draft="Câu hỏi" setDraft={vi.fn()} onSend={onSend} sending />);
    expect(screen.getByRole('button', { name: 'Đang trả lời...' })).toBeDisabled();
  });
});
