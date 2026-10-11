import { describe, expect, it, vi } from 'vitest';
import { createAuthSession } from './auth';
import {
  fetchAdminSpecialAttendanceRequests,
  reviewSpecialAttendanceRequest,
  reviewSpecialAttendanceRequestWithMoveWebhook,
} from './specialAttendanceService';
import type { RuntimeConfig } from './config/runtimeConfig';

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
    full_name: 'Admin User',
    role: 'admin',
    nik_nip: 'admin001',
    is_active: true,
    work_lat: null,
    work_lng: null,
    work_radius_meters: 250,
    work_location: 'Kantor Pusat',
    jabatan: 'Admin',
    status_pegawai: 'ASN',
  },
  'admin-secret',
  { adminSessionToken: 'admin-session-token' },
);

function createResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      'Content-Type': 'application/json',
    },
  });
}

describe('special attendance admin service', () => {
  it('fetches the admin review queue with admin credentials', async () => {
    const fetchImpl = vi.fn(async () =>
      createResponse([
        {
          requester_identity: '1234567890',
          requester_name: 'Rina User',
          type: 'izin',
          selected_date: '2026-05-06',
          end_date: null,
          attendance_time: '08:00:00',
          keterangan: 'Pribadi',
          attachment_image_path: 'izin.jpg',
          attachment_url: null,
          review_status: 'pending',
          reject_reason: null,
          created_at: '2026-05-06T00:00:00.000Z',
          updated_at: '2026-05-06T00:00:00.000Z',
        },
      ]),
    );

    const result = await fetchAdminSpecialAttendanceRequests({ config: runtimeConfig, session: adminSession, fetchImpl });

    expect(fetchImpl).toHaveBeenCalledWith(
      'https://example.supabase.co/rest/v1/rpc/admin_list_special_attendance_requests_by_session',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          p_admin_session_token: 'admin-session-token',
        }),
      }),
    );
    expect(result).toHaveLength(1);
    expect(result[0]?.review_status).toBe('pending');
  });

  it('approves a pending request and returns the updated record', async () => {
    const fetchImpl = vi.fn(async () =>
      createResponse({
        requester_identity: '1234567890',
        requester_name: 'Rina User',
        type: 'izin',
        selected_date: '2026-05-06',
        end_date: null,
        attendance_time: '08:00:00',
        keterangan: 'Pribadi',
        attachment_image_path: 'izin.jpg',
        attachment_url: null,
        review_status: 'approved',
        reject_reason: null,
        created_at: '2026-05-06T00:00:00.000Z',
        updated_at: '2026-05-06T00:00:00.000Z',
      }),
    );

    const result = await reviewSpecialAttendanceRequest(
      { config: runtimeConfig, session: adminSession, fetchImpl },
      {
        p_requester_identity: '1234567890',
        p_type: 'izin',
        p_selected_date: '2026-05-06',
        p_review_status: 'approved',
        p_reject_reason: null,
      },
    );

    expect(fetchImpl).toHaveBeenCalledWith(
      'https://example.supabase.co/rest/v1/rpc/admin_review_special_attendance_request_by_session',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          p_admin_session_token: 'admin-session-token',
          p_requester_identity: '1234567890',
          p_type: 'izin',
          p_selected_date: '2026-05-06',
          p_review_status: 'approved',
          p_reject_reason: null,
        }),
      }),
    );
    expect(result.review_status).toBe('approved');
  });

  it('fires the move webhook after approve with the derived webhook path and review metadata', async () => {
    const fetchImpl = vi
      .fn()
      .mockResolvedValueOnce(
        createResponse({
          requester_identity: '1234567890',
          requester_name: 'Rina User',
          type: 'izin',
          selected_date: '2026-05-06',
          end_date: null,
          attendance_time: '08:00:00',
          keterangan: 'Pribadi',
          attachment_image_path: 'izin.jpg',
          attachment_url: 'https://drive.google.com/file/d/example/view',
          review_status: 'approved',
          reject_reason: null,
          created_at: '2026-05-06T00:00:00.000Z',
          updated_at: '2026-05-06T00:00:00.000Z',
        }),
      )
      .mockResolvedValueOnce(createResponse({ success: true }));

    const result = await reviewSpecialAttendanceRequestWithMoveWebhook(
      { config: runtimeConfig, session: adminSession, fetchImpl },
      {
        p_requester_identity: '1234567890',
        p_type: 'izin',
        p_selected_date: '2026-05-06',
        p_review_status: 'approved',
        p_reject_reason: null,
      },
    );

    expect(fetchImpl).toHaveBeenNthCalledWith(
      2,
      'https://example.local/webhook/preskalv-move-approved',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          action: 'approve',
          attachment_url: 'https://drive.google.com/file/d/example/view',
          requester_identity: '1234567890',
          requester_name: 'Rina User',
          type: 'izin',
          selected_date: '2026-05-06',
          end_date: null,
          review_status: 'approved',
          reject_reason: null,
        }),
      }),
    );
    expect(result.review_status).toBe('approved');
  });

  it('fires the move webhook after reject and keeps the review result when the webhook fails', async () => {
    const fetchImpl = vi
      .fn()
      .mockResolvedValueOnce(
        createResponse({
          requester_identity: '1234567890',
          requester_name: null,
          type: 'cuti',
          selected_date: '2026-05-07',
          end_date: null,
          attendance_time: '08:00:00',
          keterangan: 'Cuti tahunan',
          attachment_image_path: 'cuti.jpg',
          attachment_url: null,
          review_status: 'rejected',
          reject_reason: 'Dokumen belum lengkap',
          created_at: '2026-05-07T00:00:00.000Z',
          updated_at: '2026-05-07T00:00:00.000Z',
        }),
      )
      .mockRejectedValueOnce(new Error('network down'));

    await expect(
      reviewSpecialAttendanceRequestWithMoveWebhook(
        { config: runtimeConfig, session: adminSession, fetchImpl },
        {
          p_requester_identity: '1234567890',
          p_type: 'cuti',
          p_selected_date: '2026-05-07',
          p_review_status: 'rejected',
          p_reject_reason: 'Dokumen belum lengkap',
        },
      ),
    ).resolves.toMatchObject({
      review_status: 'rejected',
      reject_reason: 'Dokumen belum lengkap',
    });

    expect(fetchImpl).toHaveBeenNthCalledWith(
      2,
      'https://example.local/webhook/preskalv-move-approved',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          action: 'reject',
          attachment_url: '',
          requester_identity: '1234567890',
          requester_name: '1234567890',
          type: 'cuti',
          selected_date: '2026-05-07',
          end_date: null,
          review_status: 'rejected',
          reject_reason: 'Dokumen belum lengkap',
        }),
      }),
    );
  });

  it('rejects blank reject reasons before calling the RPC', async () => {
    const fetchImpl = vi.fn(async () => createResponse({}));

    await expect(
      reviewSpecialAttendanceRequest(
        { config: runtimeConfig, session: adminSession, fetchImpl },
        {
          p_requester_identity: '1234567890',
          p_type: 'sakit',
          p_selected_date: '2026-05-07',
          p_review_status: 'rejected',
          p_reject_reason: '   ',
        },
      ),
    ).rejects.toThrow('Reject reason is required when review status is rejected.');
  });

  it('surfaces invalid review responses as service errors', async () => {
    const fetchImpl = vi.fn(async () =>
      new Response(JSON.stringify({ message: 'Pengajuan sudah diproses.' }), {
        status: 400,
        headers: { 'Content-Type': 'application/json' },
      }),
    );

    await expect(
      reviewSpecialAttendanceRequest(
        { config: runtimeConfig, session: adminSession, fetchImpl },
        {
          p_requester_identity: '1234567890',
          p_type: 'cuti',
          p_selected_date: '2026-05-08',
          p_review_status: 'approved',
          p_reject_reason: null,
        },
      ),
    ).rejects.toThrow('Pengajuan sudah diproses.');
  });
});
