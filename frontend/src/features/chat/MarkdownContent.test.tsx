import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { MarkdownContent } from './MarkdownContent';

describe('safe markdown', () => {
  it('renders headings, tables, lists and code', () => {
    render(<MarkdownContent content={'# Tiêu đề\n\n| Cột | Giá trị |\n| --- | --- |\n| A | 1 |\n\n- Mục\n\n`code`'} />);
    expect(screen.getByRole('heading', { name: 'Tiêu đề' })).toBeInTheDocument();
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.getByText('Mục')).toBeInTheDocument();
    expect(screen.getByText('code')).toBeInTheDocument();
  });
  it('does not execute raw HTML or display remote images', () => {
    const { container } = render(<MarkdownContent content={'<script>alert(1)</script>\n\n![remote](https://example.com/a.png)\n\n[bad](javascript:alert(1))'} />);
    expect(container.querySelector('script')).toBeNull();
    expect(container.querySelector('img')).toBeNull();
    expect(container.querySelector('a')).toBeNull();
  });
});
