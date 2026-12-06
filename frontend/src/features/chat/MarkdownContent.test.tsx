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
  it('renders common raw math syntax as readable text while preserving code', () => {
    render(<MarkdownContent content={'\\(\\frac{1}{2} \\times 100\\%\\) and `\\frac{1}{2}`'} />);
    expect(screen.getByText(/\(1\) \/ \(2\).*100%/)).toBeInTheDocument();
    expect(screen.getByText('\\frac{1}{2}')).toBeInTheDocument();
  });
  it('supports nested fractions and common math commands', () => {
    render(<MarkdownContent content={'\\(\\frac{1}{\\frac{2}{3}} \\pm \\sqrt{4}\\)'} />);
    expect(screen.getByText(/\(1\) \/ \(\(2\) \/ \(3\)\).*±.*√\(4\)/)).toBeInTheDocument();
  });
  it('leaves unsupported formulas and fenced code intact', () => {
    render(<MarkdownContent content={'\\(\\unknown{1}\\)\n\n```tex\n\\frac{1}{2}\n```'} />);
    expect(screen.getByText('\\(\\unknown{1}\\)')).toBeInTheDocument();
    expect(screen.getByText('\\frac{1}{2}')).toBeInTheDocument();
  });
  it('renders dollar and block math while preserving currency and citations', () => {
    const { container } = render(<MarkdownContent content={'Giá $58,000; phép tính $2^{3} = 8$ [1].\n\n$$\n\\frac{12{,}000}{2{,}000{,}000} = 0.006\\text{ s}\n$$'} />);
    expect(container.textContent).toContain('$58,000');
    expect(container.textContent).toContain('2^(3) = 8 [1]');
    expect(container.textContent).toContain('(12,000) / (2,000,000) = 0.006 s');
    expect(container.textContent).not.toContain('$$');
    expect(container.textContent).not.toContain('\\frac');
  });
  it('preserves code-delimited math and ordinary dollar values', () => {
    const { container } = render(<MarkdownContent content={'Học phí $58,000 và `$$x^2$$`.'} />);
    expect(container.textContent).toContain('$58,000');
    expect(container.textContent).toContain('$$x^2$$');
  });
});
