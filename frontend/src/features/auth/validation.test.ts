import { describe, expect, it } from 'vitest';
import { validateEmail, validatePassword } from './validation';

describe('auth validation', () => {
  it('rejects invalid email and short password', () => {
    expect(validateEmail('student')).toBeTruthy();
    expect(validatePassword('short')).toBeTruthy();
  });
  it('accepts valid credentials', () => {
    expect(validateEmail('student@example.edu')).toBeNull();
    expect(validatePassword('long-password')).toBeNull();
  });
});
