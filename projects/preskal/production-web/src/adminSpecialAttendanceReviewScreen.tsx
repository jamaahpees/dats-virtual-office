import { useCallback, useEffect, useMemo, useState } from 'react';
import { appRoutes, type AppRoute, type AuthSessionSnapshot } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import {
  formatRequesterName,
  specialAttendanceContract,
  type SpecialAttendanceRequestRecord,
  type SpecialAttendanceReviewStatus,
} from './contracts/specialAttendance';
import {
  fetchAdminSpecialAttendanceRequests,
  reviewSpecialAttendanceRequestWithMoveWebhook,
} from './specialAttendanceService';
import {
  getSpecialAttendanceStatusLabel,
  getSpecialAttendanceStatusTone,
  sortSpecialAttendanceRequests,
} from './specialAttendanceStatusScreen';

interface AdminSpecialAttendanceReviewScreenProps {
  session: AuthSessionSnapshot;
  runtimeConfig: RuntimeConfig;
  onNavigate: (route: AppRoute) => void;
}

interface ReviewDrafts {
  [reviewKey: string]: string;
}

const typeLabels = {
  izin: 'Izin',
  sakit: 'Sakit',
  cuti: 'Cuti',
} as const;

export function getSpecialAttendanceReviewKey(request: SpecialAttendanceRequestRecord) {
  return `${request.requester_identity}:${request.type}:${request.selected_date}`;
}

export function canReviewSpecialAttendanceRequest(request: SpecialAttendanceRequestRecord) {
  return request.review_status === 'pending';
}

export function getSpecialAttendanceReviewBlockedMessage(request: SpecialAttendanceRequestRecord) {
  return `Pengajuan ${typeLabels[request.type]} tanggal ${request.selected_date} sudah ${getSpecialAttendanceStatusLabel(request.review_status)} dan tidak bisa direview lagi.`;
}

export function validateSpecialAttendanceRejectReason(reason: string) {
  const normalized = reason.trim();
  if (!normalized) {
    throw new Error('Alasan penolakan wajib diisi sebelum menolak pengajuan.');
  }

  return normalized;
}

export function SpecialAttendanceReviewQueue(props: {
  requests: SpecialAttendanceRequestRecord[];
  isBusy: boolean;
  reasonDrafts: ReviewDrafts;
  onReasonDraftChange: (reviewKey: string, value: string) => void;
  onApprove: (request: SpecialAttendanceRequestRecord) => void;
  onReject: (request: SpecialAttendanceRequestRecord) => void;
}) {
  if (props.requests.length === 0) {
    return (
      <div className="status-banner neutral" role="status">
        Belum ada request pending untuk direview.
      </div>
    );
  }

  return (
    <div className="special-attendance-history-list" data-testid="special-attendance-review-queue">
      {props.requests.map((request) => {
        const reviewKey = getSpecialAttendanceReviewKey(request);
        const reviewable = canReviewSpecialAttendanceRequest(request);
        const reasonValue = props.reasonDrafts[reviewKey] ?? '';

        return (
          <article className="special-attendance-history-item" key={reviewKey}>
            <div>
              <strong>
                {typeLabels[request.type]} • {request.selected_date}
              </strong>
              <p>{formatRequesterName(request.requester_name, request.requester_identity)}</p>
              <p>{request.attendance_time}</p>
              <p>{request.keterangan ?? 'Tanpa keterangan tambahan.'}</p>
              {request.review_status === 'rejected' && request.reject_reason ? (
                <p>Alasan tolak: {request.reject_reason}</p>
              ) : null}
              {!reviewable ? <p>Status ini sudah final dan tidak bisa diubah.</p> : null}
            </div>

            <div className="stack">
              <span className={`dashboard-state-badge ${getSpecialAttendanceStatusTone(request.review_status)}`}>
                {getSpecialAttendanceStatusLabel(request.review_status)}
              </span>

              {reviewable ? (
                <label className="field">
                  <span>Alasan penolakan (wajib jika tolak)</span>
                  <textarea
                    rows={3}
                    value={reasonValue}
                    onChange={(event) => props.onReasonDraftChange(reviewKey, event.target.value)}
                    placeholder="Tulis alasan penolakan sebelum menekan tombol Tolak."
                  />
                </label>
              ) : null}

              <div className="button-row">
                <button
                  className="primary-button"
                  type="button"
                  disabled={!reviewable || props.isBusy}
                  onClick={() => props.onApprove(request)}
                >
                  Setujui
                </button>
                <button
                  className="secondary-button"
                  type="button"
                  disabled={!reviewable || props.isBusy}
                  onClick={() => props.onReject(request)}
                >
                  Tolak
                </button>
              </div>
            </div>
          </article>
        );
      })}
    </div>
  );
}

export function AdminSpecialAttendanceReviewScreen(props: AdminSpecialAttendanceReviewScreenProps) {
  const [requests, setRequests] = useState<SpecialAttendanceRequestRecord[]>([]);
  const [reasonDrafts, setReasonDrafts] = useState<ReviewDrafts>({});
  const [isLoading, setIsLoading] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [statusMessage, setStatusMessage] = useState<{ tone: 'success' | 'warning' | 'error'; text: string } | null>(null);

  const clientDependencies = useMemo(
    () => ({ config: props.runtimeConfig, session: props.session }),
    [props.runtimeConfig, props.session],
  );

  const pendingRequests = useMemo(
    () => sortSpecialAttendanceRequests(requests).filter(canReviewSpecialAttendanceRequest),
    [requests],
  );

  const counts = useMemo(
    () => ({
      pending: requests.filter((request) => request.review_status === 'pending').length,
      approved: requests.filter((request) => request.review_status === 'approved').length,
      rejected: requests.filter((request) => request.review_status === 'rejected').length,
    }),
    [requests],
  );

  const refreshRequests = useCallback(async () => {
    setIsLoading(true);
    try {
      const fetchedRequests = await fetchAdminSpecialAttendanceRequests(clientDependencies);
      setRequests(sortSpecialAttendanceRequests(fetchedRequests));
      setStatusMessage(null);
    } catch (error) {
      setRequests([]);
      setStatusMessage({
        tone: 'warning',
        text: error instanceof Error ? error.message : 'Antrian review belum dapat dimuat.',
      });
    } finally {
      setIsLoading(false);
    }
  }, [clientDependencies]);

  useEffect(() => {
    if (props.session.session.role !== 'admin') {
      return;
    }

    void refreshRequests();
  }, [props.session.session.role, refreshRequests]);

  async function submitReview(request: SpecialAttendanceRequestRecord, reviewStatus: SpecialAttendanceReviewStatus) {
    const reviewKey = getSpecialAttendanceReviewKey(request);

    if (!canReviewSpecialAttendanceRequest(request)) {
      setStatusMessage({
        tone: 'error',
        text: getSpecialAttendanceReviewBlockedMessage(request),
      });
      return;
    }

    let rejectReason: string | null = null;
    if (reviewStatus === 'rejected') {
      try {
        rejectReason = validateSpecialAttendanceRejectReason(reasonDrafts[reviewKey] ?? '');
      } catch (error) {
        setStatusMessage({
          tone: 'error',
          text: error instanceof Error ? error.message : 'Alasan penolakan wajib diisi sebelum menolak pengajuan.',
        });
        return;
      }
    }

    setIsSubmitting(true);
    setStatusMessage(null);
    try {
      const updatedRequest = await reviewSpecialAttendanceRequestWithMoveWebhook(clientDependencies, {
        p_requester_identity: request.requester_identity,
        p_type: request.type,
        p_selected_date: request.selected_date,
        p_review_status: reviewStatus,
        p_reject_reason: rejectReason,
      });

      setRequests((current) =>
        sortSpecialAttendanceRequests(
          current.map((item) =>
            getSpecialAttendanceReviewKey(item) === reviewKey ? updatedRequest : item,
          ),
        ),
      );
      setReasonDrafts((current) => {
        const next = { ...current };
        delete next[reviewKey];
        return next;
      });
      setStatusMessage({
        tone: 'success',
        text: `Pengajuan ${typeLabels[request.type]} tanggal ${request.selected_date} berhasil ${reviewStatus === 'approved' ? 'disetujui' : 'ditolak'}.`,
      });
    } catch (error) {
      setStatusMessage({
        tone: 'error',
        text: error instanceof Error ? error.message : 'Review pengajuan khusus gagal diproses.',
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  if (props.session.session.role !== 'admin') {
    return (
      <section className="card special-attendance-card" aria-live="polite">
        <p className="eyebrow">Modul admin diblokir</p>
        <h2>Review pengajuan khusus hanya untuk admin</h2>
        <div className="status-banner warning" role="status">
          Role non-admin akan tetap diarahkan ke dashboard pegawai oleh guard yang sudah ada.
        </div>
      </section>
    );
  }

  return (
    <div className="special-attendance-layout" data-testid="admin-special-attendance-review-screen">
      <section className="card special-attendance-card">
        <div className="special-attendance-header-row">
          <div>
            <p className="eyebrow">Pengajuan khusus</p>
            <h2>Review Pengajuan Khusus</h2>
            <p className="subtitle">Antrian admin hanya menampilkan request pending dan mempertahankan guard status final di UI.</p>
          </div>

          <div className="button-row">
            <button className="secondary-button" type="button" onClick={() => props.onNavigate(appRoutes.admin)}>
              Kembali ke dashboard
            </button>
            <button className="secondary-button" type="button" onClick={() => void refreshRequests()} disabled={isLoading || isSubmitting}>
              {isLoading ? 'Memuat…' : 'Muat ulang'}
            </button>
          </div>
        </div>

        <dl className="summary-grid" aria-label="Ringkasan review admin">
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
          <div>
            <dt>Route</dt>
            <dd>{specialAttendanceContract.adminReviewRoute}</dd>
          </div>
        </dl>

        {statusMessage ? (
          <div className={`status-banner ${statusMessage.tone}`} role="status">
            {statusMessage.text}
          </div>
        ) : null}

        {!isLoading && pendingRequests.length === 0 ? (
          <div className="status-banner neutral" role="status">
            Belum ada request pending untuk direview.
          </div>
        ) : null}
      </section>

      <section className="card special-attendance-card">
        <div className="special-attendance-header-row">
          <div>
            <p className="eyebrow">Antrian review</p>
            <h2>Pending Request</h2>
            <p className="subtitle">Approve dan reject hanya aktif untuk status pending. Reject wajib mengisi alasan.</p>
          </div>
        </div>

        <SpecialAttendanceReviewQueue
          requests={pendingRequests}
          isBusy={isLoading || isSubmitting}
          reasonDrafts={reasonDrafts}
          onReasonDraftChange={(reviewKey, value) =>
            setReasonDrafts((current) => ({
              ...current,
              [reviewKey]: value,
            }))
          }
          onApprove={(request) => void submitReview(request, 'approved')}
          onReject={(request) => void submitReview(request, 'rejected')}
        />
      </section>
    </div>
  );
}
