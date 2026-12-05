import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';
import { PreferencesProvider, usePreferences } from './PreferencesProvider';

function Controls() {
  const { theme, setTheme } = usePreferences();
  return <><span>{theme}</span><button onClick={() => setTheme('dark')}>dark</button><button onClick={() => setTheme('light')}>light</button></>;
}

beforeEach(() => { localStorage.clear(); document.documentElement.dataset.theme = 'light'; });

describe('preferences', () => {
  it('persists the selected theme', () => {
    render(<PreferencesProvider><Controls /></PreferencesProvider>);
    fireEvent.click(screen.getByRole('button', { name: 'dark' }));
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(localStorage.getItem('ro-ai-theme')).toBe('dark');
    fireEvent.click(screen.getByRole('button', { name: 'light' }));
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(localStorage.getItem('ro-ai-theme')).toBe('light');
  });
});
