import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { LoginView } from './App';

describe('login view security messaging', () => {
  it('shows operator-safe fallback messaging when challenge or recovery is not configured', () => {
    const markup = renderToStaticMarkup(
      createElement(LoginView, {
        session: null,
        isSubmitting: false,
        turnstileSiteKey: undefined,
        isRecoveryConfigured: false,
        challengeResetSeed: 0,
        loginMessage: null,
        routeMessage: null,
        readLockoutState: () => ({
          isLocked: false,
          failedAttempts: 3,
          remainingAttemptsUntilLockout: 2,
          isChallengeRequired: true,
          challengeMessage: 'Setelah 3 percobaan gagal, verifikasi keamanan wajib diselesaikan sebelum mencoba login lagi.',
          remainingMs: 0,
          remainingLabel: null,
          message: null,
        }),
        onSubmit: () => undefined,
        onRequestRecovery: vi.fn(async () => ({
          kind: 'unavailable' as const,
          message: 'Fitur kode pemulihan belum diaktifkan operator pada environment web ini.',
        })),
        onVerifyRecovery: vi.fn(async () => ({
          kind: 'unavailable' as const,
          message: 'Verifikasi kode pemulihan belum diaktifkan operator pada environment web ini.',
        })),
        onNavigate: () => undefined,
      }),
    );

    expect(markup).toContain('Turnstile belum diaktifkan operator');
    expect(markup).not.toContain('Fitur kode pemulihan sekali pakai');
    expect(markup).not.toContain('Tidak ada kode bypass statis di frontend');
  });
});
