import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AccountMenu } from './AccountMenu';
import { PreferencesProvider } from './PreferencesProvider';

vi.mock('../auth/AuthProvider', () => ({ useAuth: () => ({ user: { email: 'student@example.edu' }, logout: vi.fn() }) }));
beforeEach(() => localStorage.clear());

describe('account menu', () => {
  it('keeps theme controls in account menu', () => {
    render(<PreferencesProvider><AccountMenu /></PreferencesProvider>);
    fireEvent.click(screen.getByText('Tài khoản'));
    fireEvent.click(screen.getByRole('button', { name: 'Tối' }));
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(screen.getByText('student@example.edu')).toBeInTheDocument();
  });
});
