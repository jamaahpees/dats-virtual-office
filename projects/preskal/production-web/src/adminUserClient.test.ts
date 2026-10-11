import { describe, expect, it, vi } from 'vitest';
import { createAuthSession } from './auth';
import {
  createAdminUser,
  deleteAdminUser,
  editAdminUserData,
  listAdminUsers,
  resetAdminUserPassword,
  updateAdminUserRadius,
} from './adminUserClient';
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

const userSession = createAuthSession(
  {
    id: 'user-1',
    username: 'user001',
    full_name: 'Rina User',
    role: 'user',
    nik_nip: 'user001',
    is_active: true,
    work_lat: null,
    work_lng: null,
    work_radius_meters: 250,
    work_location: 'Embung A',
    jabatan: 'Operator',
    status_pegawai: 'ASN',
  },
  'secret',
);

const bypassAdminSession = createAuthSession(
  {
    id: 'admin-bypass',
    username: 'dumy',
    full_name: 'Tester Admin',
    role: 'admin',
    nik_nip: 'dumy',
    is_active: true,
    work_lat: null,
    work_lng: null,
    work_radius_meters: 250,
    work_location: 'Mode Tester',
    jabatan: 'Tester',
    status_pegawai: 'ASN',
  },
  'dumy',
  { adminSessionToken: 'tester-bypass-admin-session-token' },
);

function createJsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('admin user client', () => {
  it('rejects non-admin sessions before calling RPCs', async () => {
    await expect(
      listAdminUsers({
        config: runtimeConfig,
        session: userSession,
        fetchImpl: vi.fn<typeof fetch>(),
      }),
    ).rejects.toThrow('Sesi admin tidak valid');
  });

  it('rejects tester bypass admin sessions before calling server-backed RPCs', async () => {
    const fetchImpl = vi.fn<typeof fetch>();

    await expect(
      listAdminUsers({
        config: runtimeConfig,
        session: bypassAdminSession,
        fetchImpl,
      }),
    ).rejects.toThrow('Mode tester bypass tidak menyediakan sesi admin server');

    expect(fetchImpl).not.toHaveBeenCalled();
  });

  it('lists users through the token-backed admin_list_users RPC', async () => {
    const fetchImpl = vi.fn<typeof fetch>().mockResolvedValue(
      createJsonResponse([
        {
          id: '1',
          username: '123',
          full_name: 'User Satu',
          role: 'pegawai',
          nik_nip: '123',
          is_active: true,
          work_lat: null,
          work_lng: null,
          work_radius_meters: 200,
          work_location: 'Embung A',
          jabatan: 'Operator',
          status_pegawai: 'ASN',
        },
      ]),
    );

    const users = await listAdminUsers({ config: runtimeConfig, session: adminSession, fetchImpl });

    expect(users).toHaveLength(1);
    expect(users[0]?.role).toBe('user');
    expect(fetchImpl).toHaveBeenCalledWith(
      'https://example.supabase.co/rest/v1/rpc/admin_list_users_by_session',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          p_admin_session_token: 'admin-session-token',
        }),
      }),
    );
  });

  it('rejects list responses that omit explicit account status', async () => {
    const fetchImpl = vi.fn<typeof fetch>().mockResolvedValue(
      createJsonResponse([
        {
          id: '1',
          username: '123',
          full_name: 'User Satu',
          role: 'user',
          nik_nip: '123',
          work_lat: null,
          work_lng: null,
          work_radius_meters: 200,
          work_location: 'Embung A',
          jabatan: 'Operator',
          status_pegawai: 'ASN',
        },
      ]),
    );

    await expect(listAdminUsers({ config: runtimeConfig, session: adminSession, fetchImpl })).rejects.toThrow(
      'is_active',
    );
  });

  it('creates users with the existing business fields only', async () => {
    const fetchImpl = vi.fn<typeof fetch>().mockResolvedValue(
      createJsonResponse([
        {
          username: '9988',
          full_name: 'Admin Baru',
          role: 'admin',
          nik_nip: '9988',
          work_lat: -3.3,
          work_lng: 117.6,
          work_radius_meters: 300,
          employee_type: 'Admin Operasional',
          identity_type: 'nik',
          work_location: 'Kantor B',
          snvt: '',
        },
      ]),
    );

    const user = await createAdminUser(
      { config: runtimeConfig, session: adminSession, fetchImpl },
      {
        p_username: '9988',
        p_password: 'abcd',
        p_full_name: 'Admin Baru',
        p_nik_nip: '9988',
        p_role: 'admin',
        p_work_lat: -3.3,
        p_work_lng: 117.6,
        p_work_radius_meters: 300,
        p_employee_type: 'Admin Operasional',
        p_work_location: 'Kantor B',
      },
    );

    expect(user.username).toBe('9988');
    expect(user.jabatan).toBe('Admin Operasional');
    expect(user.employee_type).toBe('Admin Operasional');
    expect(user.is_active).toBe(true);
    expect(fetchImpl).toHaveBeenCalledWith(
      'https://example.supabase.co/rest/v1/rpc/admin_create_user_by_session',
      expect.objectContaining({
        body: JSON.stringify({
          p_admin_session_token: 'admin-session-token',
          p_username: '9988',
          p_password: 'abcd',
          p_full_name: 'Admin Baru',
          p_nik_nip: '9988',
          p_role: 'admin',
          p_work_lat: -3.3,
          p_work_lng: 117.6,
          p_work_radius_meters: 300,
          p_employee_type: 'Admin Operasional',
          p_work_location: 'Kantor B',
        }),
      }),
    );
  });

  it('updates user data and radius using their existing RPC contracts', async () => {
    const fetchImpl = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(
        createJsonResponse({
          username: '4455',
          full_name: 'User Tiga',
          role: 'user',
          nik_nip: '4455-baru',
          work_lat: null,
          work_lng: null,
          work_radius_meters: 200,
          employee_type: 'Pengawas',
          identity_type: 'nik',
          work_location: 'Embung B',
          snvt: '',
        }),
      )
      .mockResolvedValueOnce(
        createJsonResponse({
          username: '4455',
          full_name: 'User Tiga',
          role: 'user',
          nik_nip: '4455-baru',
          work_lat: -3.31,
          work_lng: 117.59,
          work_radius_meters: 450,
          employee_type: 'Pengawas',
          identity_type: 'nik',
          work_location: 'Embung B',
          snvt: '',
        }),
      );

    const updatedUser = await editAdminUserData(
      { config: runtimeConfig, session: adminSession, fetchImpl },
      {
        p_target_username: '4455',
        p_new_nik_nip: '4455-baru',
        p_new_jabatan: 'Pengawas',
        p_new_work_location: 'Embung B',
      },
    );

    const updatedRadiusUser = await updateAdminUserRadius(
      { config: runtimeConfig, session: adminSession, fetchImpl },
      {
        p_target_username: '4455',
        p_work_lat: -3.31,
        p_work_lng: 117.59,
        p_work_radius_meters: 450,
      },
    );

    expect(updatedUser.jabatan).toBe('Pengawas');
    expect(updatedRadiusUser.identity_type).toBe('nik');

    expect(fetchImpl).toHaveBeenNthCalledWith(
      1,
      'https://example.supabase.co/rest/v1/rpc/admin_edit_user_data_by_session',
      expect.objectContaining({
        body: JSON.stringify({
          p_admin_session_token: 'admin-session-token',
          p_target_username: '4455',
          p_new_nik_nip: '4455-baru',
          p_new_jabatan: 'Pengawas',
          p_new_work_location: 'Embung B',
        }),
      }),
    );

    expect(fetchImpl).toHaveBeenNthCalledWith(
      2,
      'https://example.supabase.co/rest/v1/rpc/admin_update_user_radius_by_session',
      expect.objectContaining({
        body: JSON.stringify({
          p_admin_session_token: 'admin-session-token',
          p_target_username: '4455',
          p_work_lat: -3.31,
          p_work_lng: 117.59,
          p_work_radius_meters: 450,
        }),
      }),
    );
  });

  it('resets passwords and deletes users via the admin RPCs', async () => {
    const fetchImpl = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(
        createJsonResponse({
          username: '7766',
          full_name: 'User Empat',
          role: 'user',
          nik_nip: '7766',
          work_lat: null,
          work_lng: null,
          work_radius_meters: 200,
          employee_type: 'Operator',
          identity_type: 'nik',
          work_location: 'Embung C',
          snvt: '',
        }),
      )
      .mockResolvedValueOnce(createJsonResponse(null));

    const resetUser = await resetAdminUserPassword(
      { config: runtimeConfig, session: adminSession, fetchImpl },
      {
        p_target_username: '7766',
        p_new_password: 'baru1234',
      },
    );

    expect(resetUser.jabatan).toBe('Operator');

    await deleteAdminUser(
      { config: runtimeConfig, session: adminSession, fetchImpl },
      { p_target_username: '7766' },
    );

    expect(fetchImpl).toHaveBeenNthCalledWith(
      1,
      'https://example.supabase.co/rest/v1/rpc/admin_reset_user_password_by_session',
      expect.objectContaining({
        body: JSON.stringify({
          p_admin_session_token: 'admin-session-token',
          p_target_username: '7766',
          p_new_password: 'baru1234',
        }),
      }),
    );

    expect(fetchImpl).toHaveBeenNthCalledWith(
      2,
      'https://example.supabase.co/rest/v1/rpc/admin_delete_user_by_session',
      expect.objectContaining({
        body: JSON.stringify({
          p_admin_session_token: 'admin-session-token',
          p_target_username: '7766',
        }),
      }),
    );
  });

  it('normalizes mutation responses that omit legacy list fields', async () => {
    const fetchImpl = vi.fn<typeof fetch>().mockResolvedValue(
      createJsonResponse({
        username: '5577',
        full_name: 'Pegawai Lima',
        role: 'pegawai',
        nik_nip: '5577',
        work_lat: -3.12,
        work_lng: 117.45,
        work_radius_meters: 250,
        employee_type: 'NON ASN',
        identity_type: 'nik',
        work_location: 'Embung D',
        snvt: 'OPSDA Kalimantan V',
      }),
    );

    const user = await updateAdminUserRadius(
      { config: runtimeConfig, session: adminSession, fetchImpl },
      {
        p_target_username: '5577',
        p_work_lat: -3.12,
        p_work_lng: 117.45,
        p_work_radius_meters: 250,
      },
    );

    expect(user.id).toBe('5577');
    expect(user.role).toBe('user');
    expect(user.jabatan).toBe('NON ASN');
    expect(user.status_pegawai).toBe('');
    expect(user.snvt).toBe('OPSDA Kalimantan V');
  });
});
