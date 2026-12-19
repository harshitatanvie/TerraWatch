import { describe, expect, it, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { LoginPage } from '../pages/LoginPage';
import { AuthProvider } from '../contexts/AuthContext';
import { LegalDisclaimerBanner, RiskBadge, StatusBadge } from '../components/UI';
import { formatArea, formatBytes, humanizeLabel } from '../utils/format';

vi.mock('../services/api', () => ({
  TOKEN_KEY: 'tw_access_token',
  REFRESH_KEY: 'tw_refresh_token',
  api: {
    get: vi.fn().mockRejectedValue(new Error('No token')),
    post: vi.fn(),
  },
  extractApiError: (_e: unknown, fb = 'Error') => fb,
}));

describe('TerraWatch UI utilities and badges', () => {
  it('formats square metres and hectares accurately', () => {
    expect(formatArea(250)).toBe('250 m²');
    expect(formatArea(45000)).toBe('4.50 ha');
    expect(formatBytes(2048)).toBe('2.0 KB');
    expect(humanizeLabel('VERIFICATION_REQUIRED')).toBe('Verification Required');
  });

  it('renders risk badge, status badge, and legal disclaimer', () => {
    render(
      <div>
        <RiskBadge category="CRITICAL" score={87.4} />
        <StatusBadge status="UNDER_REVIEW" />
        <LegalDisclaimerBanner />
      </div>
    );
    expect(screen.getByText(/87.4 · CRITICAL/)).toBeInTheDocument();
    expect(screen.getByText(/Under Review/)).toBeInTheDocument();
    expect(screen.getByText(/never legal proof/i)).toBeInTheDocument();
  });
});

describe('LoginPage validation & quick-fill', () => {
  it('shows validation errors on empty submit and supports demo quick fill', async () => {
    render(
      <AuthProvider>
        <BrowserRouter>
          <LoginPage />
        </BrowserRouter>
      </AuthProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));
    await waitFor(() => {
      expect(screen.getByText(/valid email/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /land officer/i }));
    expect(screen.getByLabelText(/official email/i)).toHaveValue('officer@terrawatch.demo');
  });
});
