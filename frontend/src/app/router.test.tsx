import { render, screen } from '@testing-library/react';
import { MemoryRouter, Routes, Route, Navigate } from 'react-router-dom';
import { beforeEach, describe, expect, it } from 'vitest';
import { AuthProvider, useAuth } from '../features/auth/AuthProvider';

function Guard() {
  const { user, loading } = useAuth();
  if (loading) return <span>loading</span>;
  return user ? <span>private</span> : <Navigate to="/login" replace />;
}

beforeEach(() => sessionStorage.clear());

describe('protected route', () => {
  it('redirects guests to login', () => {
    render(<AuthProvider><MemoryRouter initialEntries={['/']}><Routes><Route path="/" element={<Guard />} /><Route path="/login" element={<span>login</span>} /></Routes></MemoryRouter></AuthProvider>);
    expect(screen.getByText('login')).toBeInTheDocument();
  });
});
