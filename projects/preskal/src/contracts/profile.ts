import {
  contractError,
  readBoolean,
  readOptionalString,
  readRecord,
  readString,
  type UnknownRecord,
} from './common';
import type { AttendanceType } from './attendance';

export const employeeTypeValues = ['ASN', 'NON_ASN'] as const;
export type EmployeeType = (typeof employeeTypeValues)[number];

export const identityTypeValue = 'NIP/NIK' as const;
export type IdentityType = typeof identityTypeValue;

export const snvtValues = [
  'OPSDA Kalimantan V',
  'PJPA Kalimantan V',
  'Satker Kalimantan V',
  'PJSA Kalimantan V',
] as const;

export interface OwnProfileRecord {
  name: string;
  employee_type: EmployeeType;
  identity_type: IdentityType;
  identity_number: string;
  work_location: string;
  snvt: string;
  jabatan: string;
  status_pegawai: string;
}

export interface OwnProfileUpsertParams {
  p_username: string;
  p_password: string;
  p_name: string;
  p_employee_type: EmployeeType;
  p_identity_type: IdentityType;
  p_identity_number: string;
  p_work_location: string;
  p_snvt: string;
}

export interface OwnAttendanceStatusRecord {
  has_attendance: boolean;
  type_terakhir: AttendanceType | null;
  tanggal: string | null;
  jam_masuk: string | null;
  jam_pulang: string | null;
}

export interface OwnAttendanceStatusRpcParams {
  p_username: string;
  p_password: string;
}

export interface OwnPasswordChangeParams {
  p_username: string;
  p_current_password: string;
  p_new_password: string;
}

export function normalizeEmployeeType(value: unknown): EmployeeType {
  if (typeof value !== 'string') {
    contractError('employee type must be a string');
  }

  const normalized = value.trim().toUpperCase().replace(/\s+/g, '_');
  switch (normalized) {
    case 'ASN':
      return 'ASN';
    case 'NON_ASN':
      return 'NON_ASN';
    default:
      contractError('employee type must be ASN or NON_ASN');
  }
}

export function normalizeIdentityType(value: unknown): IdentityType {
  if (typeof value !== 'string') {
    contractError('identity type must be a string');
  }

  const normalized = value.trim().toUpperCase();
  if (normalized === identityTypeValue) {
    return identityTypeValue;
  }

  if (normalized === 'NIP' || normalized === 'NIK') {
    return identityTypeValue;
  }

  contractError('identity type must resolve to NIP/NIK');
}

export function parseOwnProfileRecord(value: unknown): OwnProfileRecord {
  const record = readRecord(value, 'Own profile record') as UnknownRecord;
  return {
    name: readString(record.name ?? record.profile_name, 'name', ['name']).trim(),
    employee_type: normalizeEmployeeType(record.employee_type),
    identity_type: normalizeIdentityType(record.identity_type),
    identity_number: readString(
      record.identity_number,
      'identity_number',
      ['identity_number'],
    ).trim(),
    work_location: readString(record.work_location, 'work_location', ['work_location']).trim(),
    snvt: readString(record.snvt, 'snvt', ['snvt']).trim(),
    jabatan: readString(record.jabatan, 'jabatan', ['jabatan']).trim(),
    status_pegawai: readString(record.status_pegawai, 'status_pegawai', ['status_pegawai']).trim(),
  };
}

export function parseOwnAttendanceStatusRecord(
  value: unknown,
): OwnAttendanceStatusRecord {
  const record = readRecord(value, 'Own attendance status record') as UnknownRecord;
  const typeValue = record.type_terakhir;
  let normalizedType: AttendanceType | null = null;
  if (typeValue !== undefined && typeValue !== null && typeValue !== '') {
    if (typeof typeValue !== 'string') {
      contractError('type_terakhir must be a string when present', ['type_terakhir']);
    }

    const candidate = typeValue.trim().toLowerCase();
    if (candidate === 'masuk' || candidate === 'pulang' || candidate === 'monitoring') {
      normalizedType = candidate;
    } else {
      contractError('type_terakhir must be masuk, pulang, or monitoring', ['type_terakhir']);
    }
  }

  return {
    has_attendance: readBoolean(record.has_attendance, 'has_attendance', ['has_attendance']),
    type_terakhir: normalizedType,
    tanggal: readOptionalString(record.tanggal, 'tanggal', ['tanggal']),
    jam_masuk: readOptionalString(record.jam_masuk, 'jam_masuk', ['jam_masuk']),
    jam_pulang: readOptionalString(record.jam_pulang, 'jam_pulang', ['jam_pulang']),
  };
}
