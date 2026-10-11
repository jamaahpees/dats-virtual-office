import { useCallback, useEffect, useMemo, useState } from 'react';
import { appRoutes, type AppRoute, type AuthSessionSnapshot } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import {
  formatRequesterName,
  type SpecialAttendanceRequestRecord,
  type SpecialAttendanceReviewStatus,
} from './contracts/specialAttendance';
import { resolveSpecialAttendanceRequesterIdentity } from './specialAttendanceIdentity';
import { fetchUserSpecialAttendanceRequests } from './specialAttendanceService';

interface SpecialAttendanceStatusScreenProps {
  session: AuthSessionSnapshot;
  runtimeConfig: RuntimeConfig;
  onNavigate: (route: AppRoute) => void;
}

const reviewStatusLabels: Record<SpecialAttendanceReviewStatus, string> = {
  pending: 'Pending',
  approved: 'Approved',
  rejected: 'Rejected',
};

const reviewStatusTones: Record<SpecialAttendanceReviewStatus, 'warning' | 'success' | 'error'> = {
  pending: 'warning',
  approved: 'success',
  rejected: 'error',
};

const typeLabels = {
  izin: 'Izin',
  sakit: 'Sakit',
  cuti: 'Cuti',
} as const;

export function filterOwnSpecialAttendanceRequests(
  requests: SpecialAttendanceRequestRecord[],
  requesterIdentity: string,
) {
  const normalizedIdentity = requesterIdentity.trim();
  if (!normalizedIdentity) {
    return [];
  }

  return requests.filter((request) => request.requester_identity.trim() === normalizedIdentity);
}

export function sortSpecialAttendanceRequests(requests: SpecialAttendanceRequestRecord[]) {
  return [...requests].sort((left, right) => {
    const createdAtCompare = right.created_at.localeCompare(left.created_at);
    if (createdAtCompare !== 0) {
      return createdAtCompare;
    }

    const selectedDateCompare = right.selected_date.localeCompare(left.selected_date);
    if (selectedDateCompare !== 0) {
      return selectedDateCompare;
    }

    return right.updated_at.localeCompare(left.updated_at);
  });
}

export function getSpecialAttendanceStatusTone(status: SpecialAttendanceReviewStatus) {
  return reviewStatusTones[status];
}

export function getSpecialAttendanceStatusLabel(status: SpecialAttendanceReviewStatus) {
  return reviewStatusLabels[status];
}

function formatRequestDate(request: SpecialAttendanceRequestRecord) {
  if (request.end_date) {
    return `${request.selected_date} → ${request.end_date}`;
  }

  return request.selected_date;
}

function getSummaryCounts(requests: SpecialAttendanceRequestRecord[]) {
  return {
    pending: requests.filter((request) => request.review_status === 'pending').length,
    approved: requests.filter((request) => request.review_status === 'approved').length,
    rejected: requests.filter((request) => request.review_status === 'rejected').length,
  };
}

export function SpecialAttendanceStatusView(props: {
  requesterIdentity: string;
  requests: SpecialAttendanceRequestRecord[];
  isLoading: boolean;
  errorMessage: string | null;
  onNavigate: (route: AppRoute) => void;
  onRefresh: () => void;
}) {
  const visibleRequests = useMemo(
    () => sortSpecialAttendanceRequests(filterOwnSpecialAttendanceRequests(props.requests, props.requesterIdentity)),
    [props.requesterIdentity, props.requests],
  );
  const counts = getSummaryCounts(visibleRequests);

  return (
    <div className="special-attendance-layout" data-testid="special-attendance-status-screen">
      <section className="card special-attendance-card">
        <div className="special-attendance-header-row">
          <div>
            <p className="eyebrow">Pengajuan khusus</p>
            <h2>Status Pengajuan Saya</h2>
            <p className="subtitle">
              Daftar ini hanya menampilkan status milik akun aktif dengan identity fallback aman.
            </p>
          </div>

          <div className="button-row">
            <button className="secondary-button" type="button" onClick={props.onRefresh} disabled={props.isLoading}>
              {props.isLoading ? 'Memuat…' : 'Muat ulang'}
            </button>
            <button className="secondary-button" type="button" onClick={() => props.onNavigate(appRoutes.user)}>
              Kembali ke dashboard
            </button>
          </div>
        </div>

        <dl className="summary-grid" aria-label="Ringkasan status pengajuan khusus">
          <div>
            <dt>Requester identity</dt>
            <dd>{props.requesterIdentity}</dd>
          </div>
          <div>
            <dt>Total request</dt>
            <dd>{visibleRequests.length}</dd>
          </div>
          <div>
            <dt>Pending</dt>
            <dd>{counts.pending}</dd>
          </div>
          <div>
            <dt>Approved</dt>
            <dd>{counts.approved}</dd>
          </div>
          <div>
            <dt>Rejected</dt>
            <dd>{counts.rejected}</dd>
          </div>
        </dl>

        {props.errorMessage ? (
          <div className="status-banner warning" role="status">
            {props.errorMessage}
          </div>
        ) : null}

        {!props.isLoading && visibleRequests.length === 0 ? (
          <div className="status-banner neutral" role="status">
            Belum ada status pengajuan khusus untuk identity aktif ini.
          </div>
        ) : null}
      </section>

      <section className="card special-attendance-card">
        <div className="special-attendance-header-row">
          <div>
            <p className="eyebrow">Riwayat status</p>
            <h2>Status Pengajuan Saya</h2>
            <p className="subtitle">Status pending, approved, dan rejected ditampilkan dengan badge yang konsisten.</p>
          </div>
        </div>

        <div className="special-attendance-history-list">
          {visibleRequests.map((request) => (
            <article className="special-attendance-history-item" key={`${request.type}:${request.selected_date}:${request.created_at}`}>
              <div>
                <strong>
                  {typeLabels[request.type]} • {formatRequestDate(request)}
                </strong>
                <p>{request.keterangan ?? 'Tanpa keterangan tambahan.'}</p>
                {/* Deviation (user-approved): web shows Nama (identity) for consistency with the admin queue; Flutter user-side does not */}
                <p>
                  {request.attendance_time} • {formatRequesterName(request.requester_name, props.requesterIdentity)}
                </p>
                {request.review_status === 'rejected' && request.reject_reason ? (
                  <p>Alasan tolak: {request.reject_reason}</p>
                ) : null}
              </div>

              <span className={`dashboard-state-badge ${getSpecialAttendanceStatusTone(request.review_status)}`}>
                {getSpecialAttendanceStatusLabel(request.review_status)}
              </span>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}

export function SpecialAttendanceStatusScreen(props: SpecialAttendanceStatusScreenProps) {
  const requesterIdentity = useMemo(
    () => resolveSpecialAttendanceRequesterIdentity(props.session),
    [props.session],
  );
  const [requests, setRequests] = useState<SpecialAttendanceRequestRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const refreshRequests = useCallback(async () => {
    setIsLoading(true);
    try {
      const fetchedRequests = await fetchUserSpecialAttendanceRequests(
        { config: props.runtimeConfig },
        requesterIdentity,
      );
      setRequests(sortSpecialAttendanceRequests(fetchedRequests));
      setErrorMessage(null);
    } catch (error) {
      setRequests([]);
      setErrorMessage(error instanceof Error ? error.message : 'Status pengajuan belum dapat dimuat.');
    } finally {
      setIsLoading(false);
    }
  }, [props.runtimeConfig, requesterIdentity]);

  useEffect(() => {
    void refreshRequests();
  }, [refreshRequests]);

  return (
    <SpecialAttendanceStatusView
      requesterIdentity={requesterIdentity}
      requests={requests}
      isLoading={isLoading}
      errorMessage={errorMessage}
      onNavigate={props.onNavigate}
      onRefresh={() => void refreshRequests()}
    />
  );
}
