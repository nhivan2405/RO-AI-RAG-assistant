import { describe, expect, it } from 'vitest';
import { MAX_FILE_SIZE, validateUpload } from './model';

describe('document upload validation', () => {
  it('accepts supported files within configured size', () => {
    expect(validateUpload(new File(['x'], 'notes.TXT'), 0)).toBeNull();
    expect(validateUpload(new File(['# Heading'], 'notes.md'), 0)).toBeNull();
  });
  it('rejects invalid formats, empty files and active-document quota', () => {
    expect(validateUpload(new File(['x'], 'image.png'), 0)).toMatch(/MD/);
    expect(validateUpload(new File([], 'empty.pdf'), 0)).toMatch(/trống/);
    expect(validateUpload(new File(['x'], 'notes.docx'), 1000)).toMatch(/1.000/);
  });
  it('rejects files over 100 MiB', () => {
    const file = new File(['x'], 'large.pdf');
    Object.defineProperty(file, 'size', { value: MAX_FILE_SIZE + 1 });
    expect(validateUpload(file, 0)).toMatch(/100 MiB/);
  });
});
