import { describe, expect, it, vi } from 'vitest';
import { requestRecoveryCode, verifyRecoveryCode } from './recoveryClient';

const runtimeConfig = {
  n8n: {
    attendanceWebhookUrl: 'https://example.local/webhook/preskalv-attendance',
    attendanceBasicAuthUsername: 'preskal_app',
    attendanceBasicAuthPassword: 'SecurePreskal2026',
    loginWebhookUrl: 'https://example.local/webhook/auth-login',
    loginBasicAuthUsername: 'preskal-web',
    loginBasicAuthPassword: 'super-secret-password',
  },
  supabase: {
    url: 'https://project-ref.supabase.co',
    publishableKey: 'sb_publishable_example',
  },
  recoveryCodeRequestWebhookUrl: 'https://example.local/webhook/auth-recovery-request',
  recoveryCodeVerifyWebhookUrl: 'https://example.local/webhook/auth-recovery-verify',
} as const;

describe('recovery client', () => {
  it('requests a server-issued recovery code with ttl metadata', async () => {
    const fetchImpl = vi.fn(async () =>
      new Response(
        JSON.stringify({
          success: true,
          recovery_request_id: 'req-123',
          expires_in_seconds: 300,
          destination_hint: 'WhatsApp ***1234',
          message: 'Kode pemulihan dikirim ke kanal operator.',
        }),
        { status: 200 },
      ),
    );

    const result = await requestRecoveryCode(
      {
        config: runtimeConfig,
        fetchImpl: fetchImpl as typeof fetch,
      },
      { username: '1234567890' },
    );

    expect(result).toEqual({
      kind: 'issued',
      requestId: 'req-123',
      expiresInSeconds: 300,
      destinationHint: 'WhatsApp ***1234',
      message: 'Kode pemulihan dikirim ke kanal operator.',
    });
    expect(fetchImpl).toHaveBeenCalledWith(
      runtimeConfig.recoveryCodeRequestWebhookUrl,
      expect.objectContaining({ method: 'POST' }),
    );
  });

  it('verifies a one-time recovery code only through the backend contract', async () => {
    const fetchImpl = vi.fn(async () =>
      new Response(
        JSON.stringify({
          success: true,
          recovery_request_id: 'req-123',
          verified: true,
          message: 'Kode pemulihan valid. Lanjutkan pemulihan akses akun.',
        }),
        { status: 200 },
      ),
    );

    const result = await verifyRecoveryCode(
      {
        config: runtimeConfig,
        fetchImpl: fetchImpl as typeof fetch,
      },
      {
        username: '1234567890',
        recoveryRequestId: 'req-123',
        recoveryCode: '928173',
      },
    );

    expect(result).toEqual({
      kind: 'verified',
      requestId: 'req-123',
      message: 'Kode pemulihan valid. Lanjutkan pemulihan akses akun.',
    });
  });

  it('returns an operator warning when recovery endpoints are not configured', async () => {
    const result = await requestRecoveryCode(
      {
        config: {
          ...runtimeConfig,
          recoveryCodeRequestWebhookUrl: undefined,
          recoveryCodeVerifyWebhookUrl: undefined,
        },
      },
      { username: '1234567890' },
    );

    expect(result).toEqual({
      kind: 'unavailable',
      message: 'Fitur kode pemulihan belum diaktifkan operator pada environment web ini.',
    });
  });
});
