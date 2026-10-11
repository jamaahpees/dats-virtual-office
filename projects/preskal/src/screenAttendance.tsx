import { useState } from 'react';
import type { AppRoute, AuthSessionSnapshot } from './auth';
import { appRoutes } from './auth';
import { AttendanceCapturePanel } from './attendanceCapture';
import { appendAttendanceHistoryEntry, loadAttendanceHistory, type AttendanceHistoryEntry } from './attendanceHistory';
import type { RuntimeConfig } from './config/runtimeConfig';
import type { AttendanceType } from './contracts/attendance';

export type AttendanceScreenType = 'check-in' | 'check-out' | 'monitoring';

function resolveAttendanceRouteType(route: AppRoute): AttendanceScreenType | null {
  if (route === appRoutes.attendanceCheckIn) return 'check-in';
  if (route === appRoutes.attendanceCheckOut) return 'check-out';
  if (route === appRoutes.attendanceMonitoring) return 'monitoring';
  return null;
}

const attendanceTypeLabelMap: Record<AttendanceScreenType, string> = {
  'check-in': 'Absen Masuk',
  'check-out': 'Absen Pulang',
  'monitoring': 'Absen Monitoring',
};

const attendanceTypeValueMap: Record<AttendanceScreenType, AttendanceType> = {
  'check-in': 'masuk',
  'check-out': 'pulang',
  'monitoring': 'monitoring',
};

export function AttendanceScreen(props: {
  session: AuthSessionSnapshot;
  activeRoute: AppRoute;
  runtimeConfig: RuntimeConfig;
  onNavigate: (route: AppRoute) => void;
  onBack: () => void;
}) {
  const screenType = resolveAttendanceRouteType(props.activeRoute);
  const [attendanceHistory, setAttendanceHistory] = useState<AttendanceHistoryEntry[]>(() => {
    if (typeof window === 'undefined') return [];
    return loadAttendanceHistory(window.localStorage);
  });
  const [isCameraFullScreen, setIsCameraFullScreen] = useState(false);

  // Prevent unused warning — history is persisted locally and readable from storage
  void attendanceHistory;

  if (!screenType) {
    return null;
  }

  const label = attendanceTypeLabelMap[screenType];
  const typeValue = attendanceTypeValueMap[screenType];

  function handleAttendanceRecorded(entry: AttendanceHistoryEntry) {
    if (typeof window === 'undefined') return;
    const updated = appendAttendanceHistoryEntry(window.localStorage, entry);
    setAttendanceHistory(updated);
  }

  return (
    <div className="screen-container">
      {!isCameraFullScreen ? (
        <header className="screen-appbar">
          <button
            className="screen-back-button"
            aria-label="Kembali ke beranda"
            onClick={props.onBack}
            type="button"
          >
            <span aria-hidden="true">←</span>
          </button>
          <h1 className="screen-title">{label}</h1>
        </header>
      ) : null}

      <div className={isCameraFullScreen ? undefined : 'screen-body'}>
        <AttendanceCapturePanel
          session={props.session}
          runtimeConfig={props.runtimeConfig}
          attendanceType={typeValue}
          connectionState="online"
          onAttendanceRecorded={handleAttendanceRecorded}
          onCameraFullScreen={setIsCameraFullScreen}
        />
      </div>
    </div>
  );
}
