import { useEffect, useMemo, useRef, useState, type ChangeEvent, type FormEvent } from 'react';
import { appRoutes, type AppRoute, type AuthSessionSnapshot } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import { identityTypeValue } from './contracts/profile';
import {
  specialAttendanceTypeValues,
  type SpecialAttendanceRequestRecord,
  type SpecialAttendanceType,
} from './contracts/specialAttendance';
import {
  computeSpecialAttendanceOverlap,
  getMonthBounds,
  submitSpecialAttendanceRequests,
  validateSpecialAttendanceRange,
  type SubmitSpecialAttendanceRequestsResult,
} from './specialAttendanceRequestFlow';
import {
  createSpecialAttendanceRequest,
  fetchUserSpecialAttendanceRequests,
  uploadSpecialAttendanceAttachment,
} from './specialAttendanceService';
import { resolveSpecialAttendanceRequesterIdentity } from './specialAttendanceIdentity';

interface SpecialAttendanceRequestScreenProps {
  session: AuthSessionSnapshot;
  runtimeConfig: RuntimeConfig;
  onNavigate: (route: AppRoute) => void;
  now?: Date;
}

interface SelectedAttachment {
  file: File;
  previewUrl: string | null;
}

type AttachmentSource = 'camera' | 'gallery' | 'document';

const typeLabels: Record<SpecialAttendanceType, string> = {
  izin: 'Izin',
  sakit: 'Sakit',
  cuti: 'Cuti',
};

const attachmentSourceLabels: Record<AttachmentSource, string> = {
  camera: 'Kamera',
  gallery: 'Galeri',
  document: 'PDF',
};

function toMonthKey(value: Date) {
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}`;
}

function toDateInputValue(value: Date) {
  return value.toISOString().slice(0, 10);
}

function formatSubmissionSummary(result: SubmitSpecialAttendanceRequestsResult) {
  const parts: string[] = [];
  if (result.submittedDates.length > 0) {
    parts.push(`${result.submittedDates.length} hari berhasil dikirim sebagai pending.`);
  }
  if (result.duplicateDates.length > 0) {
    parts.push(`${result.duplicateDates.length} hari bentrok/duplikat dilewati: ${result.duplicateDates.join(', ')}.`);
  }
  if (result.networkDates.length > 0) {
    parts.push(`${result.networkDates.length} hari belum terkirim karena kendala jaringan: ${result.networkDates.join(', ')}.`);
  }
  if (result.failedDates.length > 0) {
    parts.push(`${result.failedDates.length} hari gagal diproses layanan: ${result.failedDates.join(', ')}.`);
  }

  return parts.join(' ');
}

export function getSubmissionStatusTone(result: SubmitSpecialAttendanceRequestsResult) {
  if (
    result.failedDates.length > 0 &&
    result.submittedDates.length === 0 &&
    result.networkDates.length === 0 &&
    result.duplicateDates.length === 0
  ) {
    return 'error' as const;
  }

  if (
    result.failedDates.length > 0 ||
    result.networkDates.length > 0 ||
    result.duplicateDates.length > 0
  ) {
    return 'warning' as const;
  }

  return 'success' as const;
}

function sortRequests(requests: SpecialAttendanceRequestRecord[]) {
  return [...requests].sort((left, right) => right.selected_date.localeCompare(left.selected_date));
}

export function SpecialAttendanceRoutePlaceholder(props: {
  title: string;
  description: string;
  backRoute: AppRoute;
  onNavigate: (route: AppRoute) => void;
}) {
  return (
    <section className="card special-attendance-card">
      <div className="special-attendance-header-row">
        <div>
          <p className="eyebrow">Special attendance route</p>
          <h2>{props.title}</h2>
          <p className="subtitle">{props.description}</p>
        </div>
        <button className="secondary-button" type="button" onClick={() => props.onNavigate(props.backRoute)}>
          Kembali ke dashboard
        </button>
      </div>
    </section>
  );
}

export function SpecialAttendanceRequestScreen(props: SpecialAttendanceRequestScreenProps) {
  const cameraInputRef = useRef<HTMLInputElement | null>(null);
  const galleryInputRef = useRef<HTMLInputElement | null>(null);
  const documentInputRef = useRef<HTMLInputElement | null>(null);
  const activeMonth = useMemo(() => toMonthKey(props.now ?? new Date()), [props.now]);
  const { minDate, maxDate } = useMemo(() => getMonthBounds(activeMonth), [activeMonth]);
  const defaultDate = useMemo(() => {
    const nowValue = props.now ?? new Date();
    const today = toDateInputValue(nowValue);
    if (today < minDate) {
      return minDate;
    }
    if (today > maxDate) {
      return maxDate;
    }
    return today;
  }, [maxDate, minDate, props.now]);

  const [requestType, setRequestType] = useState<SpecialAttendanceType>('izin');
  const [startDate, setStartDate] = useState(defaultDate);
  const [endDate, setEndDate] = useState('');
  const [attendanceTime, setAttendanceTime] = useState('08:00');
  const [keterangan, setKeterangan] = useState('');
  const [attachment, setAttachment] = useState<SelectedAttachment | null>(null);
  const [attachmentSource, setAttachmentSource] = useState<AttachmentSource | null>(null);
  const [existingRequests, setExistingRequests] = useState<SpecialAttendanceRequestRecord[]>([]);
  const [isLoadingRequests, setIsLoadingRequests] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [statusMessage, setStatusMessage] = useState<{
    tone: 'neutral' | 'success' | 'warning' | 'error';
    text: string;
  } | null>(null);

  const normalizedIdentityNumber = resolveSpecialAttendanceRequesterIdentity(props.session);
  const requesterIdentity = normalizedIdentityNumber;

  async function refreshRequests() {
    setIsLoadingRequests(true);
    try {
      const requests = await fetchUserSpecialAttendanceRequests(
        { config: props.runtimeConfig },
        requesterIdentity,
      );
      setExistingRequests(sortRequests(requests));
      setStatusMessage(null);
    } catch (error) {
      setExistingRequests([]);
      setStatusMessage({
        tone: 'warning',
        text: error instanceof Error ? error.message : 'Riwayat pengajuan belum dapat dimuat.',
      });
    } finally {
      setIsLoadingRequests(false);
    }
  }

  useEffect(() => {
    void refreshRequests();
  }, []);

  useEffect(() => {
    return () => {
      if (attachment?.previewUrl) {
        URL.revokeObjectURL(attachment.previewUrl);
      }
    };
  }, [attachment]);

  const rangeState = useMemo(() => {
    try {
      return {
        kind: 'valid' as const,
        value: validateSpecialAttendanceRange({
          activeMonth,
          startDate,
          endDate,
        }),
      };
    } catch (error) {
      return {
        kind: 'invalid' as const,
        message: error instanceof Error ? error.message : 'Rentang tanggal tidak valid.',
      };
    }
  }, [activeMonth, endDate, startDate]);

  const overlapState = useMemo(() => {
    if (rangeState.kind !== 'valid') {
      return null;
    }

    return computeSpecialAttendanceOverlap(existingRequests, requestType, rangeState.value.dates);
  }, [existingRequests, rangeState, requestType]);

  function handleAttachmentChange(source: AttachmentSource, event: ChangeEvent<HTMLInputElement>) {
    const nextFile = event.target.files?.[0] ?? null;
    if (attachment?.previewUrl) {
      URL.revokeObjectURL(attachment.previewUrl);
    }

    if (!nextFile) {
      setAttachment(null);
      setAttachmentSource(null);
      return;
    }

    const previewUrl = nextFile.type.startsWith('image/') ? URL.createObjectURL(nextFile) : null;
    setAttachment({
      file: nextFile,
      previewUrl,
    });
    setAttachmentSource(source);
    setStatusMessage(null);
  }

  function openAttachmentPicker(source: AttachmentSource) {
    if (source === 'camera') {
      cameraInputRef.current?.click();
      return;
    }

    if (source === 'gallery') {
      galleryInputRef.current?.click();
      return;
    }

    documentInputRef.current?.click();
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setStatusMessage(null);

    if (!attachment) {
      setStatusMessage({
        tone: 'error',
        text: 'Lampiran wajib dipilih sebelum pengajuan dikirim.',
      });
      return;
    }

    if (rangeState.kind !== 'valid') {
      setStatusMessage({
        tone: 'error',
        text: rangeState.message,
      });
      return;
    }

    const overlap = overlapState ?? {
      blockedDates: [],
      validDates: rangeState.value.dates,
    };

    if (overlap.validDates.length === 0) {
      setStatusMessage({
        tone: 'warning',
        text: `Semua tanggal pada rentang ini sudah diajukan untuk ${typeLabels[requestType].toLowerCase()}: ${overlap.blockedDates.join(', ')}.`,
      });
      return;
    }

    setIsSubmitting(true);
    try {
      const result = await submitSpecialAttendanceRequests(
        {
          uploadAttachment: (payload) =>
            uploadSpecialAttendanceAttachment({ config: props.runtimeConfig }, payload),
          createRequest: (payload) => createSpecialAttendanceRequest({ config: props.runtimeConfig }, payload),
        },
        {
          requesterIdentity,
          type: requestType,
          attendanceTime,
          keterangan: keterangan.trim() || null,
          attachmentFile: attachment.file,
          attachmentFileName: attachment.file.name,
          requesterName: props.session.profile.fullName,
          identityType: identityTypeValue,
          identityNumber: normalizedIdentityNumber,
          nikNip: normalizedIdentityNumber,
          username: props.session.session.username,
          dates: overlap.validDates,
          prevalidatedDuplicateDates: overlap.blockedDates,
        },
      );

      if (result.submittedDates.length > 0) {
        await refreshRequests();
      }

      setStatusMessage({
        tone: getSubmissionStatusTone(result),
        text: formatSubmissionSummary(result),
      });

      if (result.submittedDates.length > 0) {
        if (attachment.previewUrl) {
          URL.revokeObjectURL(attachment.previewUrl);
        }
        setAttachment(null);
        setEndDate('');
        setKeterangan('');
      }
    } catch (error) {
      setStatusMessage({
        tone: 'error',
        text: error instanceof Error ? error.message : 'Pengajuan khusus gagal diproses.',
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  const activeMonthRequests = existingRequests.filter((request) => request.selected_date.startsWith(activeMonth));

  return (
    <div className="special-attendance-layout" data-testid="special-attendance-request-screen">
      <section className="card special-attendance-card">
        <div className="special-attendance-header-row">
          <div>
            <p className="eyebrow">Pengajuan khusus</p>
            <h2>Ajukan Izin / Sakit / Cuti</h2>
            <p className="subtitle">
              Pengajuan diproses per hari agar overlap parsial bisa ditolak tanpa membatalkan tanggal lain yang masih valid. Untuk lampiran,
              web mobile kini mengikuti Android dengan pilihan kamera atau galeri yang eksplisit.
            </p>
          </div>

          <div className="button-row">
            <button className="secondary-button" type="button" onClick={() => props.onNavigate(appRoutes.user)}>
              Kembali ke dashboard
            </button>
          </div>
        </div>

        <dl className="summary-grid" aria-label="Ringkasan pengajuan khusus">
          <div>
            <dt>Requester identity</dt>
            <dd>{requesterIdentity}</dd>
          </div>
          <div>
            <dt>Bulan aktif</dt>
            <dd>{activeMonth}</dd>
          </div>
          <div>
            <dt>Riwayat bulan ini</dt>
            <dd>{isLoadingRequests ? 'Memuat…' : `${activeMonthRequests.length} request`}</dd>
          </div>
        </dl>

        {statusMessage ? (
          <div className={`status-banner ${statusMessage.tone}`} role="status">
            {statusMessage.text}
          </div>
        ) : null}

        <form className="special-attendance-form" onSubmit={handleSubmit}>
          <section className="special-attendance-source-card" aria-label="Pilih sumber lampiran pengajuan khusus">
            <div>
              <strong>Pilih sumber lampiran</strong>
              <p>Gunakan kamera, galeri, atau PDF tanpa mengubah alur submit backend yang sudah aktif.</p>
            </div>

            <div className="special-attendance-source-grid">
              <button className="secondary-button special-attendance-source-button" type="button" onClick={() => openAttachmentPicker('camera')}>
                📷 Kamera
              </button>
              <button className="secondary-button special-attendance-source-button" type="button" onClick={() => openAttachmentPicker('gallery')}>
                🖼️ Galeri
              </button>
              <button className="secondary-button special-attendance-source-button" type="button" onClick={() => openAttachmentPicker('document')}>
                📄 PDF
              </button>
            </div>

            <p className="special-attendance-source-note">
              Di handphone, tombol kamera akan membuka kamera perangkat bila browser mendukung. Gunakan PDF untuk surat resmi jika diperlukan.
            </p>

            <input
              ref={cameraInputRef}
              className="special-attendance-hidden-input"
              type="file"
              accept="image/*"
              capture="environment"
              onChange={(event) => handleAttachmentChange('camera', event)}
            />
            <input
              ref={galleryInputRef}
              className="special-attendance-hidden-input"
              type="file"
              accept="image/*"
              onChange={(event) => handleAttachmentChange('gallery', event)}
            />
            <input
              ref={documentInputRef}
              className="special-attendance-hidden-input"
              type="file"
              accept=".pdf,image/*"
              onChange={(event) => handleAttachmentChange('document', event)}
            />
          </section>

          <div className="special-attendance-grid">
            <label className="field">
              <span>Tipe pengajuan</span>
              <select value={requestType} onChange={(event) => setRequestType(event.target.value as SpecialAttendanceType)}>
                {specialAttendanceTypeValues.map((type) => (
                  <option key={type} value={type}>
                    {typeLabels[type]}
                  </option>
                ))}
              </select>
            </label>

            <label className="field">
              <span>Tanggal mulai</span>
              <input type="date" value={startDate} min={minDate} max={maxDate} onChange={(event) => setStartDate(event.target.value)} />
            </label>

            <label className="field">
              <span>Tanggal akhir (opsional)</span>
              <input type="date" value={endDate} min={startDate || minDate} max={maxDate} onChange={(event) => setEndDate(event.target.value)} />
            </label>

            <label className="field">
              <span>Jam pengajuan</span>
              <input type="time" value={attendanceTime} onChange={(event) => setAttendanceTime(event.target.value)} />
            </label>
          </div>

          <label className="field">
            <span>Keterangan</span>
            <textarea
              rows={4}
              value={keterangan}
              onChange={(event) => setKeterangan(event.target.value)}
              placeholder="Tuliskan alasan singkat pengajuan khusus."
            />
          </label>

          <label className="field">
            <span>Lampiran</span>
            <input type="file" accept="image/*,.pdf" onChange={(event) => handleAttachmentChange('document', event)} />
            <small className="field-hint">
              Tetap tersedia sebagai fallback browser. Untuk pengalaman seperti Android, pakai tombol Kamera atau Galeri di atas.
            </small>
          </label>

          {attachment ? (
            <section className="special-attendance-attachment-preview" aria-label="Preview lampiran">
              <div>
                <div className="special-attendance-preview-heading">
                  <strong>{attachment.file.name}</strong>
                  {attachmentSource ? <span className="dashboard-menu-pill dashboard-menu-pill-muted">{attachmentSourceLabels[attachmentSource]}</span> : null}
                </div>
                <p>
                  {(attachment.file.size / 1024).toFixed(1)} KB • {attachment.file.type || 'application/octet-stream'}
                </p>
              </div>
              {attachment.previewUrl ? <img src={attachment.previewUrl} alt="Preview lampiran pengajuan khusus" /> : null}
            </section>
          ) : null}

          {rangeState.kind === 'invalid' ? (
            <div className="status-banner warning" role="status">
              {rangeState.message}
            </div>
          ) : null}

          {rangeState.kind === 'valid' ? (
            <section className="special-attendance-validation-card" aria-label="Validasi rentang pengajuan">
              <div>
                <strong>{rangeState.value.dates.length} hari akan diproses</strong>
                <p>{rangeState.value.dates.join(', ')}</p>
              </div>

              <div>
                <strong>{overlapState?.blockedDates.length ?? 0} hari bentrok</strong>
                <p>
                  {overlapState && overlapState.blockedDates.length > 0
                    ? overlapState.blockedDates.join(', ')
                    : 'Belum ada overlap pada rentang ini.'}
                </p>
              </div>
            </section>
          ) : null}

          <div className="button-row">
            <button className="primary-button" type="submit" disabled={isSubmitting || isLoadingRequests}>
              {isSubmitting ? 'Mengirim Pengajuan...' : 'Kirim Pengajuan Khusus'}
            </button>
          </div>
        </form>
      </section>

      <section className="card special-attendance-card">
        <div className="special-attendance-header-row">
          <div>
            <p className="eyebrow">Validasi overlap</p>
            <h2>Riwayat bulan aktif</h2>
            <p className="subtitle">Tanggal yang sudah ada untuk tipe yang sama akan ditandai sebagai bentrok sebelum submit dikirim.</p>
          </div>
          <button className="secondary-button" type="button" onClick={() => void refreshRequests()} disabled={isLoadingRequests || isSubmitting}>
            {isLoadingRequests ? 'Memuat…' : 'Muat ulang'}
          </button>
        </div>

        {activeMonthRequests.length === 0 ? (
          <div className="status-banner neutral" role="status">
            Belum ada request khusus pada bulan aktif.
          </div>
        ) : (
          <div className="special-attendance-history-list">
            {activeMonthRequests.map((request) => (
              <article className="special-attendance-history-item" key={`${request.type}:${request.selected_date}`}>
                <div>
                  <strong>
                    {typeLabels[request.type]} • {request.selected_date}
                  </strong>
                  <p>{request.keterangan ?? 'Tanpa keterangan tambahan.'}</p>
                </div>
                <span className={`dashboard-state-badge ${request.review_status === 'pending' ? 'warning' : request.review_status === 'approved' ? 'success' : 'error'}`}>
                  {request.review_status}
                </span>
              </article>
            ))}
          </div>
        )}
      </section>

      {isSubmitting ? (
        <div className="special-attendance-overlay" role="status" aria-live="assertive">
          <div className="card special-attendance-overlay-card">
            <p className="eyebrow">Sedang mengirim</p>
            <h2>Dalam proses, silakan menunggu...</h2>
            <p className="subtitle">Setiap tanggal diproses terpisah agar hari yang bentrok bisa ditolak tanpa membatalkan tanggal lain.</p>
          </div>
        </div>
      ) : null}
    </div>
  );
}
