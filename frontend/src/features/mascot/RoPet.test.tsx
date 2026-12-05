import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { RoPet, type PetState } from './RoPet';

describe('RoPet', () => {
  it.each<PetState>(['welcome', 'idle', 'thinking', 'reading', 'success', 'error', 'sleep'])('renders accessible %s state', state => {
    render(<RoPet state={state} />);
    expect(screen.getByRole('img')).toHaveAttribute('aria-label');
  });
});
