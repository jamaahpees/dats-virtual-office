import {
  contractError,
  readBoolean,
  readNumber,
  readRecord,
  readString,
  type UnknownRecord,
} from './common';

export const attendanceTypeValues = ['masuk', 'pulang', 'monitoring'] as const;
export type AttendanceType = (typeof attendanceTypeValues)[number];

export interface AttendanceUploadRequestFields {
  username: string;
  attendance_type: AttendanceType;
  type: AttendanceType;
  timestamp: string;
  attendance_datetime: string;
  attendance_date: string;
  attendance_time: string;
  latitude: number;
  longitude: number;
  lat: string;
  lng: string;
  google_maps_url: string;
  address: string;
  lokasi: string;
  is_mocked: boolean;
  face_detected: boolean;
  ntp_verified: boolean;
  profile_name: string;
  nama: string;
  identity_type: string;
  identity_number: string;
  nik_nip: string;
  nip_nik: string;
  work_location: string;
  snvt: string;
  nama_nik: string;
}

export interface AttendanceUploadRequest {
  fields: AttendanceUploadRequestFields;
  file: Blob;
  fileFieldName?: 'file';
}

export interface AttendanceUploadAcceptedResponse {
  statusCode: 200 | 201;
  body?: string;
}

export interface AttendanceUploadRejectedResponse {
  statusCode: number;
  body?: string;
}

export type AttendanceUploadResponse =
  | AttendanceUploadAcceptedResponse
  | AttendanceUploadRejectedResponse;

export function normalizeAttendanceType(value: unknown): AttendanceType {
  if (typeof value !== 'string') {
    contractError('attendance type must be a string');
  }

  const normalized = value.trim().toLowerCase();
  if (attendanceTypeValues.includes(normalized as AttendanceType)) {
    return normalized as AttendanceType;
  }

  contractError('attendance type must be masuk, pulang, or monitoring');
}

export function parseAttendanceUploadRequestFields(
  value: unknown,
): AttendanceUploadRequestFields {
  const record = readRecord(value, 'Attendance upload fields');
  return {
    username: readString(record.username, 'username', ['username']).trim(),
    attendance_type: normalizeAttendanceType(record.attendance_type),
    type: normalizeAttendanceType(record.type),
    timestamp: readString(record.timestamp, 'timestamp', ['timestamp']).trim(),
    attendance_datetime: readString(
      record.attendance_datetime,
      'attendance_datetime',
      ['attendance_datetime'],
    ).trim(),
    attendance_date: readString(
      record.attendance_date,
      'attendance_date',
      ['attendance_date'],
    ).trim(),
    attendance_time: readString(
      record.attendance_time,
      'attendance_time',
      ['attendance_time'],
    ).trim(),
    latitude: readNumber(record.latitude, 'latitude', ['latitude']),
    longitude: readNumber(record.longitude, 'longitude', ['longitude']),
    lat: readString(record.lat, 'lat', ['lat']).trim(),
    lng: readString(record.lng, 'lng', ['lng']).trim(),
    google_maps_url: readString(
      record.google_maps_url,
      'google_maps_url',
      ['google_maps_url'],
    ).trim(),
    address: readString(record.address, 'address', ['address']).trim(),
    lokasi: readString(record.lokasi, 'lokasi', ['lokasi']).trim(),
    is_mocked: readBoolean(record.is_mocked, 'is_mocked', ['is_mocked']),
    face_detected: readBoolean(record.face_detected, 'face_detected', ['face_detected']),
    ntp_verified: readBoolean(record.ntp_verified, 'ntp_verified', ['ntp_verified']),
    profile_name: readString(record.profile_name, 'profile_name', ['profile_name']).trim(),
    nama: readString(record.nama, 'nama', ['nama']).trim(),
    identity_type: readString(record.identity_type, 'identity_type', ['identity_type']).trim(),
    identity_number: readString(
      record.identity_number,
      'identity_number',
      ['identity_number'],
    ).trim(),
    nik_nip: readString(record.nik_nip, 'nik_nip', ['nik_nip']).trim(),
    nip_nik: readString(record.nip_nik, 'nip_nik', ['nip_nik']).trim(),
    work_location: readString(
      record.work_location,
      'work_location',
      ['work_location'],
    ).trim(),
    snvt: readString(record.snvt, 'snvt', ['snvt']).trim(),
    nama_nik: readString(record.nama_nik, 'nama_nik', ['nama_nik']).trim(),
  };
}

export function parseAttendanceUploadRequest(
  value: unknown,
): AttendanceUploadRequest {
  const record = readRecord(value, 'Attendance upload request');
  const file = record.file;
  if (!(file instanceof Blob)) {
    contractError('file must be a Blob', ['file']);
  }

  return {
    fields: parseAttendanceUploadRequestFields(record.fields),
    file,
    fileFieldName:
      record.fileFieldName === undefined
        ? 'file'
        : (record.fileFieldName as 'file'),
  };
}

export function isAttendanceUploadAccepted(
  response: AttendanceUploadResponse,
): response is AttendanceUploadAcceptedResponse {
  return response.statusCode === 200 || response.statusCode === 201;
}

export function parseAttendanceUploadResponse(
  value: unknown,
): AttendanceUploadResponse {
  const record = readRecord(value, 'Attendance upload response') as UnknownRecord;
  return {
    statusCode: readNumber(record.statusCode, 'statusCode', ['statusCode']),
    body: typeof record.body === 'string' ? record.body : undefined,
  };
}
