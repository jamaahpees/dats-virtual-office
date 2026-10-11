import { describe, expect, it } from 'vitest';
import { getPublicRuntimeSummary, loadRuntimeConfig, resolveRuntimeConfig } from './runtimeConfig';

const validEnv = {
  VITE_N8N_ATTENDANCE_WEBHOOK_URL: 'https://example-n8n.local/webhook/preskalv-attendance',
  VITE_N8N_LOGIN_WEBHOOK_URL: 'https://example-n8n.local/webhook/auth-login',
  VITE_N8N_LOGIN_BASIC_AUTH_USERNAME: 'preskal-web',
  VITE_N8N_LOGIN_BASIC_AUTH_PASSWORD: 'super-secret-password',
  VITE_SUPABASE_URL: 'https://project-ref.supabase.co',
  VITE_SUPABASE_PUBLISHABLE_KEY: 'sb_publishable_example',
} satisfies Record<string, string>;

describe('runtimeConfig', () => {
  it('loads the required web runtime configuration from env values', () => {
    const runtimeConfig = loadRuntimeConfig(validEnv);

    expect(runtimeConfig.n8n.loginWebhookUrl).toBe(validEnv.VITE_N8N_LOGIN_WEBHOOK_URL);
    expect(runtimeConfig.n8n.attendanceWebhookUrl).toBe(validEnv.VITE_N8N_ATTENDANCE_WEBHOOK_URL);
    expect(runtimeConfig.n8n.attendanceBasicAuthUsername).toBe(validEnv.VITE_N8N_LOGIN_BASIC_AUTH_USERNAME);
    expect(runtimeConfig.n8n.attendanceBasicAuthPassword).toBe(validEnv.VITE_N8N_LOGIN_BASIC_AUTH_PASSWORD);
    expect(runtimeConfig.n8n.loginBasicAuthUsername).toBe(validEnv.VITE_N8N_LOGIN_BASIC_AUTH_USERNAME);
    expect(runtimeConfig.n8n.loginBasicAuthPassword).toBe(validEnv.VITE_N8N_LOGIN_BASIC_AUTH_PASSWORD);
    expect(runtimeConfig.supabase.url).toBe(validEnv.VITE_SUPABASE_URL);
    expect(runtimeConfig.supabase.publishableKey).toBe(validEnv.VITE_SUPABASE_PUBLISHABLE_KEY);
    expect(getPublicRuntimeSummary(runtimeConfig)).toEqual({
      attendanceWebhookUrl: validEnv.VITE_N8N_ATTENDANCE_WEBHOOK_URL,
      loginWebhookUrl: validEnv.VITE_N8N_LOGIN_WEBHOOK_URL,
      supabaseUrl: validEnv.VITE_SUPABASE_URL,
    });
  });

  it('rejects startup when a required env value is missing', () => {
    expect(() =>
      resolveRuntimeConfig({
        ...validEnv,
        VITE_SUPABASE_PUBLISHABLE_KEY: '  ',
      }),
    ).toThrowError(
      'Missing required web runtime configuration: VITE_SUPABASE_PUBLISHABLE_KEY. Copy web/.env.example and provide the missing value.',
    );
  });

  it('prefers dedicated attendance basic auth values when provided', () => {
    const runtimeConfig = loadRuntimeConfig({
      ...validEnv,
      VITE_N8N_ATTENDANCE_BASIC_AUTH_USERNAME: 'attendance-user',
      VITE_N8N_ATTENDANCE_BASIC_AUTH_PASSWORD: 'attendance-password',
    });

    expect(runtimeConfig.n8n.attendanceBasicAuthUsername).toBe('attendance-user');
    expect(runtimeConfig.n8n.attendanceBasicAuthPassword).toBe('attendance-password');
  });

  it('loads optional turnstile and recovery webhook values when present', () => {
    const runtimeConfig = loadRuntimeConfig({
      ...validEnv,
      VITE_TURNSTILE_SITE_KEY: '1x00000000000000000000AA',
      VITE_N8N_RECOVERY_REQUEST_WEBHOOK_URL: 'https://example-n8n.local/webhook/auth-recovery-request',
      VITE_N8N_RECOVERY_VERIFY_WEBHOOK_URL: 'https://example-n8n.local/webhook/auth-recovery-verify',
    });

    expect(runtimeConfig.turnstileSiteKey).toBe('1x00000000000000000000AA');
    expect(runtimeConfig.recoveryCodeRequestWebhookUrl).toBe(
      'https://example-n8n.local/webhook/auth-recovery-request',
    );
    expect(runtimeConfig.recoveryCodeVerifyWebhookUrl).toBe(
      'https://example-n8n.local/webhook/auth-recovery-verify',
    );
  });
});
