import { describe, expect, it, vi } from 'vitest';
import { createAuthSession } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import { defaultWebFaceConfidenceThresholdPercent } from './faceValidationSettings';
import {
  fetchFaceValidationSettings,
  updateFaceValidationSettings,
} from './faceValidationSettingsClient';

const runtimeConfig: RuntimeConfig = {
  n8n: {
    attendanceWebhookUrl: 'https://example.local/webhook/preskalv-attendance',
    attendanceBasicAuthUsername: 'basic-user',
    attendanceBasicAuthPassword: 'basic-pass',
    loginWebhookUrl: 'https://example.local/webhook/auth-login',
    loginBasicAuthUsername: 'basic-user',
    loginBasicAuthPassword: 'basic-pass',
  },
  supabase: {
    url: 'https://example.supabase.co',
    publishableKey: 'sb-publishable-key',
  },
};

const adminSession = createAuthSession(
  {
    id: 'admin-1',
    username: 'admin001',
    full_name: 'Dewi Admin',
    role: 'admin',
    nik_nip: 'admin001',
    is_active: true,
    work_lat: null,
    work_lng: null,
    work_radius_meters: 500,
    work_location: 'Kantor Utama',
    jabatan: 'Admin',
    status_pegawai: 'ASN',
  },
  'super-secret',
  { adminSessionToken: 'admin-session-token' },
);

function createJsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('face validation settings client', () => {
  it('reads public face validation settings through the RPC', async () => {
    const fetchImpl = vi.fn<typeof fetch>().mockResolvedValue(
      createJsonResponse({ minimum_quality_score_percent: 72 }),
    );

    const settings = await fetchFaceValidationSettings({
      config: runtimeConfig,
      fetchImpl,
    });

    expect(settings.minimumConfidencePercent).toBe(72);
    expect(fetchImpl).toHaveBeenCalledWith(
      'https://example.supabase.co/rest/v1/rpc/app_get_face_validation_settings',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({}),
      }),
    );
  });

  it('falls back to the default confidence when the public RPC is missing in Supabase', async () => {
    const fetchImpl = vi.fn<typeof fetch>().mockResolvedValue(
      createJsonResponse(
        {
          code: 'PGRST202',
          message:
            'Could not find the function public.app_get_face_validation_settings() in the schema cache',
        },
        404,
      ),
    );

    const settings = await fetchFaceValidationSettings({
      config: runtimeConfig,
      fetchImpl,
    });

    expect(settings.minimumConfidencePercent).toBe(defaultWebFaceConfidenceThresholdPercent);
  });

  it('updates face validation settings through the admin RPC', async () => {
    const fetchImpl = vi.fn<typeof fetch>().mockResolvedValue(
      createJsonResponse({ minimum_quality_score_percent: 68 }),
    );

    const settings = await updateFaceValidationSettings(
      {
        config: runtimeConfig,
        session: adminSession,
        fetchImpl,
      },
      68,
    );

    expect(settings.minimumConfidencePercent).toBe(68);
    expect(fetchImpl).toHaveBeenCalledWith(
      'https://example.supabase.co/rest/v1/rpc/admin_update_face_validation_settings_by_session',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          p_admin_session_token: 'admin-session-token',
          p_minimum_quality_score_percent: 68,
        }),
      }),
    );
  });
});
