import type { AttendanceType } from './contracts/attendance';

export const attendanceHistoryStorageKey = 'preskal-web-attendance-history';
const maxAttendanceHistoryEntries = 24;

export interface AttendanceHistoryEntry {
  id: string;
  attendanceType: AttendanceType;
  capturedAt: string;
  address: string;
  latitude: number;
  longitude: number;
  profileName: string;
  identityNumber: string;
  workLocation: string;
  snvt: string;
}

type StorageLike = Pick<Storage, 'getItem' | 'setItem'>;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isAttendanceType(value: unknown): value is AttendanceType {
  return value === 'masuk' || value === 'pulang' || value === 'monitoring';
}

function parseAttendanceHistoryEntry(value: unknown): AttendanceHistoryEntry | null {
  if (!isRecord(value)) {
    return null;
  }

  const id = typeof value.id === 'string' ? value.id.trim() : '';
  const attendanceType = value.attendanceType;
  const capturedAt = typeof value.capturedAt === 'string' ? value.capturedAt.trim() : '';
  const address = typeof value.address === 'string' ? value.address.trim() : '';
  const profileName = typeof value.profileName === 'string' ? value.profileName.trim() : '';
  const identityNumber = typeof value.identityNumber === 'string' ? value.identityNumber.trim() : '';
  const workLocation = typeof value.workLocation === 'string' ? value.workLocation.trim() : '';
  const snvt = typeof value.snvt === 'string' ? value.snvt.trim() : '';
  const latitude = typeof value.latitude === 'number' && Number.isFinite(value.latitude) ? value.latitude : null;
  const longitude = typeof value.longitude === 'number' && Number.isFinite(value.longitude) ? value.longitude : null;

  if (!id || !isAttendanceType(attendanceType) || !capturedAt || latitude === null || longitude === null) {
    return null;
  }

  return {
    id,
    attendanceType,
    capturedAt,
    address,
    latitude,
    longitude,
    profileName,
    identityNumber,
    workLocation,
    snvt,
  };
}

export function loadAttendanceHistory(storage: StorageLike): AttendanceHistoryEntry[] {
  const raw = storage.getItem(attendanceHistoryStorageKey);
  if (!raw) {
    return [];
  }

  try {
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }

    return parsed
      .map((entry) => parseAttendanceHistoryEntry(entry))
      .filter((entry): entry is AttendanceHistoryEntry => entry !== null)
      .sort((left, right) => right.capturedAt.localeCompare(left.capturedAt));
  } catch {
    return [];
  }
}

export function appendAttendanceHistoryEntry(
  storage: StorageLike,
  entry: AttendanceHistoryEntry,
): AttendanceHistoryEntry[] {
  const nextEntries = [entry, ...loadAttendanceHistory(storage).filter((current) => current.id !== entry.id)].slice(
    0,
    maxAttendanceHistoryEntries,
  );
  storage.setItem(attendanceHistoryStorageKey, JSON.stringify(nextEntries));
  return nextEntries;
}
