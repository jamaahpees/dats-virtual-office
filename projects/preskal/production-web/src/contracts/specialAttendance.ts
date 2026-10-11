import {
  contractError,
  readBoolean,
  readOptionalString,
  readRecord,
  readString,
  type UnknownRecord,
} from './common';

export const specialAttendanceTypeValues = ['izin', 'sakit', 'cuti'] as const;
export type SpecialAttendanceType = (typeof specialAttendanceTypeValues)[number];

export const specialAttendanceReviewStatusValues = ['pending', 'approved', 'rejected'] as const;
export type SpecialAttendanceReviewStatus = (typeof specialAttendanceReviewStatusValues)[number];

export interface SpecialAttendancePermissions {
  izin: boolean;
  sakit: boolean;
  cuti: boolean;
}

export interface SpecialAttendanceRequestRecord {
  requester_identity: string;
  requester_name: string | null;
  type: SpecialAttendanceType;
  selected_date: string;
  end_date: string | null;
  attendance_time: string;
  keterangan: string | null;
  attachment_image_path: string | null;
  attachment_url: string | null;
  review_status: SpecialAttendanceReviewStatus;
  reject_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface SpecialAttendanceCreateRpcParams {
  p_requester_identity: string;
  p_type: SpecialAttendanceType;
  p_selected_date: string;
  p_attendance_time: string;
  p_keterangan: string | null;
  p_attachment_image_path: string;
  p_end_date?: string;
  p_attachment_url?: string;
}

export interface SpecialAttendanceUserListRpcParams {
  p_requester_identity: string;
}

export interface SpecialAttendanceDeleteRpcParams {
  p_requester_identity: string;
  p_type: SpecialAttendanceType;
  p_selected_date: string;
}

export interface SpecialAttendanceAdminListRpcParams {
  p_admin_session_token: string;
}

export interface SpecialAttendanceReviewRpcParams {
  p_admin_session_token: string;
  p_requester_identity: string;
  p_type: SpecialAttendanceType;
  p_selected_date: string;
  p_review_status: SpecialAttendanceReviewStatus;
  p_reject_reason: string | null;
}

export interface SpecialAttendanceLegacyWebhookFields {
  type: SpecialAttendanceType;
  attendance_date: string;
  attendance_time: string;
  requester_identity: string;
  attachment_image_path: string | null;
  keterangan?: string;
}

export interface SpecialAttendanceLegacyWebhookMultipartFields
  extends SpecialAttendanceLegacyWebhookFields {
  attendance_datetime: string;
  username?: string;
  requester_name?: string;
  profile_name?: string;
  nama?: string;
  identity_type?: string;
  identity_number?: string;
  nik_nip?: string;
  nip_nik?: string;
}

export const specialAttendanceContract = {
  tableName: 'special_attendance_requests',
  reviewSourceOfTruth: 'supabase_special_attendance_requests',
  userSubmissionRoute: '/special-attendance-request',
  userStatusRoute: '/special-attendance-status',
  adminReviewRoute: '/admin-special-attendance-review',
  createRpc: 'app_create_special_attendance_request',
  userListRpc: 'app_list_special_attendance_requests',
  userDeleteRpc: 'app_delete_special_attendance_request',
  adminListRpc: 'admin_list_special_attendance_requests',
  adminListBySessionRpc: 'admin_list_special_attendance_requests_by_session',
  adminReviewRpc: 'admin_review_special_attendance_request',
  adminReviewBySessionRpc: 'admin_review_special_attendance_request_by_session',
  uniqueConstraintName:
    'special_attendance_requests_requester_identity_type_selected_date_key',
  uniqueKeyDefinition: '(requester_identity, type, selected_date)',
} as const;

export function formatRequesterName(name: string | null, identity: string): string {
  const trimmed = name?.trim() ?? '';
  return trimmed ? `${trimmed} (${identity})` : identity;
}

export function normalizeSpecialAttendanceType(
  value: unknown,
): SpecialAttendanceType {
  if (typeof value !== 'string') {
    contractError('special attendance type must be a string');
  }

  const normalized = value.trim().toLowerCase();
  if (specialAttendanceTypeValues.includes(normalized as SpecialAttendanceType)) {
    return normalized as SpecialAttendanceType;
  }

  contractError('special attendance type must be izin, sakit, or cuti');
}

export function normalizeSpecialAttendanceReviewStatus(
  value: unknown,
): SpecialAttendanceReviewStatus {
  if (typeof value !== 'string') {
    contractError('review status must be a string');
  }

  const normalized = value.trim().toLowerCase();
  if (
    specialAttendanceReviewStatusValues.includes(
      normalized as SpecialAttendanceReviewStatus,
    )
  ) {
    return normalized as SpecialAttendanceReviewStatus;
  }

  contractError('review status must be pending, approved, or rejected');
}

export function normalizeRejectReason(
  status: SpecialAttendanceReviewStatus,
  rejectReason: unknown,
): string | null {
  const normalized = readOptionalString(rejectReason, 'reject_reason', ['reject_reason']);
  if (status !== 'rejected') {
    return null;
  }

  if (normalized === null) {
    contractError('Reject reason is required when review status is rejected.', ['reject_reason']);
  }

  return normalized;
}

export function buildSpecialAttendanceCreateRpcParams(
  value: unknown,
): SpecialAttendanceCreateRpcParams {
  const record = readRecord(value, 'Special attendance create params') as UnknownRecord;
  return {
    p_requester_identity: readString(
      record.p_requester_identity,
      'p_requester_identity',
      ['p_requester_identity'],
    ).trim(),
    p_type: normalizeSpecialAttendanceType(record.p_type),
    p_selected_date: readString(record.p_selected_date, 'p_selected_date', ['p_selected_date']).trim(),
    p_attendance_time: readString(
      record.p_attendance_time,
      'p_attendance_time',
      ['p_attendance_time'],
    ).trim(),
    p_keterangan: readOptionalString(record.p_keterangan, 'p_keterangan', ['p_keterangan']),
    p_attachment_image_path: readString(
      record.p_attachment_image_path,
      'p_attachment_image_path',
      ['p_attachment_image_path'],
    ).trim(),
    p_end_date: readOptionalString(record.p_end_date, 'p_end_date', ['p_end_date']) ?? undefined,
    p_attachment_url:
      readOptionalString(record.p_attachment_url, 'p_attachment_url', ['p_attachment_url']) ?? undefined,
  };
}

export function buildSpecialAttendanceReviewRpcParams(
  value: unknown,
): SpecialAttendanceReviewRpcParams {
  const record = readRecord(value, 'Special attendance review params') as UnknownRecord;
  const status = normalizeSpecialAttendanceReviewStatus(record.p_review_status);

  return {
    p_admin_session_token: readString(
      record.p_admin_session_token,
      'p_admin_session_token',
      ['p_admin_session_token'],
    ).trim(),
    p_requester_identity: readString(
      record.p_requester_identity,
      'p_requester_identity',
      ['p_requester_identity'],
    ).trim(),
    p_type: normalizeSpecialAttendanceType(record.p_type),
    p_selected_date: readString(record.p_selected_date, 'p_selected_date', ['p_selected_date']).trim(),
    p_review_status: status,
    p_reject_reason: normalizeRejectReason(status, record.p_reject_reason),
  };
}

export function buildSpecialAttendanceDeleteRpcParams(
  value: unknown,
): SpecialAttendanceDeleteRpcParams {
  const record = readRecord(value, 'Special attendance delete params') as UnknownRecord;
  return {
    p_requester_identity: readString(
      record.p_requester_identity,
      'p_requester_identity',
      ['p_requester_identity'],
    ).trim(),
    p_type: normalizeSpecialAttendanceType(record.p_type),
    p_selected_date: readString(record.p_selected_date, 'p_selected_date', ['p_selected_date']).trim(),
  };
}

export function parseSpecialAttendancePermissions(value: unknown): SpecialAttendancePermissions {
  const record = readRecord(value, 'Special attendance permissions') as UnknownRecord;
  return {
    izin: readBoolean(record.izin, 'izin', ['izin']),
    sakit: readBoolean(record.sakit, 'sakit', ['sakit']),
    cuti: readBoolean(record.cuti, 'cuti', ['cuti']),
  };
}

export function parseSpecialAttendanceRequestRecord(
  value: unknown,
): SpecialAttendanceRequestRecord {
  const record = readRecord(value, 'Special attendance request record') as UnknownRecord;
  const selectedDateSource =
    record.selected_date ?? record.attendance_date ?? record.created_at;
  const attachmentUrl =
    record.attachment_url ?? record.attachmentUrl ?? record.webViewLink ?? record.web_view_link;
  const requestStatus = record.review_status ?? 'pending';

  const reviewStatus = normalizeSpecialAttendanceReviewStatus(requestStatus);
  const rejectReason = readOptionalString(record.reject_reason, 'reject_reason', ['reject_reason']);
  if (reviewStatus === 'rejected' && rejectReason === null) {
    contractError('Reject reason is required when review status is rejected.', ['reject_reason']);
  }

  return {
    requester_identity: readString(
      record.requester_identity,
      'requester_identity',
      ['requester_identity'],
    ).trim(),
    requester_name: readOptionalString(
      record.requester_name ?? record.requester_full_name ?? record.full_name,
      'requester_name',
      ['requester_name'],
    ),
    type: normalizeSpecialAttendanceType(record.type),
    selected_date: readString(selectedDateSource, 'selected_date', ['selected_date']).trim(),
    end_date: readOptionalString(record.end_date, 'end_date', ['end_date']),
    attendance_time: readString(
      record.attendance_time,
      'attendance_time',
      ['attendance_time'],
    ).trim(),
    keterangan: readOptionalString(record.keterangan, 'keterangan', ['keterangan']),
    attachment_image_path: readOptionalString(
      record.attachment_image_path,
      'attachment_image_path',
      ['attachment_image_path'],
    )?.trim() ?? null,
    attachment_url: readOptionalString(attachmentUrl, 'attachment_url', ['attachment_url']),
    review_status: reviewStatus,
    reject_reason: rejectReason,
    created_at: readString(record.created_at, 'created_at', ['created_at']).trim(),
    updated_at: readString(record.updated_at, 'updated_at', ['updated_at']).trim(),
  };
}
