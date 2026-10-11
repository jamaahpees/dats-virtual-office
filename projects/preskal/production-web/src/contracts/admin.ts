import {
  contractError,
  isRecord,
  readBoolean,
  readNumber,
  readOptionalString,
  readOptionalNumber,
  readRecord,
  readString,
  type UnknownRecord,
} from './common';
import { normalizeUserRole, parseAppUserRecord, type AppUserRecord, type UserRole } from './auth';
import type { SpecialAttendancePermissions } from './specialAttendance';

export const adminContract = {
  listUsersRpc: 'admin_list_users_by_session',
  listEmployeeAttendanceStatusRpc: 'admin_list_employee_attendance_status_by_session',
  listLocationRadiusPresetsRpc: 'admin_list_location_radius_presets_by_session',
  upsertLocationRadiusPresetRpc: 'admin_upsert_location_radius_preset_by_session',
  deleteLocationRadiusPresetRpc: 'admin_delete_location_radius_preset_by_session',
  listUserWorkLocationsRpc: 'admin_list_user_work_locations_by_session',
  upsertUserWorkLocationRpc: 'admin_upsert_user_work_location_by_session',
  deleteUserWorkLocationRpc: 'admin_delete_user_work_location_by_session',
  assignUserWorkLocationBatchRpc: 'admin_assign_user_work_location_batch_by_session',
  createUserRpc: 'admin_create_user_by_session',
  updateUserRadiusRpc: 'admin_update_user_radius_by_session',
  deleteUserRpc: 'admin_delete_user_by_session',
  resetUserPasswordRpc: 'admin_reset_user_password_by_session',
  editUserDataRpc: 'admin_edit_user_data_by_session',
  previewUsersRpc: 'admin_preview_users',
  applyDispensasiRpc: 'admin_apply_dispensasi_v4',
  previewFixAttendanceDataRpc: 'admin_preview_fix_data_v4',
  applyFixAttendanceDataRpc: 'admin_apply_fix_data_v4',
  cleanerPreviewRpc: 'admin_cleaner_preview_v1',
  cleanerExecuteRpc: 'admin_cleaner_execute_v1',
  setAttendanceDetailRpc: 'admin_set_attendance_detail',
  batchSetAttendanceSaRpc: 'admin_batch_set_attendance_sa',
} as const;

export interface AdminListUsersRpcParams {
  p_admin_session_token: string;
}

export interface AdminEmployeeAttendanceStatusRecord {
  nama: string;
  nik: string;
  jabatan: string;
  status_pegawai: string;
  work_location: string;
  status_kehadiran: string;
  jam_masuk: string | null;
  jam_pulang: string | null;
  tanggal_data: string | null;
  durasi_kerja_minutes: number | null;
  is_kurang_jam: boolean;
  deficit_minutes: number;
  is_terlambat: boolean;
  keterlambatan_minutes: number;
  is_kompensasi: boolean;
  sa_type: string | null;
}

export interface AdminLocationRadiusPresetRecord {
  preset_name: string;
  work_location: string;
  work_lat: number;
  work_lng: number;
  work_radius_meters: number;
  updated_at: string;
}

export interface AdminUserWorkLocationRecord {
  username: string;
  location_name: string;
  work_location: string;
  work_lat: number;
  work_lng: number;
  work_radius_meters: number;
  is_active: boolean;
  updated_at: string;
}

export interface AdminBatchAssignUserWorkLocationResult {
  username: string;
  applied: boolean;
  message: string;
}

export interface AdminCreateUserRpcParams {
  p_admin_session_token: string;
  p_username: string;
  p_password: string;
  p_full_name: string;
  p_nik_nip: string;
  p_role: UserRole;
  p_work_lat: number | null;
  p_work_lng: number | null;
  p_work_radius_meters: number;
  p_employee_type: string;
  p_work_location: string;
}

export interface AdminLocationRadiusPresetRpcParams {
  p_admin_session_token: string;
  p_preset_name: string;
  p_work_location: string;
  p_work_lat: number;
  p_work_lng: number;
  p_work_radius_meters: number;
}

export interface AdminDeleteLocationRadiusPresetRpcParams {
  p_admin_session_token: string;
  p_preset_name: string;
}

export interface AdminListUserWorkLocationsRpcParams {
  p_admin_session_token: string;
  p_target_username: string;
}

export interface AdminUpsertUserWorkLocationRpcParams {
  p_admin_session_token: string;
  p_target_username: string;
  p_location_name: string;
  p_work_lat: number;
  p_work_lng: number;
  p_work_radius_meters: number;
  p_is_active: boolean;
  p_set_as_primary: boolean;
}

export interface AdminDeleteUserWorkLocationRpcParams {
  p_admin_session_token: string;
  p_target_username: string;
  p_location_name: string;
}

export interface AdminAssignUserWorkLocationBatchRpcParams {
  p_admin_session_token: string;
  p_target_usernames: string[];
  p_location_name: string;
  p_work_lat: number;
  p_work_lng: number;
  p_work_radius_meters: number;
  p_is_active: boolean;
  p_set_as_primary: boolean;
}

export interface AdminUpdateUserRadiusRpcParams {
  p_admin_session_token: string;
  p_target_username: string;
  p_work_lat: number;
  p_work_lng: number;
  p_work_radius_meters: number;
}

export interface AdminDeleteUserRpcParams {
  p_admin_session_token: string;
  p_target_username: string;
}

export interface AdminResetUserPasswordRpcParams {
  p_admin_session_token: string;
  p_target_username: string;
  p_new_password: string;
}

export interface AdminEditUserDataRpcParams {
  p_admin_session_token: string;
  p_target_username: string;
  p_new_nik_nip: string;
  p_new_jabatan: string;
  p_new_work_location: string;
}

export interface AdminUpdateSpecialAttendancePermissionsRpcParams {
  p_admin_session_token: string;
  p_izin: boolean;
  p_sakit: boolean;
  p_cuti: boolean;
}

export interface AdminPreviewDispensasiRpcParams {
  p_admin_session_token: string;
  p_start_date: string;
  p_end_date: string;
  p_target_nik?: string | null;
}

export interface AdminPreviewUsersResult {
  total_users: number;
  total_days: number;
  total_records: number;
  sample_niks: string[];
  sample_dates: string[];
}

export interface AdminApplyDispensasiRpcParams {
  p_admin_session_token: string;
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
}

export interface AdminApplyDispensasiResultRow {
  nik_nip: string;
  nama: string;
  tanggal: string;
  applied: boolean;
  message: string;
}

export interface AdminPreviewFixAttendanceDataRpcParams {
  p_admin_session_token: string;
  p_start_date: string;
  p_end_date: string;
  p_nik?: string | null;
}

export interface AdminPreviewFixAttendanceDataResult {
  nik_nip: string;
  nama: string;
  tanggal: string;
  current_jam_masuk: string | null;
  current_jam_pulang: string | null;
  proposed_jam_masuk: string | null;
  proposed_jam_pulang: string | null;
  has_changes: boolean;
}

export interface AdminApplyFixAttendanceDataRpcParams {
  p_admin_session_token: string;
  p_start_date: string;
  p_end_date: string;
  p_nik?: string | null;
}

export interface AdminApplyFixAttendanceDataResult {
  nik_nip: string;
  nama: string;
  tanggal: string;
  old_jam_masuk: string | null;
  old_jam_pulang: string | null;
  new_jam_masuk: string | null;
  new_jam_pulang: string | null;
  applied: boolean;
  message: string;
}

export interface AdminCleanerPreviewResult {
  nik_nip: string;
  nama: string;
  tanggal: string;
  sa_type: string;
  jam_masuk: string | null;
  jam_pulang: string | null;
  status_kehadiran: string;
}

export interface AdminCleanerExecuteResult {
  nik_nip: string;
  nama: string;
  tanggal: string;
  sa_type: string;
  deleted: boolean;
  message: string;
}

export interface AdminSetAttendanceDetailRpcParams {
  p_nik: string;
  p_tanggal: string;
  p_jam_masuk?: string | null;
  p_jam_pulang?: string | null;
}

export interface AdminSetAttendanceDetailResult {
  nik_nip: string;
  nama: string;
  tanggal: string;
  jam_masuk: string | null;
  jam_pulang: string | null;
  applied: boolean;
  message: string;
}

export interface AdminBatchSaResultRow {
  nik_nip: string;
  nama: string;
  tanggal: string;
  applied: boolean;
  message: string;
}

export type AdminListUsersRpcResponse = AppUserRecord[];
export type AdminListEmployeeAttendanceStatusRpcResponse = AdminEmployeeAttendanceStatusRecord[];
export type AdminListLocationRadiusPresetsRpcResponse = AdminLocationRadiusPresetRecord[];
export type AdminListUserWorkLocationsRpcResponse = AdminUserWorkLocationRecord[];
export type AdminAssignUserWorkLocationBatchRpcResponse = AdminBatchAssignUserWorkLocationResult[];

function readAdminSessionFields(record: UnknownRecord) {
  return {
    p_admin_session_token: readString(
      record.p_admin_session_token,
      'p_admin_session_token',
      ['p_admin_session_token'],
    ).trim(),
  };
}

export function buildAdminListUsersRpcParams(value: unknown): AdminListUsersRpcParams {
  const record = readRecord(value, 'Admin list users params') as UnknownRecord;
  return readAdminSessionFields(record);
}

export function buildAdminListEmployeeAttendanceStatusRpcParams(
  value: unknown,
): AdminListUsersRpcParams {
  const record = readRecord(value, 'Admin list employee attendance status params') as UnknownRecord;
  return readAdminSessionFields(record);
}

export function buildAdminLocationRadiusPresetRpcParams(
  value: unknown,
): AdminLocationRadiusPresetRpcParams {
  const record = readRecord(value, 'Admin location radius preset params') as UnknownRecord;
  return {
    ...readAdminSessionFields(record),
    p_preset_name: readString(record.p_preset_name, 'p_preset_name', ['p_preset_name']).trim(),
    p_work_location: readOptionalString(record.p_work_location, 'p_work_location', ['p_work_location'])?.trim() ?? '',
    p_work_lat: readNumber(record.p_work_lat, 'p_work_lat', ['p_work_lat']),
    p_work_lng: readNumber(record.p_work_lng, 'p_work_lng', ['p_work_lng']),
    p_work_radius_meters: readNumber(
      record.p_work_radius_meters,
      'p_work_radius_meters',
      ['p_work_radius_meters'],
    ),
  };
}

export function buildAdminDeleteLocationRadiusPresetRpcParams(
  value: unknown,
): AdminDeleteLocationRadiusPresetRpcParams {
  const record = readRecord(value, 'Admin delete location radius preset params') as UnknownRecord;
  return {
    ...readAdminSessionFields(record),
    p_preset_name: readString(record.p_preset_name, 'p_preset_name', ['p_preset_name']).trim(),
  };
}

export function buildAdminListUserWorkLocationsRpcParams(
  value: unknown,
): AdminListUserWorkLocationsRpcParams {
  const record = readRecord(value, 'Admin list user work locations params') as UnknownRecord;
  return {
    ...readAdminSessionFields(record),
    p_target_username: readString(record.p_target_username, 'p_target_username', ['p_target_username']).trim(),
  };
}

export function buildAdminUpsertUserWorkLocationRpcParams(
  value: unknown,
): AdminUpsertUserWorkLocationRpcParams {
  const record = readRecord(value, 'Admin upsert user work location params') as UnknownRecord;
  return {
    ...readAdminSessionFields(record),
    p_target_username: readString(record.p_target_username, 'p_target_username', ['p_target_username']).trim(),
    p_location_name: readString(record.p_location_name, 'p_location_name', ['p_location_name']).trim(),
    p_work_lat: readNumber(record.p_work_lat, 'p_work_lat', ['p_work_lat']),
    p_work_lng: readNumber(record.p_work_lng, 'p_work_lng', ['p_work_lng']),
    p_work_radius_meters: readNumber(record.p_work_radius_meters, 'p_work_radius_meters', ['p_work_radius_meters']),
    p_is_active: readBoolean(record.p_is_active, 'p_is_active', ['p_is_active']),
    p_set_as_primary: readBoolean(record.p_set_as_primary, 'p_set_as_primary', ['p_set_as_primary']),
  };
}

export function buildAdminDeleteUserWorkLocationRpcParams(
  value: unknown,
): AdminDeleteUserWorkLocationRpcParams {
  const record = readRecord(value, 'Admin delete user work location params') as UnknownRecord;
  return {
    ...readAdminSessionFields(record),
    p_target_username: readString(record.p_target_username, 'p_target_username', ['p_target_username']).trim(),
    p_location_name: readString(record.p_location_name, 'p_location_name', ['p_location_name']).trim(),
  };
}

export function buildAdminAssignUserWorkLocationBatchRpcParams(
  value: unknown,
): AdminAssignUserWorkLocationBatchRpcParams {
  const record = readRecord(value, 'Admin assign user work location batch params') as UnknownRecord;
  const targetUsernames = record.p_target_usernames;
  if (!Array.isArray(targetUsernames)) {
    contractError('p_target_usernames must be an array', ['p_target_usernames']);
  }

  return {
    ...readAdminSessionFields(record),
    p_target_usernames: targetUsernames.map((item, index) =>
      readString(item, 'p_target_usernames item', ['p_target_usernames', String(index)]).trim(),
    ),
    p_location_name: readString(record.p_location_name, 'p_location_name', ['p_location_name']).trim(),
    p_work_lat: readNumber(record.p_work_lat, 'p_work_lat', ['p_work_lat']),
    p_work_lng: readNumber(record.p_work_lng, 'p_work_lng', ['p_work_lng']),
    p_work_radius_meters: readNumber(record.p_work_radius_meters, 'p_work_radius_meters', ['p_work_radius_meters']),
    p_is_active: readBoolean(record.p_is_active, 'p_is_active', ['p_is_active']),
    p_set_as_primary: readBoolean(record.p_set_as_primary, 'p_set_as_primary', ['p_set_as_primary']),
  };
}

export function parseAdminEmployeeAttendanceStatusRecord(value: unknown): AdminEmployeeAttendanceStatusRecord {
  const record = readRecord(value, 'Admin employee attendance status record') as UnknownRecord;

  return {
    nama: readString(record.nama, 'nama', ['nama']).trim(),
    nik: readString(record.nik, 'nik', ['nik']).trim(),
    jabatan: readOptionalString(record.jabatan, 'jabatan', ['jabatan'])?.trim() ?? '',
    status_pegawai: readOptionalString(record.status_pegawai, 'status_pegawai', ['status_pegawai'])?.trim() ?? '',
    work_location: readOptionalString(record.work_location, 'work_location', ['work_location'])?.trim() ?? '',
    status_kehadiran: readString(record.status_kehadiran, 'status_kehadiran', ['status_kehadiran']).trim(),
    jam_masuk: readOptionalString(record.jam_masuk, 'jam_masuk', ['jam_masuk'])?.trim() ?? null,
    jam_pulang: readOptionalString(record.jam_pulang, 'jam_pulang', ['jam_pulang'])?.trim() ?? null,
    tanggal_data: readOptionalString(record.tanggal_data, 'tanggal_data', ['tanggal_data'])?.trim() ?? null,
    durasi_kerja_minutes: readOptionalNumber(record.durasi_kerja_minutes, 'durasi_kerja_minutes', ['durasi_kerja_minutes']) ?? null,
    is_kurang_jam: readBoolean(record.is_kurang_jam, 'is_kurang_jam', ['is_kurang_jam']),
    deficit_minutes: readNumber(record.deficit_minutes, 'deficit_minutes', ['deficit_minutes']),
    is_terlambat: readBoolean(record.is_terlambat, 'is_terlambat', ['is_terlambat']),
    keterlambatan_minutes: readNumber(record.keterlambatan_minutes, 'keterlambatan_minutes', ['keterlambatan_minutes']),
    is_kompensasi: readBoolean(record.is_kompensasi, 'is_kompensasi', ['is_kompensasi']),
    sa_type: readOptionalString(record.sa_type, 'sa_type', ['sa_type'])?.trim() ?? null,
  };
}

export function parseAdminLocationRadiusPresetRecord(value: unknown): AdminLocationRadiusPresetRecord {
  const record = readRecord(value, 'Admin location radius preset record') as UnknownRecord;

  return {
    preset_name: readString(record.preset_name, 'preset_name', ['preset_name']).trim(),
    work_location: readOptionalString(record.work_location, 'work_location', ['work_location'])?.trim() ?? '',
    work_lat: readNumber(record.work_lat, 'work_lat', ['work_lat']),
    work_lng: readNumber(record.work_lng, 'work_lng', ['work_lng']),
    work_radius_meters: readNumber(record.work_radius_meters, 'work_radius_meters', ['work_radius_meters']),
    updated_at: readString(record.updated_at, 'updated_at', ['updated_at']).trim(),
  };
}

export function parseAdminUserWorkLocationRecord(value: unknown): AdminUserWorkLocationRecord {
  const record = readRecord(value, 'Admin user work location record') as UnknownRecord;

  return {
    username: readString(record.username, 'username', ['username']).trim(),
    location_name: readString(record.location_name, 'location_name', ['location_name']).trim(),
    work_location: readOptionalString(record.work_location, 'work_location', ['work_location'])?.trim() ?? '',
    work_lat: readNumber(record.work_lat, 'work_lat', ['work_lat']),
    work_lng: readNumber(record.work_lng, 'work_lng', ['work_lng']),
    work_radius_meters: readNumber(record.work_radius_meters, 'work_radius_meters', ['work_radius_meters']),
    is_active: readBoolean(record.is_active, 'is_active', ['is_active']),
    updated_at: readString(record.updated_at, 'updated_at', ['updated_at']).trim(),
  };
}

export function parseAdminBatchAssignUserWorkLocationResult(
  value: unknown,
): AdminBatchAssignUserWorkLocationResult {
  const record = readRecord(value, 'Admin batch assign user work location result') as UnknownRecord;

  return {
    username: readString(record.username, 'username', ['username']).trim(),
    applied: readBoolean(record.applied, 'applied', ['applied']),
    message: readOptionalString(record.message, 'message', ['message']) ?? '',
  };
}

export function parseAdminListEmployeeAttendanceStatusResponse(
  value: unknown,
): AdminListEmployeeAttendanceStatusRpcResponse {
  if (value === null || value === undefined) {
    return [];
  }

  const rows = Array.isArray(value)
    ? value
    : isRecord(value) && Array.isArray(value.rows)
      ? value.rows
      : null;

  if (rows === null) {
    throw new Error('Admin list employee attendance status response must be an array of rows.');
  }

  return rows.map((item) => parseAdminEmployeeAttendanceStatusRecord(item));
}

export function parseAdminListLocationRadiusPresetsResponse(
  value: unknown,
): AdminListLocationRadiusPresetsRpcResponse {
  if (value === null || value === undefined) {
    return [];
  }

  const rows = Array.isArray(value)
    ? value
    : isRecord(value) && Array.isArray(value.rows)
      ? value.rows
      : null;

  if (rows === null) {
    throw new Error('Admin list location radius presets response must be an array of rows.');
  }

  return rows.map((item) => parseAdminLocationRadiusPresetRecord(item));
}

export function parseAdminListUserWorkLocationsResponse(
  value: unknown,
): AdminListUserWorkLocationsRpcResponse {
  if (value === null || value === undefined) {
    return [];
  }

  const rows = Array.isArray(value)
    ? value
    : isRecord(value) && Array.isArray(value.rows)
      ? value.rows
      : null;

  if (rows === null) {
    throw new Error('Admin list user work locations response must be an array of rows.');
  }

  return rows.map((item) => parseAdminUserWorkLocationRecord(item));
}

export function parseAdminAssignUserWorkLocationBatchResponse(
  value: unknown,
): AdminAssignUserWorkLocationBatchRpcResponse {
  if (value === null || value === undefined) {
    return [];
  }

  const rows = Array.isArray(value)
    ? value
    : isRecord(value) && Array.isArray(value.rows)
      ? value.rows
      : null;

  if (rows === null) {
    throw new Error('Admin assign user work location batch response must be an array of rows.');
  }

  return rows.map((item) => parseAdminBatchAssignUserWorkLocationResult(item));
}

export function buildAdminCreateUserRpcParams(value: unknown): AdminCreateUserRpcParams {
  const record = readRecord(value, 'Admin create user params') as UnknownRecord;

  return {
    ...readAdminSessionFields(record),
    p_username: readString(record.p_username, 'p_username', ['p_username']).trim(),
    p_password: readString(record.p_password, 'p_password', ['p_password']).trim(),
    p_full_name: readString(record.p_full_name, 'p_full_name', ['p_full_name']).trim(),
    p_nik_nip: readString(record.p_nik_nip, 'p_nik_nip', ['p_nik_nip']).trim(),
    p_role: normalizeUserRole(record.p_role),
    p_work_lat: readOptionalNumber(record.p_work_lat, 'p_work_lat', ['p_work_lat']),
    p_work_lng: readOptionalNumber(record.p_work_lng, 'p_work_lng', ['p_work_lng']),
    p_work_radius_meters: readNumber(
      record.p_work_radius_meters,
      'p_work_radius_meters',
      ['p_work_radius_meters'],
    ),
    p_employee_type: readString(record.p_employee_type, 'p_employee_type', ['p_employee_type']).trim(),
    p_work_location: readString(record.p_work_location, 'p_work_location', ['p_work_location']).trim(),
  };
}

export function buildAdminUpdateUserRadiusRpcParams(
  value: unknown,
): AdminUpdateUserRadiusRpcParams {
  const record = readRecord(value, 'Admin update user radius params') as UnknownRecord;
  return {
    ...readAdminSessionFields(record),
    p_target_username: readString(record.p_target_username, 'p_target_username', ['p_target_username']).trim(),
    p_work_lat: readNumber(record.p_work_lat, 'p_work_lat', ['p_work_lat']),
    p_work_lng: readNumber(record.p_work_lng, 'p_work_lng', ['p_work_lng']),
    p_work_radius_meters: readNumber(
      record.p_work_radius_meters,
      'p_work_radius_meters',
      ['p_work_radius_meters'],
    ),
  };
}

export function buildAdminDeleteUserRpcParams(value: unknown): AdminDeleteUserRpcParams {
  const record = readRecord(value, 'Admin delete user params') as UnknownRecord;
  return {
    ...readAdminSessionFields(record),
    p_target_username: readString(record.p_target_username, 'p_target_username', ['p_target_username']).trim(),
  };
}

export function buildAdminResetUserPasswordRpcParams(
  value: unknown,
): AdminResetUserPasswordRpcParams {
  const record = readRecord(value, 'Admin reset user password params') as UnknownRecord;
  return {
    ...readAdminSessionFields(record),
    p_target_username: readString(record.p_target_username, 'p_target_username', ['p_target_username']).trim(),
    p_new_password: readString(record.p_new_password, 'p_new_password', ['p_new_password']).trim(),
  };
}

export function buildAdminEditUserDataRpcParams(value: unknown): AdminEditUserDataRpcParams {
  const record = readRecord(value, 'Admin edit user data params') as UnknownRecord;
  return {
    ...readAdminSessionFields(record),
    p_target_username: readString(record.p_target_username, 'p_target_username', ['p_target_username']).trim(),
    p_new_nik_nip: readString(record.p_new_nik_nip, 'p_new_nik_nip', ['p_new_nik_nip']).trim(),
    p_new_jabatan: readString(record.p_new_jabatan, 'p_new_jabatan', ['p_new_jabatan']).trim(),
    p_new_work_location: readString(
      record.p_new_work_location,
      'p_new_work_location',
      ['p_new_work_location'],
    ).trim(),
  };
}

export function parseAdminListUsersResponse(value: unknown): AdminListUsersRpcResponse {
  if (value === null || value === undefined) {
    return [];
  }

  const rows = Array.isArray(value)
    ? value
    : isRecord(value) && Array.isArray(value.rows)
      ? value.rows
      : null;

  if (rows === null) {
    throw new Error('Admin list users response must be an array of rows.');
  }

  return rows.map((item) => parseAppUserRecord(item));
}

export function parseAdminUserMutationResponse(value: unknown): AppUserRecord {
  if (Array.isArray(value)) {
    const firstItem = value[0];
    if (firstItem === undefined) {
      contractError('Admin user mutation response must contain at least one row.');
    }

    if (isRecord(firstItem) && firstItem.is_active === undefined) {
      return parseAppUserRecord({
        ...firstItem,
        is_active: true,
      });
    }

    return parseAppUserRecord(firstItem);
  }

  if (isRecord(value) && value.is_active === undefined) {
    return parseAppUserRecord({
      ...value,
      is_active: true,
    });
  }

  return parseAppUserRecord(value);
}

export function parseSpecialAttendancePermissionsResponse(
  value: unknown,
): SpecialAttendancePermissions {
  const record = readRecord(value, 'Special attendance permissions response') as UnknownRecord;
  return {
    izin: record.izin === true,
    sakit: record.sakit === true,
    cuti: record.cuti === true,
  };
}

export function parseAdminPreviewUsersResult(value: unknown): AdminPreviewUsersResult {
  const record = readRecord(value, 'Admin preview users result') as UnknownRecord;
  return {
    total_users: readNumber(record.total_users, 'total_users', ['total_users']),
    total_days: readNumber(record.total_days, 'total_days', ['total_days']),
    total_records: readNumber(record.total_records, 'total_records', ['total_records']),
    sample_niks: Array.isArray(record.sample_niks)
      ? (record.sample_niks as unknown[]).map((nik) => String(nik).trim())
      : [],
    sample_dates: Array.isArray(record.sample_dates)
      ? (record.sample_dates as unknown[]).map((date) => String(date).trim())
      : [],
  };
}

export function parseAdminApplyDispensasiResultRow(
  value: unknown,
): AdminApplyDispensasiResultRow {
  const record = readRecord(value, 'Admin apply dispensasi result row') as UnknownRecord;
  return {
    nik_nip: readString(record.out_nik, 'out_nik', ['out_nik']).trim(),
    nama: readOptionalString(record.out_nama, 'out_nama', ['out_nama'])?.trim() ?? '',
    tanggal: readString(record.out_tanggal, 'out_tanggal', ['out_tanggal']).trim(),
    applied: readBoolean(record.out_applied, 'out_applied', ['out_applied']),
    message: readOptionalString(record.out_message, 'out_message', ['out_message'])?.trim() ?? '',
  };
}

export function parseAdminApplyDispensasiResponse(
  value: unknown,
): AdminApplyDispensasiResultRow[] {
  if (value === null || value === undefined) {
    return [];
  }
  const rows = Array.isArray(value)
    ? value
    : isRecord(value) && Array.isArray(value.rows)
      ? value.rows
      : null;
  if (rows === null) {
    throw new Error('Admin apply dispensasi response must be an array of rows.');
  }
  return rows.map((item) => parseAdminApplyDispensasiResultRow(item));
}

export function parseAdminPreviewFixAttendanceDataResult(
  value: unknown,
): AdminPreviewFixAttendanceDataResult {
  const record = readRecord(value, 'Admin preview fix attendance data result') as UnknownRecord;
  return {
    nik_nip: readString(record.out_nik, 'out_nik', ['out_nik']).trim(),
    nama: readOptionalString(record.out_nama, 'out_nama', ['out_nama'])?.trim() ?? '',
    tanggal: readString(record.out_tanggal, 'out_tanggal', ['out_tanggal']).trim(),
    current_jam_masuk: readOptionalString(record.out_cur_masuk, 'out_cur_masuk', ['out_cur_masuk'])?.trim() ?? null,
    current_jam_pulang: readOptionalString(record.out_cur_pulang, 'out_cur_pulang', ['out_cur_pulang'])?.trim() ?? null,
    proposed_jam_masuk: readOptionalString(record.out_prop_masuk, 'out_prop_masuk', ['out_prop_masuk'])?.trim() ?? null,
    proposed_jam_pulang: readOptionalString(record.out_prop_pulang, 'out_prop_pulang', ['out_prop_pulang'])?.trim() ?? null,
    has_changes: readBoolean(record.out_has_changes, 'out_has_changes', ['out_has_changes']),
  };
}

export function parseAdminApplyFixAttendanceDataResult(
  value: unknown,
): AdminApplyFixAttendanceDataResult {
  const record = readRecord(value, 'Admin apply fix attendance data result') as UnknownRecord;
  return {
    nik_nip: readString(record.out_nik, 'out_nik', ['out_nik']).trim(),
    nama: readOptionalString(record.out_nama, 'out_nama', ['out_nama'])?.trim() ?? '',
    tanggal: readString(record.out_tanggal, 'out_tanggal', ['out_tanggal']).trim(),
    old_jam_masuk: readOptionalString(record.out_old_masuk, 'out_old_masuk', ['out_old_masuk'])?.trim() ?? null,
    old_jam_pulang: readOptionalString(record.out_old_pulang, 'out_old_pulang', ['out_old_pulang'])?.trim() ?? null,
    new_jam_masuk: readOptionalString(record.out_new_masuk, 'out_new_masuk', ['out_new_masuk'])?.trim() ?? null,
    new_jam_pulang: readOptionalString(record.out_new_pulang, 'out_new_pulang', ['out_new_pulang'])?.trim() ?? null,
    applied: readBoolean(record.out_applied, 'out_applied', ['out_applied']),
    message: readOptionalString(record.out_message, 'out_message', ['out_message'])?.trim() ?? '',
  };
}

export function parseAdminCleanerPreviewResult(
  value: unknown,
): AdminCleanerPreviewResult {
  const record = readRecord(value, 'Admin cleaner preview result') as UnknownRecord;
  return {
    nik_nip: readString(record.out_nik, 'out_nik', ['out_nik']).trim(),
    nama: readOptionalString(record.out_nama, 'out_nama', ['out_nama'])?.trim() ?? '',
    tanggal: readString(record.out_tanggal, 'out_tanggal', ['out_tanggal']).trim(),
    sa_type: readOptionalString(record.out_sa_type, 'out_sa_type', ['out_sa_type'])?.trim() ?? '',
    jam_masuk: readOptionalString(record.out_jam_masuk, 'out_jam_masuk', ['out_jam_masuk'])?.trim() ?? null,
    jam_pulang: readOptionalString(record.out_jam_pulang, 'out_jam_pulang', ['out_jam_pulang'])?.trim() ?? null,
    status_kehadiran: readOptionalString(record.out_status_kehadiran, 'out_status_kehadiran', ['out_status_kehadiran'])?.trim() ?? '',
  };
}

export function parseAdminCleanerExecuteResult(
  value: unknown,
): AdminCleanerExecuteResult {
  const record = readRecord(value, 'Admin cleaner execute result') as UnknownRecord;
  return {
    nik_nip: readString(record.out_nik, 'out_nik', ['out_nik']).trim(),
    nama: readOptionalString(record.out_nama, 'out_nama', ['out_nama'])?.trim() ?? '',
    tanggal: readString(record.out_tanggal, 'out_tanggal', ['out_tanggal']).trim(),
    sa_type: readOptionalString(record.out_sa_type, 'out_sa_type', ['out_sa_type'])?.trim() ?? '',
    deleted: readBoolean(record.out_deleted, 'out_deleted', ['out_deleted']),
    message: readOptionalString(record.out_message, 'out_message', ['out_message'])?.trim() ?? '',
  };
}

export function parseAdminSetAttendanceDetailResult(
  value: unknown,
): AdminSetAttendanceDetailResult {
  const record = readRecord(value, 'Admin set attendance detail result') as UnknownRecord;
  return {
    nik_nip: readString(record.out_nik, 'out_nik', ['out_nik']).trim(),
    nama: readOptionalString(record.out_nama, 'out_nama', ['out_nama'])?.trim() ?? '',
    tanggal: readString(record.out_tanggal, 'out_tanggal', ['out_tanggal']).trim(),
    jam_masuk: readOptionalString(record.out_jam_masuk, 'out_jam_masuk', ['out_jam_masuk'])?.trim() ?? null,
    jam_pulang: readOptionalString(record.out_jam_pulang, 'out_jam_pulang', ['out_jam_pulang'])?.trim() ?? null,
    applied: readBoolean(record.out_applied, 'out_applied', ['out_applied']),
    message: readOptionalString(record.out_message, 'out_message', ['out_message'])?.trim() ?? '',
  };
}

export function parseAdminBatchSaResultRow(value: unknown): AdminBatchSaResultRow {
  const record = readRecord(value, 'Admin batch SA result row') as UnknownRecord;
  return {
    nik_nip: readString(record.out_nik, 'out_nik', ['out_nik']).trim(),
    nama: readOptionalString(record.out_nama, 'out_nama', ['out_nama'])?.trim() ?? '',
    tanggal: readString(record.out_tanggal, 'out_tanggal', ['out_tanggal']).trim(),
    applied: readBoolean(record.out_applied, 'out_applied', ['out_applied']),
    message: readOptionalString(record.out_message, 'out_message', ['out_message'])?.trim() ?? '',
  };
}

export function parseAdminBatchSaResponse(value: unknown): AdminBatchSaResultRow[] {
  if (value === null || value === undefined) {
    return [];
  }
  const rows = Array.isArray(value)
    ? value
    : isRecord(value) && Array.isArray(value.rows)
      ? value.rows
      : null;
  if (rows === null) {
    throw new Error('Admin batch SA response must be an array of rows.');
  }
  return rows.map((item) => parseAdminBatchSaResultRow(item));
}
