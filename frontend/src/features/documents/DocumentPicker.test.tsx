import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { DocumentPicker } from './DocumentPicker';

const { toggleSelected } = vi.hoisted(() => ({ toggleSelected: vi.fn() }));

vi.mock('./DocumentsProvider', () => ({
  useDocuments: () => ({
    documents: [
      { id: 'doc-1', filename: 'handbook.pdf', status: 'indexed' },
      { id: 'doc-2', filename: 'notes.txt', status: 'indexed' },
    ],
    selectedIds: [],
    toggleSelected,
  }),
}));

describe('document selection control', () => {
  it('lists indexed sources and changes selected document IDs', () => {
    render(<MemoryRouter><DocumentPicker /></MemoryRouter>);
    fireEvent.click(screen.getByText(/Nguồn:/));
    fireEvent.click(screen.getByLabelText('handbook.pdf'));
    fireEvent.click(screen.getByLabelText('notes.txt'));
    expect(toggleSelected).toHaveBeenCalledWith('doc-1');
    expect(toggleSelected).toHaveBeenCalledWith('doc-2');
  });
});
