import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { CitationList } from './CitationList';

describe('citation display', () => {
  it('preserves non-sequential citation ID [2] and its metadata', () => {
    render(<CitationList citations={[{ citation_id: 2, document_id: 'd1', filename: 'guide.pdf', excerpt: 'Nội dung trang 35', page: 35, section: null, chunk_id: 'c2' }]} />);
    expect(screen.getByText('[2] guide.pdf')).toBeInTheDocument();
    expect(screen.getByText('Trang 35')).toBeInTheDocument();
    expect(screen.queryByText('[1] guide.pdf')).not.toBeInTheDocument();
  });
  it('renders no source section when evidence is empty', () => {
    render(<CitationList citations={[]} />);
    expect(screen.queryByLabelText('Nguồn trích dẫn')).not.toBeInTheDocument();
  });
});
