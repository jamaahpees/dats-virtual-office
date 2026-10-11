import type {
  SpecialAttendanceCreateRpcParams,
  SpecialAttendanceRequestRecord,
  SpecialAttendanceType,
} from './contracts/specialAttendance';

export interface SpecialAttendanceExistingDate {
  type: SpecialAttendanceType;
  selected_date: string;
}

export interface ValidateSpecialAttendanceRangeInput {
  activeMonth: string;
  startDate: string;
  endDate?: string | null;
}

export interface ValidatedSpecialAttendanceRange {
  dates: string[];
  endDate: string | null;
}

export interface SpecialAttendanceOverlapResult {
  blockedDates: string[];
  validDates: string[];
}

export interface SpecialAttendanceSubmissionInput {
  requesterIdentity: string;
  type: SpecialAttendanceType;
  attendanceTime: string;
  keterangan: string | null;
  attachmentFile: Blob;
  attachmentFileName: string;
  requesterName: string;
  identityType: string;
  identityNumber: string;
  nikNip: string;
  username: string;
  dates: string[];
  prevalidatedDuplicateDates?: string[];
}

export interface SpecialAttendanceUploadPayload {
  file: Blob;
  fileName: string;
  requesterIdentity: string;
  requesterName: string;
  identityType: string;
  identityNumber: string;
  nikNip: string;
  username: string;
  type: SpecialAttendanceType;
  selectedDate: string;
  attendanceTime: string;
  keterangan: string | null;
}

export interface SpecialAttendanceUploadResult {
  attachmentImagePath: string;
  attachmentUrl: string | null;
}

export interface SubmitSpecialAttendanceRequestsDependencies {
  uploadAttachment: (
    payload: SpecialAttendanceUploadPayload,
  ) => Promise<SpecialAttendanceUploadResult>;
  createRequest: (
    payload: SpecialAttendanceCreateRpcParams,
  ) => Promise<SpecialAttendanceRequestRecord>;
}

export interface SubmitSpecialAttendanceRequestsResult {
  submittedDates: string[];
  duplicateDates: string[];
  networkDates: string[];
  failedDates: string[];
}

export class SpecialAttendanceSubmitError extends Error {
  constructor(
    public readonly code:
      | 'duplicate-request'
      | 'network-error'
      | 'service-error',
    message: string,
  ) {
    super(message);
    this.name = 'SpecialAttendanceSubmitError';
  }
}

function parseIsoDate(value: string): Date {
  return new Date(`${value}T00:00:00.000Z`);
}

function isValidIsoDate(value: string) {
  return /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(parseIsoDate(value).valueOf());
}

function formatIsoDate(value: Date) {
  return value.toISOString().slice(0, 10);
}

function normalizeFileName(fileName: string) {
  const trimmed = fileName.trim();
  return trimmed.length > 0 ? trimmed : 'lampiran-special-attendance';
}

export function getMonthBounds(activeMonth: string) {
  const normalized = activeMonth.trim();
  if (!/^\d{4}-\d{2}$/.test(normalized)) {
    throw new Error('Active month must use YYYY-MM format.');
  }

  const startDate = `${normalized}-01`;
  const start = parseIsoDate(startDate);
  const end = new Date(Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + 1, 0));
  return {
    minDate: startDate,
    maxDate: formatIsoDate(end),
  };
}

export function normalizeAttendanceTime(value: string) {
  const trimmed = value.trim();
  if (!trimmed) {
    throw new Error('Jam pengajuan wajib diisi.');
  }

  const match = trimmed.match(/^(\d{2}):(\d{2})(?::(\d{2}))?$/);
  if (!match) {
    throw new Error('Jam pengajuan harus memakai format HH:MM atau HH:MM:SS.');
  }

  const hours = Number(match[1]);
  const minutes = Number(match[2]);
  const seconds = Number(match[3] ?? '00');
  if (hours > 23 || minutes > 59 || seconds > 59) {
    throw new Error('Jam pengajuan tidak valid.');
  }

  return `${match[1]}:${match[2]}:${String(seconds).padStart(2, '0')}`;
}

export function validateSpecialAttendanceRange(
  input: ValidateSpecialAttendanceRangeInput,
): ValidatedSpecialAttendanceRange {
  const startDate = input.startDate.trim();
  const endDate = input.endDate?.trim() ?? '';

  if (!startDate) {
    throw new Error('Tanggal mulai wajib diisi.');
  }

  if (!isValidIsoDate(startDate)) {
    throw new Error('Tanggal mulai tidak valid.');
  }

  const { minDate, maxDate } = getMonthBounds(input.activeMonth);
  if (startDate < minDate || startDate > maxDate) {
    throw new Error(`Tanggal mulai harus berada di bulan aktif ${input.activeMonth}.`);
  }

  const normalizedEndDate = endDate.length > 0 ? endDate : null;
  if (normalizedEndDate !== null) {
    if (!isValidIsoDate(normalizedEndDate)) {
      throw new Error('Tanggal akhir tidak valid.');
    }

    if (normalizedEndDate < startDate) {
      throw new Error('Tanggal akhir tidak boleh lebih awal dari tanggal mulai.');
    }

    if (normalizedEndDate < minDate || normalizedEndDate > maxDate) {
      throw new Error(`Tanggal akhir harus berada di bulan aktif ${input.activeMonth}.`);
    }
  }

  const lastDate = normalizedEndDate ?? startDate;
  const dates: string[] = [];
  let cursor = parseIsoDate(startDate);
  const end = parseIsoDate(lastDate);

  while (cursor <= end) {
    dates.push(formatIsoDate(cursor));
    cursor = new Date(Date.UTC(cursor.getUTCFullYear(), cursor.getUTCMonth(), cursor.getUTCDate() + 1));
  }

  return {
    dates,
    endDate: normalizedEndDate,
  };
}

export function computeSpecialAttendanceOverlap(
  existingRequests: SpecialAttendanceExistingDate[],
  type: SpecialAttendanceType,
  dates: string[],
): SpecialAttendanceOverlapResult {
  const blockedDateSet = new Set(
    existingRequests
      .filter((request) => request.type === type)
      .map((request) => request.selected_date),
  );

  return dates.reduce<SpecialAttendanceOverlapResult>(
    (result, date) => {
      if (blockedDateSet.has(date)) {
        result.blockedDates.push(date);
      } else {
        result.validDates.push(date);
      }

      return result;
    },
    {
      blockedDates: [],
      validDates: [],
    },
  );
}

function normalizeSubmitError(error: unknown) {
  if (error instanceof SpecialAttendanceSubmitError) {
    return error;
  }

  if (error instanceof Error) {
    return new SpecialAttendanceSubmitError('service-error', error.message);
  }

  return new SpecialAttendanceSubmitError('service-error', 'Pengajuan khusus gagal diproses.');
}

export async function submitSpecialAttendanceRequests(
  dependencies: SubmitSpecialAttendanceRequestsDependencies,
  input: SpecialAttendanceSubmissionInput,
): Promise<SubmitSpecialAttendanceRequestsResult> {
  const attendanceTime = normalizeAttendanceTime(input.attendanceTime);
  const duplicateDates = [...(input.prevalidatedDuplicateDates ?? [])];
  const submittedDates: string[] = [];
  const networkDates: string[] = [];
  const failedDates: string[] = [];
  const fileName = normalizeFileName(input.attachmentFileName);

  for (const date of input.dates) {
    try {
      const uploadResult = await dependencies.uploadAttachment({
        file: input.attachmentFile,
        fileName,
        requesterIdentity: input.requesterIdentity,
        requesterName: input.requesterName,
        identityType: input.identityType,
        identityNumber: input.identityNumber,
        nikNip: input.nikNip,
        username: input.username,
        type: input.type,
        selectedDate: date,
        attendanceTime,
        keterangan: input.keterangan,
      });

      await dependencies.createRequest({
        p_requester_identity: input.requesterIdentity,
        p_type: input.type,
        p_selected_date: date,
        p_attendance_time: attendanceTime,
        p_keterangan: input.keterangan,
        p_attachment_image_path: uploadResult.attachmentImagePath,
        p_attachment_url: uploadResult.attachmentUrl ?? undefined,
      });

      submittedDates.push(date);
    } catch (error) {
      const normalized = normalizeSubmitError(error);
      if (normalized.code === 'duplicate-request') {
        duplicateDates.push(date);
        continue;
      }

      if (normalized.code === 'network-error') {
        networkDates.push(date);
        continue;
      }

      failedDates.push(date);
    }
  }

  return {
    submittedDates,
    duplicateDates,
    networkDates,
    failedDates,
  };
}
