import { buildAdminSessionRpcParams, type AuthSessionSnapshot } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import {
  adminContract,
  buildAdminAssignUserWorkLocationBatchRpcParams,
  buildAdminCreateUserRpcParams,
  buildAdminDeleteLocationRadiusPresetRpcParams,
  buildAdminDeleteUserWorkLocationRpcParams,
  buildAdminListEmployeeAttendanceStatusRpcParams,
  buildAdminListUserWorkLocationsRpcParams,
  buildAdminLocationRadiusPresetRpcParams,
  buildAdminUpsertUserWorkLocationRpcParams,
  buildAdminDeleteUserRpcParams,
  buildAdminEditUserDataRpcParams,
  buildAdminListUsersRpcParams,
  buildAdminResetUserPasswordRpcParams,
  buildAdminUpdateUserRadiusRpcParams,
  parseAdminAssignUserWorkLocationBatchResponse,
  parseAdminListEmployeeAttendanceStatusResponse,
  parseAdminListLocationRadiusPresetsResponse,
  parseAdminListUserWorkLocationsResponse,
  parseAdminListUsersResponse,
  parseAdminUserMutationResponse,
  parseAdminPreviewUsersResult,
  parseAdminApplyDispensasiResponse,
  parseAdminPreviewFixAttendanceDataResult,
  parseAdminApplyFixAttendanceDataResult,
  parseAdminCleanerPreviewResult,
  parseAdminCleanerExecuteResult,
  parseAdminSetAttendanceDetailResult,
  parseAdminBatchSaResponse,
  type AdminBatchAssignUserWorkLocationResult,
  type AdminEmployeeAttendanceStatusRecord,
  type AdminLocationRadiusPresetRecord,
  type AdminUserWorkLocationRecord,
  type AdminCreateUserRpcParams,
  type AdminEditUserDataRpcParams,
  type AdminUpdateUserRadiusRpcParams,
  type AdminPreviewUsersResult,
  type AdminApplyDispensasiResultRow,
  type AdminPreviewFixAttendanceDataResult,
  type AdminApplyFixAttendanceDataResult,
  type AdminCleanerPreviewResult,
  type AdminCleanerExecuteResult,
  type AdminSetAttendanceDetailResult,
  type AdminBatchSaResultRow,
  type AppUserRecord,
} from './contracts';

export const minWorkRadiusMeters = 50;
export const maxWorkRadiusMeters = 50000;

export interface AdminUserClientDependencies {
  config: RuntimeConfig;
  session: AuthSessionSnapshot;
  fetchImpl?: typeof fetch;
}

async function parseRpcResponse(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

async function callAdminRpc<T>(
  dependencies: AdminUserClientDependencies,
  rpcName: string,
  params: object,
): Promise<T> {
  const fetcher = dependencies.fetchImpl ?? globalThis.fetch.bind(globalThis);
  const url = `${dependencies.config.supabase.url}/rest/v1/rpc/${rpcName}`;
  const startTime = performance.now();
  const requestId = `rpc-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

  console.log(`[RPC:${requestId}] ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━`);
  console.log(`[RPC:${requestId}] ▶ CALL: ${rpcName}`);
  console.log(`[RPC:${requestId}] ▶ URL: ${url}`);
  console.log(`[RPC:${requestId}] ▶ PARAMS:`, JSON.stringify(params, null, 2));

  try {
    const response = await fetcher(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Content-Profile': 'preskal_new',
        apikey: dependencies.config.supabase.publishableKey,
        Authorization: `Bearer ${dependencies.config.supabase.publishableKey}`,
      },
      body: JSON.stringify(params),
    });

    const elapsedMs = Math.round(performance.now() - startTime);
    console.log(`[RPC:${requestId}] ◀ RESPONSE: ${response.status} ${response.statusText} (${elapsedMs}ms)`);

    if (!response.ok) {
      const body = await parseRpcResponse(response);
      const message =
        body && typeof body === 'object' && 'message' in body && typeof body.message === 'string'
          ? body.message.trim()
          : '';

      console.error(`[RPC:${requestId}] ✖ FAILED: ${rpcName}`);
      console.error(`[RPC:${requestId}] ✖ ERROR MESSAGE: ${message || '(empty)'}`);
      console.error(`[RPC:${requestId}] ✖ ERROR BODY:`, body);
      console.log(`[RPC:${requestId}] ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━`);

      throw new Error(message || `RPC ${rpcName} gagal dijalankan.`);
    }

    const data = await parseRpcResponse(response);
    console.log(`[RPC:${requestId}] ✓ SUCCESS: ${rpcName}`);
    console.log(`[RPC:${requestId}] ✓ DATA:`, JSON.stringify(data, null, 2));
    console.log(`[RPC:${requestId}] ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━`);

    return data as T;
  } catch (err) {
    const elapsedMs = Math.round(performance.now() - startTime);
    console.error(`[RPC:${requestId}] ✖ EXCEPTION after ${elapsedMs}ms:`, err);
    console.log(`[RPC:${requestId}] ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━`);
    throw err;
  }
}

export function isValidWorkRadius(radius: number) {
  return Number.isInteger(radius) && radius >= minWorkRadiusMeters && radius <= maxWorkRadiusMeters;
}

export function normalizeOptionalCoordinate(value: string): number | null {
  const trimmed = value.trim();
  if (!trimmed) {
    return null;
  }

  const parsed = Number(trimmed);
  return Number.isFinite(parsed) ? parsed : null;
}

export async function listAdminUsers(
  dependencies: AdminUserClientDependencies,
): Promise<AppUserRecord[]> {
  const params = buildAdminListUsersRpcParams(buildAdminSessionRpcParams(dependencies.session));
  const response = await callAdminRpc<unknown>(dependencies, adminContract.listUsersRpc, params);
  return parseAdminListUsersResponse(response);
}

export async function listAdminEmployeeAttendanceStatus(
  dependencies: AdminUserClientDependencies,
): Promise<AdminEmployeeAttendanceStatusRecord[]> {
  const params = buildAdminListEmployeeAttendanceStatusRpcParams(
    buildAdminSessionRpcParams(dependencies.session),
  );
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.listEmployeeAttendanceStatusRpc,
    params,
  );
  return parseAdminListEmployeeAttendanceStatusResponse(response);
}

export async function listAdminAttendanceRecordsByDateRange(
  dependencies: AdminUserClientDependencies,
  startDate: string,
  endDate: string,
): Promise<AdminEmployeeAttendanceStatusRecord[]> {
  const params = {
    ...buildAdminSessionRpcParams(dependencies.session),
    p_start_date: startDate,
    p_end_date: endDate,
  };
  const response = await callAdminRpc<unknown>(
    dependencies,
    'pn_admin_list_attendance_records_by_date_range',
    params,
  );
  return parseAdminListEmployeeAttendanceStatusResponse(response);
}

export interface InstitutionSettings {
  instansi_name: string;
  logo_url: string | null;
  signer_name: string;
  signer_role: string;
  signer_signature_url: string | null;
}

export async function getInstitutionSettings(
  dependencies: { config: RuntimeConfig; fetchImpl?: typeof fetch },
): Promise<InstitutionSettings> {
  const fetcher = dependencies.fetchImpl ?? globalThis.fetch.bind(globalThis);
  
  try {
    const response = await fetcher(
      `${dependencies.config.supabase.url}/rest/v1/rpc/pn_get_institution_settings`,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Content-Profile': 'preskal_new',
          apikey: dependencies.config.supabase.publishableKey,
          Authorization: `Bearer ${dependencies.config.supabase.publishableKey}`,
        },
        body: JSON.stringify({}),
      },
    );
    
    if (!response.ok) {
      return {
        instansi_name: 'Balai Wilayah Sungai Kalimantan V',
        logo_url: null,
        signer_name: '',
        signer_role: 'Kepala Bagian HRD',
        signer_signature_url: null,
      };
    }
    
    const data = (await response.json()) as Record<string, unknown>;
    return {
      instansi_name: (data.instansi_name as string) ?? 'Balai Wilayah Sungai Kalimantan V',
      logo_url: (data.logo_url as string) ?? null,
      signer_name: (data.signer_name as string) ?? '',
      signer_role: (data.signer_role as string) ?? 'Kepala Bagian HRD',
      signer_signature_url: (data.signer_signature_url as string) ?? null,
    };
  } catch (error) {
    console.error('Failed to fetch institution settings:', error);
    return {
      instansi_name: 'Balai Wilayah Sungai Kalimantan V',
      logo_url: null,
      signer_name: '',
      signer_role: 'Kepala Bagian HRD',
      signer_signature_url: null,
    };
  }
}

export async function uploadInstitutionAsset(
  dependencies: { config: RuntimeConfig; session: AuthSessionSnapshot; fetchImpl?: typeof fetch },
  file: File,
  prefix: 'logo' | 'signature',
): Promise<string> {
  const fetcher = dependencies.fetchImpl ?? globalThis.fetch.bind(globalThis);
  const path = `${prefix}/${Date.now()}_${file.name.replace(/[^a-zA-Z0-9._-]/g, '_')}`;
  
  let response: Response;
  try {
    response = await fetcher(
      `${dependencies.config.supabase.url}/storage/v1/object/institution-assets/${path}`,
      {
        method: 'POST',
        headers: {
          apikey: dependencies.config.supabase.publishableKey,
          Authorization: `Bearer ${dependencies.config.supabase.publishableKey}`,
          'Content-Type': file.type || 'application/octet-stream',
          'x-upsert': 'true',
        },
        body: file,
      },
    );
  } catch (error) {
    throw new Error(`Upload gagal karena koneksi bermasalah: ${error instanceof Error ? error.message : 'Network error'}`);
  }
  
  if (!response.ok) {
    const text = await response.text();
    throw new Error(`Upload gagal: ${text || response.statusText}`);
  }
  const publicUrl = `${dependencies.config.supabase.url}/storage/v1/object/public/institution-assets/${path}`;
  return publicUrl;
}

export async function updateInstitutionSettings(
  dependencies: AdminUserClientDependencies,
  payload: {
    instansi_name?: string;
    logo_url?: string | null;
    signer_name?: string;
    signer_role?: string;
    signer_signature_url?: string | null;
  },
): Promise<InstitutionSettings> {
  const params = {
    ...buildAdminSessionRpcParams(dependencies.session),
    p_instansi_name: payload.instansi_name ?? null,
    p_logo_url: payload.logo_url ?? null,
    p_signer_name: payload.signer_name ?? null,
    p_signer_role: payload.signer_role ?? null,
    p_signer_signature_url: payload.signer_signature_url ?? null,
  };
  const response = await callAdminRpc<unknown>(
    dependencies,
    'pn_admin_update_institution_settings',
    params,
  );
  const data = response as Record<string, unknown>;
  return {
    instansi_name: (data.instansi_name as string) ?? 'Balai Wilayah Sungai Kalimantan V',
    logo_url: (data.logo_url as string) ?? null,
    signer_name: (data.signer_name as string) ?? '',
    signer_role: (data.signer_role as string) ?? 'Kepala Bagian HRD',
    signer_signature_url: (data.signer_signature_url as string) ?? null,
  };
}

export async function listAdminLocationRadiusPresets(
  dependencies: AdminUserClientDependencies,
): Promise<AdminLocationRadiusPresetRecord[]> {
  const params = buildAdminListUsersRpcParams(buildAdminSessionRpcParams(dependencies.session));
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.listLocationRadiusPresetsRpc,
    params,
  );
  return parseAdminListLocationRadiusPresetsResponse(response);
}

export async function upsertAdminLocationRadiusPreset(
  dependencies: AdminUserClientDependencies,
  params: {
    p_preset_name: string;
    p_work_location: string;
    p_work_lat: number;
    p_work_lng: number;
    p_work_radius_meters: number;
  },
): Promise<AdminLocationRadiusPresetRecord[]> {
  const payload = buildAdminLocationRadiusPresetRpcParams({
    ...buildAdminSessionRpcParams(dependencies.session),
    ...params,
  });
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.upsertLocationRadiusPresetRpc,
    payload,
  );
  return parseAdminListLocationRadiusPresetsResponse(response);
}

export async function deleteAdminLocationRadiusPreset(
  dependencies: AdminUserClientDependencies,
  params: { p_preset_name: string },
): Promise<AdminLocationRadiusPresetRecord[]> {
  const payload = buildAdminDeleteLocationRadiusPresetRpcParams({
    ...buildAdminSessionRpcParams(dependencies.session),
    ...params,
  });
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.deleteLocationRadiusPresetRpc,
    payload,
  );
  return parseAdminListLocationRadiusPresetsResponse(response);
}

export async function listAdminUserWorkLocations(
  dependencies: AdminUserClientDependencies,
  params: { p_target_username: string },
): Promise<AdminUserWorkLocationRecord[]> {
  const payload = buildAdminListUserWorkLocationsRpcParams({
    ...buildAdminSessionRpcParams(dependencies.session),
    ...params,
  });
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.listUserWorkLocationsRpc,
    payload,
  );
  return parseAdminListUserWorkLocationsResponse(response);
}

export async function upsertAdminUserWorkLocation(
  dependencies: AdminUserClientDependencies,
  params: {
    p_target_username: string;
    p_location_name: string;
    p_work_lat: number;
    p_work_lng: number;
    p_work_radius_meters: number;
    p_is_active: boolean;
    p_set_as_primary: boolean;
  },
): Promise<AdminUserWorkLocationRecord[]> {
  const payload = buildAdminUpsertUserWorkLocationRpcParams({
    ...buildAdminSessionRpcParams(dependencies.session),
    ...params,
  });
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.upsertUserWorkLocationRpc,
    payload,
  );
  return parseAdminListUserWorkLocationsResponse(response);
}

export async function deleteAdminUserWorkLocation(
  dependencies: AdminUserClientDependencies,
  params: { p_target_username: string; p_location_name: string },
): Promise<AdminUserWorkLocationRecord[]> {
  const payload = buildAdminDeleteUserWorkLocationRpcParams({
    ...buildAdminSessionRpcParams(dependencies.session),
    ...params,
  });
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.deleteUserWorkLocationRpc,
    payload,
  );
  return parseAdminListUserWorkLocationsResponse(response);
}

export async function assignAdminUserWorkLocationBatch(
  dependencies: AdminUserClientDependencies,
  params: {
    p_target_usernames: string[];
    p_location_name: string;
    p_work_lat: number;
    p_work_lng: number;
    p_work_radius_meters: number;
    p_is_active: boolean;
    p_set_as_primary: boolean;
  },
): Promise<AdminBatchAssignUserWorkLocationResult[]> {
  const payload = buildAdminAssignUserWorkLocationBatchRpcParams({
    ...buildAdminSessionRpcParams(dependencies.session),
    ...params,
  });
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.assignUserWorkLocationBatchRpc,
    payload,
  );
  return parseAdminAssignUserWorkLocationBatchResponse(response);
}

export async function createAdminUser(
  dependencies: AdminUserClientDependencies,
  params: Omit<AdminCreateUserRpcParams, 'p_admin_session_token'>,
): Promise<AppUserRecord> {
  const payload = buildAdminCreateUserRpcParams({
    ...buildAdminSessionRpcParams(dependencies.session),
    ...params,
  });
  const response = await callAdminRpc<unknown>(dependencies, adminContract.createUserRpc, payload);
  return parseAdminUserMutationResponse(response);
}

export async function updateAdminUserRadius(
  dependencies: AdminUserClientDependencies,
  params: Omit<AdminUpdateUserRadiusRpcParams, 'p_admin_session_token'>,
): Promise<AppUserRecord> {
  const payload = buildAdminUpdateUserRadiusRpcParams({
    ...buildAdminSessionRpcParams(dependencies.session),
    ...params,
  });
  const response = await callAdminRpc<unknown>(dependencies, adminContract.updateUserRadiusRpc, payload);
  return parseAdminUserMutationResponse(response);
}

export async function editAdminUserData(
  dependencies: AdminUserClientDependencies,
  params: Omit<AdminEditUserDataRpcParams, 'p_admin_session_token'>,
): Promise<AppUserRecord> {
  const payload = buildAdminEditUserDataRpcParams({
    ...buildAdminSessionRpcParams(dependencies.session),
    ...params,
  });
  const response = await callAdminRpc<unknown>(dependencies, adminContract.editUserDataRpc, payload);
  return parseAdminUserMutationResponse(response);
}

export async function resetAdminUserPassword(
  dependencies: AdminUserClientDependencies,
  params: { p_target_username: string; p_new_password: string },
): Promise<AppUserRecord> {
  const payload = buildAdminResetUserPasswordRpcParams({
    ...buildAdminSessionRpcParams(dependencies.session),
    ...params,
  });
  const response = await callAdminRpc<unknown>(dependencies, adminContract.resetUserPasswordRpc, payload);
  return parseAdminUserMutationResponse(response);
}

export async function deleteAdminUser(
  dependencies: AdminUserClientDependencies,
  params: { p_target_username: string },
): Promise<void> {
  const payload = buildAdminDeleteUserRpcParams({
    ...buildAdminSessionRpcParams(dependencies.session),
    ...params,
  });
  await callAdminRpc<unknown>(dependencies, adminContract.deleteUserRpc, payload);
}

// ============================================================
// Dispensasi & Fix Data
// ============================================================

export async function previewAdminUsers(
  dependencies: AdminUserClientDependencies,
  params: { p_start_date: string; p_end_date: string; p_target_nik?: string | null; p_skip_sa_approved?: boolean },
): Promise<AdminPreviewUsersResult> {
  const payload = {
    ...buildAdminSessionRpcParams(dependencies.session),
    p_start_date: params.p_start_date,
    p_end_date: params.p_end_date,
    p_target_nik: params.p_target_nik ?? null,
    p_skip_sa_approved: params.p_skip_sa_approved ?? false,
  };
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.previewUsersRpc,
    payload,
  );
  const rows = Array.isArray(response) ? response : [];
  if (rows.length === 0) {
    return { total_users: 0, total_days: 0, total_records: 0, sample_niks: [], sample_dates: [] };
  }
  return parseAdminPreviewUsersResult(rows[0]);
}

export async function applyAdminDispensasi(
  dependencies: AdminUserClientDependencies,
  params: {
    p_start_date: string;
    p_end_date: string;
    p_target_nik?: string | null;
    p_jam_masuk?: string;
    p_jam_pulang?: string;
    p_jam_mon1?: string;
    p_jam_mon2?: string;
    p_jam_mon3?: string;
    p_jam_mon4?: string;
    p_reason: string;
    p_mode: 'skip_existing' | 'overwrite';
  },
): Promise<AdminApplyDispensasiResultRow[]> {
  const payload = {
    ...buildAdminSessionRpcParams(dependencies.session),
    p_start_date: params.p_start_date,
    p_end_date: params.p_end_date,
    p_target_nik: params.p_target_nik ?? null,
    p_jam_masuk: params.p_jam_masuk ?? '07:30:00',
    p_jam_pulang: params.p_jam_pulang ?? '16:00:00',
    p_jam_mon1: params.p_jam_mon1 ?? '07:30:00',
    p_jam_mon2: params.p_jam_mon2 ?? '10:00:00',
    p_jam_mon3: params.p_jam_mon3 ?? '13:00:00',
    p_jam_mon4: params.p_jam_mon4 ?? '15:30:00',
    p_reason: params.p_reason,
    p_mode: params.p_mode,
  };
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.applyDispensasiRpc,
    payload,
  );
  return parseAdminApplyDispensasiResponse(response);
}

function normalizeJamParam(value: string | null | undefined): string | null {
  if (value === null || value === undefined || value === '') {
    return null;
  }
  const parts = value.split(':');
  if (parts.length === 2) {
    return `${value}:00`;
  }
  return value;
}

export async function applyAdminDispensasiV5(
  dependencies: AdminUserClientDependencies,
  params: {
    p_start_date: string;
    p_end_date: string;
    p_target_nik?: string | null;
    p_jam_masuk?: string | null;
    p_jam_pulang?: string | null;
    p_jam_mon1?: string | null;
    p_jam_mon2?: string | null;
    p_jam_mon3?: string | null;
    p_jam_mon4?: string | null;
    p_reason: string;
    p_mode: 'skip_existing' | 'overwrite';
  },
): Promise<AdminApplyDispensasiResultRow[]> {
  const payload = {
    ...buildAdminSessionRpcParams(dependencies.session),
    p_start_date: params.p_start_date,
    p_end_date: params.p_end_date,
    p_target_nik: params.p_target_nik ?? null,
    p_jam_masuk: normalizeJamParam(params.p_jam_masuk),
    p_jam_pulang: normalizeJamParam(params.p_jam_pulang),
    p_jam_mon1: normalizeJamParam(params.p_jam_mon1),
    p_jam_mon2: normalizeJamParam(params.p_jam_mon2),
    p_jam_mon3: normalizeJamParam(params.p_jam_mon3),
    p_jam_mon4: normalizeJamParam(params.p_jam_mon4),
    p_reason: params.p_reason,
    p_mode: params.p_mode,
  };
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.applyDispensasiV5Rpc,
    payload,
  );
  return parseAdminApplyDispensasiResponse(response);
}

export async function previewAdminFixAttendanceData(
  dependencies: AdminUserClientDependencies,
  params: { p_start_date: string; p_end_date: string; p_nik?: string | null },
): Promise<AdminPreviewFixAttendanceDataResult[]> {
  const payload = {
    ...buildAdminSessionRpcParams(dependencies.session),
    p_start_date: params.p_start_date,
    p_end_date: params.p_end_date,
    p_nik: params.p_nik ?? null,
  };
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.previewFixAttendanceDataRpc,
    payload,
  );
  const rows = Array.isArray(response) ? response : [];
  if (rows.length === 0) {
    throw new Error('Data tidak ditemukan untuk rentang tanggal tersebut.');
  }
  return rows.map((row) => parseAdminPreviewFixAttendanceDataResult(row));
}

export async function applyAdminFixAttendanceData(
  dependencies: AdminUserClientDependencies,
  params: { p_start_date: string; p_end_date: string; p_nik?: string | null },
): Promise<AdminApplyFixAttendanceDataResult[]> {
  const payload = {
    ...buildAdminSessionRpcParams(dependencies.session),
    p_start_date: params.p_start_date,
    p_end_date: params.p_end_date,
    p_nik: params.p_nik ?? null,
  };
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.applyFixAttendanceDataRpc,
    payload,
  );
  const rows = Array.isArray(response) ? response : [];
  if (rows.length === 0) {
    throw new Error('Gagal memperbaiki data.');
  }
  return rows.map((row) => parseAdminApplyFixAttendanceDataResult(row));
}

export async function previewAdminCleaner(
  dependencies: AdminUserClientDependencies,
  params: { p_start_date: string; p_end_date: string; p_target_nik?: string | null },
): Promise<AdminCleanerPreviewResult[]> {
  const payload = {
    ...buildAdminSessionRpcParams(dependencies.session),
    p_start_date: params.p_start_date,
    p_end_date: params.p_end_date,
    p_target_nik: params.p_target_nik ?? null,
  };
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.cleanerPreviewRpc,
    payload,
  );
  const rows = Array.isArray(response) ? response : [];
  if (rows.length === 0) {
    throw new Error('Tidak ditemukan data absensi yang bentrok dengan izin/cuti/sakit.');
  }
  return rows.map((row) => parseAdminCleanerPreviewResult(row));
}

export async function executeAdminCleaner(
  dependencies: AdminUserClientDependencies,
  params: { p_start_date: string; p_end_date: string; p_target_nik?: string | null },
): Promise<AdminCleanerExecuteResult[]> {
  const payload = {
    ...buildAdminSessionRpcParams(dependencies.session),
    p_start_date: params.p_start_date,
    p_end_date: params.p_end_date,
    p_target_nik: params.p_target_nik ?? null,
  };
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.cleanerExecuteRpc,
    payload,
  );
  const rows = Array.isArray(response) ? response : [];
  if (rows.length === 0) {
    throw new Error('Tidak ada data absensi yang perlu dihapus.');
  }
  return rows.map((row) => parseAdminCleanerExecuteResult(row));
}

export async function setAdminAttendanceDetail(
  dependencies: AdminUserClientDependencies,
  params: { p_nik: string; p_tanggal: string; p_jam_masuk?: string | null; p_jam_pulang?: string | null },
): Promise<AdminSetAttendanceDetailResult> {
  const payload = {
    ...buildAdminSessionRpcParams(dependencies.session),
    p_nik: params.p_nik,
    p_tanggal: params.p_tanggal,
    p_jam_masuk: params.p_jam_masuk ?? null,
    p_jam_pulang: params.p_jam_pulang ?? null,
  };
  const response = await callAdminRpc<unknown>(dependencies, adminContract.setAttendanceDetailRpc, payload);
  const rows = Array.isArray(response) ? response : [];
  if (rows.length === 0) throw new Error('Gagal menyimpan data.');
  return parseAdminSetAttendanceDetailResult(rows[0]);
}

export async function applyAdminBatchSa(
  dependencies: AdminUserClientDependencies,
  params: {
    p_start_date: string;
    p_end_date: string;
    p_sa_type: 'izin' | 'sakit' | 'cuti';
    p_target_nik?: string | null;
  },
): Promise<AdminBatchSaResultRow[]> {
  const payload = {
    ...buildAdminSessionRpcParams(dependencies.session),
    p_start_date: params.p_start_date,
    p_end_date: params.p_end_date,
    p_sa_type: params.p_sa_type,
    p_target_nik: params.p_target_nik ?? null,
  };
  const response = await callAdminRpc<unknown>(
    dependencies,
    adminContract.batchSetAttendanceSaRpc,
    payload,
  );
  return parseAdminBatchSaResponse(response);
}

// ============================================================
// Laporan Kendala Admin
// ============================================================

export interface LaporanKendalaRecord {
  laporan_id: string;
  kategori: 'Error' | 'Permasalahan' | 'Saran' | 'Lainnya';
  sender_name: string;
  wa_number: string | null;
  contact_info: string;
  uraian: string;
  media_url: string | null;
  status: 'pending' | 'in_progress' | 'resolved' | 'closed';
  admin_notes: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface LaporanSummary {
  total: number;
  pending: number;
  in_progress: number;
  resolved: number;
  closed: number;
  by_kategori: {
    Error: number;
    Permasalahan: number;
    Saran: number;
    Lainnya: number;
  };
}

export async function listAdminLaporan(
  dependencies: AdminUserClientDependencies,
  params: { p_status?: 'pending' | 'in_progress' | 'resolved' | 'closed' | null },
): Promise<LaporanKendalaRecord[]> {
  const payload = {
    ...buildAdminSessionRpcParams(dependencies.session),
    p_status: params.p_status ?? null,
  };
  const response = await callAdminRpc<unknown>(dependencies, 'pn_list_laporan_admin', payload);
  const rows = Array.isArray(response) ? response : [];
  return rows.map((row: any) => ({
    laporan_id: row.laporan_id ?? '',
    kategori: row.kategori ?? 'Lainnya',
    sender_name: row.sender_name ?? '',
    wa_number: row.wa_number ?? null,
    contact_info: row.contact_info ?? '',
    uraian: row.uraian ?? '',
    media_url: row.media_url ?? null,
    status: row.status ?? 'pending',
    admin_notes: row.admin_notes ?? null,
    created_at: row.created_at ?? '',
    updated_at: row.updated_at ?? null,
  }));
}

export async function getLaporanSummary(
  dependencies: AdminUserClientDependencies,
  params: { p_days: number },
): Promise<LaporanSummary> {
  const payload = {
    ...buildAdminSessionRpcParams(dependencies.session),
    p_days: params.p_days,
  };
  const response = await callAdminRpc<unknown>(dependencies, 'pn_get_laporan_summary', payload);
  const data = response as any;
  return {
    total: data.total ?? 0,
    pending: data.pending ?? 0,
    in_progress: data.in_progress ?? 0,
    resolved: data.resolved ?? 0,
    closed: data.closed ?? 0,
    by_kategori: {
      Error: data.by_kategori?.Error ?? 0,
      Permasalahan: data.by_kategori?.Permasalahan ?? 0,
      Saran: data.by_kategori?.Saran ?? 0,
      Lainnya: data.by_kategori?.Lainnya ?? 0,
    },
  };
}

export async function updateLaporanStatus(
  dependencies: AdminUserClientDependencies,
  params: {
    p_laporan_id: string;
    p_status: 'pending' | 'in_progress' | 'resolved' | 'closed';
    p_admin_notes?: string | null;
  },
): Promise<LaporanKendalaRecord> {
  const payload = {
    ...buildAdminSessionRpcParams(dependencies.session),
    p_laporan_id: params.p_laporan_id,
    p_status: params.p_status,
    p_admin_notes: params.p_admin_notes ?? null,
  };
  const response = await callAdminRpc<unknown>(dependencies, 'pn_update_laporan_status', payload);
  const data = response as any;
  return {
    laporan_id: data.laporan_id ?? '',
    kategori: data.kategori ?? 'Lainnya',
    sender_name: data.sender_name ?? '',
    wa_number: data.wa_number ?? null,
    contact_info: data.contact_info ?? '',
    uraian: data.uraian ?? '',
    media_url: data.media_url ?? null,
    status: data.status ?? 'pending',
    admin_notes: data.admin_notes ?? null,
    created_at: data.created_at ?? '',
    updated_at: data.updated_at ?? null,
  };
}
