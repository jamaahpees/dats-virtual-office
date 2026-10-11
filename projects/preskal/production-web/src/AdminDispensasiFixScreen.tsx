import React, { useEffect, useState } from 'react';
import type { AuthSessionSnapshot } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import type { AppUserRecord } from './contracts';
import type {
  AdminPreviewUsersResult,
  AdminApplyDispensasiResultRow,
  AdminPreviewFixAttendanceDataResult,
  AdminApplyFixAttendanceDataResult,
  AdminCleanerPreviewResult,
  AdminCleanerExecuteResult,
  AdminBatchSaResultRow,
} from './contracts/admin';
import {
  listAdminUsers,
  previewAdminUsers,
  applyAdminDispensasi,
  previewAdminFixAttendanceData,
  applyAdminFixAttendanceData,
  previewAdminCleaner,
  executeAdminCleaner,
  applyAdminBatchSa,
} from './adminUserClient';

export interface AdminDispensasiFixScreenProps {
  session: AuthSessionSnapshot;
  runtimeConfig: RuntimeConfig;
  onBack: () => void;
}

export function AdminDispensasiFixScreen(props: AdminDispensasiFixScreenProps) {
  const [activeMode, setActiveMode] = useState<'dispensasi' | 'fix' | 'cleaner' | 'pengajuan'>('dispensasi');

  // Dispensasi form state
  const [tanggal, setTanggal] = useState('');
  const [tanggalAkhir, setTanggalAkhir] = useState('');
  const [dateMode, setDateMode] = useState<'spesifik' | 'rentang'>('spesifik');
  const [scope, setScope] = useState<'spesifik' | 'batch'>('batch');
  const [selectedNik, setSelectedNik] = useState('');
  const [dispensasiType, setDispensasiType] = useState<'jam_kerja' | 'sa'>('jam_kerja');
  const [saType, setSaType] = useState<'izin' | 'sakit' | 'cuti'>('izin');
  const [jamMasuk, setJamMasuk] = useState('07:30');
  const [jamPulang, setJamPulang] = useState('16:00');
  const [jamMon1, setJamMon1] = useState('07:30');
  const [jamMon2, setJamMon2] = useState('10:00');
  const [jamMon3, setJamMon3] = useState('13:00');
  const [jamMon4, setJamMon4] = useState('15:30');
  const [mode, setMode] = useState<'skip_existing' | 'overwrite'>('skip_existing');
  const [reason, setReason] = useState('');

  // Fix form state
  const [fixNik, setFixNik] = useState('');
  const [fixTanggal, setFixTanggal] = useState('');
  const [fixTanggalAkhir, setFixTanggalAkhir] = useState('');
  const [fixDateMode, setFixDateMode] = useState<'spesifik' | 'rentang'>('spesifik');
  const [fixScope, setFixScope] = useState<'spesifik' | 'batch'>('spesifik');

  // Preview/result state
  const [dispensasiPreview, setDispensasiPreview] = useState<AdminPreviewUsersResult | null>(null);
  const [dispensasiResult, setDispensasiResult] = useState<AdminApplyDispensasiResultRow[] | null>(null);
  const [batchSaResult, setBatchSaResult] = useState<AdminBatchSaResultRow[] | null>(null);
  const [fixPreview, setFixPreview] = useState<AdminPreviewFixAttendanceDataResult[] | null>(null);
  const [fixResult, setFixResult] = useState<AdminApplyFixAttendanceDataResult[] | null>(null);

  // Cleaner form state
  const [cleanerTanggal, setCleanerTanggal] = useState('');
  const [cleanerTanggalAkhir, setCleanerTanggalAkhir] = useState('');
  const [cleanerDateMode, setCleanerDateMode] = useState<'spesifik' | 'rentang'>('spesifik');
  const [cleanerScope, setCleanerScope] = useState<'spesifik' | 'batch'>('batch');
  const [cleanerNik, setCleanerNik] = useState('');
  const [cleanerPreview, setCleanerPreview] = useState<AdminCleanerPreviewResult[] | null>(null);
  const [cleanerResult, setCleanerResult] = useState<AdminCleanerExecuteResult[] | null>(null);

  // UI state
  const [allUsers, setAllUsers] = useState<AppUserRecord[]>([]);
  const [isLoadingUsers, setIsLoadingUsers] = useState(true);
  const [isLoadingPreview, setIsLoadingPreview] = useState(false);
  const [isApplying, setIsApplying] = useState(false);
  const [statusMessage, setStatusMessage] = useState<{ tone: 'success' | 'warning' | 'error'; text: string } | null>(null);

  const clientDeps = { config: props.runtimeConfig, session: props.session };

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      setIsLoadingUsers(true);
      try {
        const users = await listAdminUsers(clientDeps);
        if (!cancelled) {
          setAllUsers(users);
        }
      } catch (error) {
        if (!cancelled) {
          setStatusMessage({ tone: 'error', text: error instanceof Error ? error.message : 'Gagal memuat daftar pengguna.' });
        }
      } finally {
        if (!cancelled) {
          setIsLoadingUsers(false);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  async function handlePreviewDispensasi() {
    if (!tanggal) {
      setStatusMessage({ tone: 'warning', text: 'Tanggal awal wajib diisi.' });
      return;
    }
    if (dateMode === 'rentang' && !tanggalAkhir) {
      setStatusMessage({ tone: 'warning', text: 'Tanggal akhir wajib diisi untuk mode rentang.' });
      return;
    }
    if (dateMode === 'rentang' && tanggalAkhir < tanggal) {
      setStatusMessage({ tone: 'warning', text: 'Tanggal akhir harus >= tanggal awal.' });
      return;
    }
    if (scope === 'spesifik' && !selectedNik) {
      setStatusMessage({ tone: 'warning', text: 'Pilih pengguna untuk mode spesifik.' });
      return;
    }

    setIsLoadingPreview(true);
    setStatusMessage(null);
    setDispensasiPreview(null);
    setDispensasiResult(null);
    setBatchSaResult(null);

    try {
      const preview = await previewAdminUsers(clientDeps, {
        p_start_date: tanggal,
        p_end_date: dateMode === 'rentang' ? tanggalAkhir : tanggal,
        p_target_nik: scope === 'spesifik' ? selectedNik : null,
        p_skip_sa_approved: dispensasiType === 'jam_kerja',
      });
      setDispensasiPreview(preview);
      setStatusMessage({ tone: 'success', text: 'Preview berhasil dimuat.' });
    } catch (error) {
      setStatusMessage({ tone: 'error', text: error instanceof Error ? error.message : 'Gagal memuat preview.' });
    } finally {
      setIsLoadingPreview(false);
    }
  }

  async function handleApplyDispensasi() {
    if (!tanggal) {
      setStatusMessage({ tone: 'warning', text: 'Tanggal awal wajib diisi.' });
      return;
    }
    if (dateMode === 'rentang' && !tanggalAkhir) {
      setStatusMessage({ tone: 'warning', text: 'Tanggal akhir wajib diisi untuk mode rentang.' });
      return;
    }
    if (dateMode === 'rentang' && tanggalAkhir < tanggal) {
      setStatusMessage({ tone: 'warning', text: 'Tanggal akhir harus >= tanggal awal.' });
      return;
    }
    if (dispensasiType === 'jam_kerja' && !reason.trim()) {
      setStatusMessage({ tone: 'warning', text: 'Alasan wajib diisi.' });
      return;
    }
    if (scope === 'spesifik' && !selectedNik) {
      setStatusMessage({ tone: 'warning', text: 'Pilih pengguna untuk mode spesifik.' });
      return;
    }

    const totalRecords = dispensasiPreview?.total_records || 0;
    const actionLabel = dispensasiType === 'jam_kerja' ? 'dispensasi' : `${saType.toUpperCase()}`;
    const confirmMsg = `Yakin menerapkan ${actionLabel}? Total ${totalRecords} record akan diproses.`;
    if (!window.confirm(confirmMsg)) {
      return;
    }

    setIsApplying(true);
    setStatusMessage(null);
    setDispensasiResult(null);
    setBatchSaResult(null);

    try {
      if (dispensasiType === 'jam_kerja') {
        // Jam Kerja mode
        const result = await applyAdminDispensasi(clientDeps, {
          p_start_date: tanggal,
          p_end_date: dateMode === 'rentang' ? tanggalAkhir : tanggal,
          p_target_nik: scope === 'spesifik' ? selectedNik : null,
          p_jam_masuk: jamMasuk + ':00',
          p_jam_pulang: jamPulang + ':00',
          p_jam_mon1: jamMon1 + ':00',
          p_jam_mon2: jamMon2 + ':00',
          p_jam_mon3: jamMon3 + ':00',
          p_jam_mon4: jamMon4 + ':00',
          p_reason: reason.trim(),
          p_mode: mode,
        });
        setDispensasiResult(result);
        setDispensasiPreview(null);
        setStatusMessage({ tone: 'success', text: 'Dispensasi berhasil diterapkan.' });
      } else {
        // Izin/Cuti/Sakit mode - batch SA
        const result = await applyAdminBatchSa(clientDeps, {
          p_start_date: tanggal,
          p_end_date: dateMode === 'rentang' ? tanggalAkhir : tanggal,
          p_sa_type: saType,
          p_target_nik: scope === 'spesifik' ? selectedNik : null,
        });
        setBatchSaResult(result);
        setStatusMessage({ tone: 'success', text: `${saType.toUpperCase()} berhasil diterapkan.` });
      }
    } catch (error) {
      setStatusMessage({ tone: 'error', text: error instanceof Error ? error.message : 'Gagal menerapkan.' });
    } finally {
      setIsApplying(false);
    }
  }

  async function handlePreviewFix() {
    if (!fixTanggal) {
      setStatusMessage({ tone: 'warning', text: 'Tanggal awal wajib diisi.' });
      return;
    }
    if (fixDateMode === 'rentang' && !fixTanggalAkhir) {
      setStatusMessage({ tone: 'warning', text: 'Tanggal akhir wajib diisi untuk mode rentang.' });
      return;
    }
    if (fixDateMode === 'rentang' && fixTanggalAkhir < fixTanggal) {
      setStatusMessage({ tone: 'warning', text: 'Tanggal akhir harus >= tanggal awal.' });
      return;
    }
    if (fixScope === 'spesifik' && !fixNik) {
      setStatusMessage({ tone: 'warning', text: 'Pilih pegawai untuk mode spesifik.' });
      return;
    }

    setIsLoadingPreview(true);
    setStatusMessage(null);
    setFixPreview(null);
    setFixResult(null);
    try {
      const preview = await previewAdminFixAttendanceData(clientDeps, {
        p_start_date: fixTanggal,
        p_end_date: fixDateMode === 'rentang' ? fixTanggalAkhir : fixTanggal,
        p_nik: fixScope === 'spesifik' ? fixNik : null,
      });
      setFixPreview(preview);
      setStatusMessage({ tone: 'success', text: 'Preview berhasil dimuat.' });
    } catch (error) {
      setStatusMessage({ tone: 'error', text: error instanceof Error ? error.message : 'Gagal memuat preview.' });
    } finally {
      setIsLoadingPreview(false);
    }
  }

  async function handleApplyFix() {
    if (!fixTanggal) {
      setStatusMessage({ tone: 'warning', text: 'Tanggal awal wajib diisi.' });
      return;
    }
    if (fixDateMode === 'rentang' && !fixTanggalAkhir) {
      setStatusMessage({ tone: 'warning', text: 'Tanggal akhir wajib diisi untuk mode rentang.' });
      return;
    }
    if (fixDateMode === 'rentang' && fixTanggalAkhir < fixTanggal) {
      setStatusMessage({ tone: 'warning', text: 'Tanggal akhir harus >= tanggal awal.' });
      return;
    }
    if (fixScope === 'spesifik' && !fixNik) {
      setStatusMessage({ tone: 'warning', text: 'Pilih pegawai untuk mode spesifik.' });
      return;
    }

    const recordCount = fixPreview?.length || 0;
    const confirmMsg = recordCount > 1
      ? `Yakin menerapkan perbaikan untuk ${recordCount} record?`
      : 'Yakin menerapkan perbaikan data absensi?';
    if (!window.confirm(confirmMsg)) {
      return;
    }

    setIsApplying(true);
    setStatusMessage(null);
    setFixResult(null);
    try {
      const result = await applyAdminFixAttendanceData(clientDeps, {
        p_start_date: fixTanggal,
        p_end_date: fixDateMode === 'rentang' ? fixTanggalAkhir : fixTanggal,
        p_nik: fixScope === 'spesifik' ? fixNik : null,
      });
      setFixResult(result);
      setStatusMessage({ tone: 'success', text: 'Perbaikan data berhasil diterapkan.' });
      setFixPreview(null);
    } catch (error) {
      setStatusMessage({ tone: 'error', text: error instanceof Error ? error.message : 'Gagal menerapkan perbaikan.' });
    } finally {
      setIsApplying(false);
    }
  }

  async function handlePreviewCleaner() {
    if (!cleanerTanggal) { setStatusMessage({ tone: 'warning', text: 'Tanggal awal wajib diisi.' }); return; }
    if (cleanerDateMode === 'rentang' && !cleanerTanggalAkhir) { setStatusMessage({ tone: 'warning', text: 'Tanggal akhir wajib diisi.' }); return; }
    if (cleanerDateMode === 'rentang' && cleanerTanggalAkhir < cleanerTanggal) { setStatusMessage({ tone: 'warning', text: 'Tanggal akhir >= tanggal awal.' }); return; }
    if (cleanerScope === 'spesifik' && !cleanerNik) { setStatusMessage({ tone: 'warning', text: 'Pilih pegawai.' }); return; }
    setIsLoadingPreview(true); setStatusMessage(null); setCleanerPreview(null); setCleanerResult(null);
    try {
      const result = await previewAdminCleaner(clientDeps, {
        p_start_date: cleanerTanggal,
        p_end_date: cleanerDateMode === 'rentang' ? cleanerTanggalAkhir : cleanerTanggal,
        p_target_nik: cleanerScope === 'spesifik' ? cleanerNik : null,
      });
      setCleanerPreview(result);
      setStatusMessage({ tone: 'success', text: `${result.length} data bentrok ditemukan.` });
    } catch (error) { setStatusMessage({ tone: 'error', text: error instanceof Error ? error.message : 'Gagal memuat preview.' }); }
    finally { setIsLoadingPreview(false); }
  }

  async function handleExecuteCleaner() {
    if (!cleanerPreview || cleanerPreview.length === 0) { setStatusMessage({ tone: 'warning', text: 'Preview dulu.' }); return; }
    if (!window.confirm(`HAPUS ${cleanerPreview.length} data absensi yang bentrok dengan izin/cuti/sakit? Data yang dihapus TIDAK bisa dikembalikan.`)) return;
    setIsApplying(true); setStatusMessage(null); setCleanerResult(null);
    try {
      const result = await executeAdminCleaner(clientDeps, {
        p_start_date: cleanerTanggal,
        p_end_date: cleanerDateMode === 'rentang' ? cleanerTanggalAkhir : cleanerTanggal,
        p_target_nik: cleanerScope === 'spesifik' ? cleanerNik : null,
      });
      setCleanerResult(result);
      setCleanerPreview(null);
      setStatusMessage({ tone: 'success', text: `${result.length} data berhasil dihapus.` });
    } catch (error) { setStatusMessage({ tone: 'error', text: error instanceof Error ? error.message : 'Gagal menghapus data.' }); }
    finally { setIsApplying(false); }
  }

  return (
    <div className="screen-container wide">
      <header className="screen-appbar">
        <button className="screen-back-button" aria-label="Kembali" onClick={props.onBack} type="button">
          <span aria-hidden="true">←</span>
        </button>
        <h1 className="screen-title">Dispensasi & Fix Data</h1>
      </header>

      <div className="screen-body">
        {statusMessage ? (
          <div className={`status-banner ${statusMessage.tone}`} role="status">
            {statusMessage.text}
          </div>
        ) : null}

        <div className="dispensasi-tabs">
          <button
            className={`dispensasi-tab ${activeMode === 'dispensasi' ? 'active' : ''}`}
            onClick={() => setActiveMode('dispensasi')}
            type="button"
          >
            Dispensasi
          </button>
          <button
            className={`dispensasi-tab ${activeMode === 'fix' ? 'active' : ''}`}
            onClick={() => setActiveMode('fix')}
            type="button"
          >
            Fix Data
          </button>
          <button
            className={`dispensasi-tab ${activeMode === 'cleaner' ? 'active' : ''}`}
            onClick={() => setActiveMode('cleaner')}
            type="button"
            style={{ color: activeMode === 'cleaner' ? '#b91c1c' : undefined }}
          >
            Cleaner Data Salah
          </button>
          <button
            className={`dispensasi-tab ${activeMode === 'pengajuan' ? 'active' : ''}`}
            onClick={() => setActiveMode('pengajuan')}
            type="button"
            style={{ color: activeMode === 'pengajuan' ? '#7c3aed' : undefined }}
          >
            📋 Pengajuan Khusus
          </button>
        </div>

        {activeMode === 'dispensasi' ? (
          <React.Fragment>
            <div className="card stack">
              <div>
                <h2>Form Dispensasi</h2>
                <p className="subtitle">
                  Atur data absensi default untuk mengatasi downtime server atau kondisi khusus lainnya.
                </p>
              </div>

              <div className="admin-user-form-grid">
                <div className="field field-span-full">
                  <span>Tipe Dispensasi</span>
                  <div className="dispensasi-mode-grid">
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <input
                        type="radio"
                        name="dispensasiType"
                        checked={dispensasiType === 'jam_kerja'}
                        onChange={() => setDispensasiType('jam_kerja')}
                      />
                      <span>Jam Kerja</span>
                    </label>
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <input
                        type="radio"
                        name="dispensasiType"
                        checked={dispensasiType === 'sa'}
                        onChange={() => setDispensasiType('sa')}
                      />
                      <span>Izin / Cuti / Sakit</span>
                    </label>
                  </div>
                </div>

                {dispensasiType === 'sa' ? (
                  <div className="field field-span-full">
                    <span>Tipe Izin / Cuti / Sakit</span>
                    <div className="dispensasi-mode-grid">
                      {(['izin', 'sakit', 'cuti'] as const).map((t) => (
                        <label key={t} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <input
                            type="radio"
                            name="saType"
                            checked={saType === t}
                            onChange={() => setSaType(t)}
                          />
                          <span style={{ textTransform: 'capitalize' }}>{t}</span>
                        </label>
                      ))}
                    </div>
                  </div>
                ) : null}
              </div>

              <div className="admin-user-form-grid">
                <div className="field field-span-full">
                  <span>Mode Tanggal</span>
                  <div className="dispensasi-mode-grid">
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <input
                        type="radio"
                        name="dateMode"
                        checked={dateMode === 'spesifik'}
                        onChange={() => setDateMode('spesifik')}
                      />
                      <span>Spesifik Tanggal</span>
                    </label>
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <input
                        type="radio"
                        name="dateMode"
                        checked={dateMode === 'rentang'}
                        onChange={() => setDateMode('rentang')}
                      />
                      <span>Rentang Tanggal A–B</span>
                    </label>
                  </div>
                </div>

                <label className="field">
                  <span>{dateMode === 'rentang' ? 'Tanggal Awal' : 'Tanggal'}</span>
                  <input type="date" value={tanggal} onChange={(e) => setTanggal(e.target.value)} />
                </label>

                {dateMode === 'rentang' ? (
                  <label className="field">
                    <span>Tanggal Akhir</span>
                    <input type="date" value={tanggalAkhir} onChange={(e) => setTanggalAkhir(e.target.value)} min={tanggal || undefined} />
                  </label>
                ) : null}

                <div className="field field-span-full">
                  <span>Cakupan</span>
                  <div className="dispensasi-mode-grid">
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <input
                        type="radio"
                        name="scope"
                        checked={scope === 'batch'}
                        onChange={() => setScope('batch')}
                      />
                      <span>Batch (Semua Pegawai)</span>
                    </label>
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <input
                        type="radio"
                        name="scope"
                        checked={scope === 'spesifik'}
                        onChange={() => setScope('spesifik')}
                      />
                      <span>Spesifik (1 Pegawai)</span>
                    </label>
                  </div>
                </div>

                {scope === 'spesifik' ? (
                  <label className="field field-span-full">
                    <span>Pilih Pegawai</span>
                    <select value={selectedNik} onChange={(e) => setSelectedNik(e.target.value)} disabled={isLoadingUsers}>
                      <option value="">-- Pilih Pegawai --</option>
                      {allUsers.map((user) => (
                        <option key={user.nik_nip} value={user.nik_nip}>
                          {user.full_name} ({user.nik_nip})
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}

                {dispensasiType === 'jam_kerja' ? (
                  <div className="field field-span-full">
                    <span>Jam Default</span>
                    <div className="dispensasi-time-row">
                      <label className="field">
                        <span>Masuk</span>
                        <input type="time" value={jamMasuk} onChange={(e) => setJamMasuk(e.target.value)} />
                      </label>
                      <label className="field">
                        <span>Pulang</span>
                        <input type="time" value={jamPulang} onChange={(e) => setJamPulang(e.target.value)} />
                      </label>
                      <label className="field">
                        <span>Mon 1</span>
                        <input type="time" value={jamMon1} onChange={(e) => setJamMon1(e.target.value)} />
                      </label>
                      <label className="field">
                        <span>Mon 2</span>
                        <input type="time" value={jamMon2} onChange={(e) => setJamMon2(e.target.value)} />
                      </label>
                      <label className="field">
                        <span>Mon 3</span>
                        <input type="time" value={jamMon3} onChange={(e) => setJamMon3(e.target.value)} />
                      </label>
                      <label className="field">
                        <span>Mon 4</span>
                        <input type="time" value={jamMon4} onChange={(e) => setJamMon4(e.target.value)} />
                      </label>
                    </div>
                  </div>
                ) : null}

                {dispensasiType === 'jam_kerja' ? (
                  <div className="field field-span-full">
                    <span>Mode Penerapan</span>
                    <div className="dispensasi-mode-grid">
                      <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <input
                          type="radio"
                          name="mode"
                          checked={mode === 'skip_existing'}
                          onChange={() => setMode('skip_existing')}
                        />
                        <span>Lewati Data Existing</span>
                      </label>
                      <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <input
                          type="radio"
                          name="mode"
                          checked={mode === 'overwrite'}
                          onChange={() => setMode('overwrite')}
                        />
                        <span>Timpa Data Existing</span>
                      </label>
                    </div>
                  </div>
                ) : null}

                {dispensasiType === 'jam_kerja' ? (
                  <label className="field field-span-full">
                    <span>Alasan (wajib)</span>
                    <textarea
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                      placeholder="Contoh: Server maintenance 23/06/2026"
                      rows={3}
                    />
                  </label>
                ) : null}
              </div>

              <div className="button-row">
                <button
                  className="secondary-button"
                  type="button"
                  disabled={isLoadingPreview || isApplying}
                  onClick={handlePreviewDispensasi}
                >
                  {isLoadingPreview ? 'Memuat...' : 'Preview Dulu'}
                </button>
              </div>
            </div>

            {dispensasiPreview ? (
              <div className="card stack">
                <div className="dispensasi-preview">
                  <strong>{dispensasiType === 'jam_kerja' ? 'Preview Dispensasi (Jam Kerja)' : `Preview ${saType.toUpperCase()}`}</strong>
                  <p>
                    Jumlah pegawai: <strong>{dispensasiPreview.total_users}</strong>
                  </p>
                  <p>
                    Jumlah hari: <strong>{dispensasiPreview.total_days}</strong>
                  </p>
                  <p>
                    Total record: <strong>{dispensasiPreview.total_records}</strong>
                  </p>
                  {dispensasiPreview.sample_niks && dispensasiPreview.sample_niks.length > 0 ? (
                    <p>
                      Sample NIK: {dispensasiPreview.sample_niks.join(', ')}
                    </p>
                  ) : null}
                  {dispensasiPreview.sample_dates && dispensasiPreview.sample_dates.length > 0 ? (
                    <p>
                      Sample tanggal: {dispensasiPreview.sample_dates.join(', ')}
                    </p>
                  ) : null}
                </div>
                <div className="button-row">
                  <button
                    className="primary-button"
                    type="button"
                    disabled={isApplying}
                    onClick={handleApplyDispensasi}
                  >
                    {isApplying ? 'Menerapkan...' : `Terapkan ${dispensasiType === 'jam_kerja' ? 'Dispensasi' : saType.toUpperCase()}`}
                  </button>
                </div>
              </div>
            ) : null}
          </React.Fragment>
        ) : null}
        {activeMode === 'fix' ? (
          <React.Fragment>
            <div className="card stack">
              <div>
                <h2>Form Fix Data</h2>
                <p className="subtitle">
                  Perbaiki jam masuk/pulang berdasarkan waktu paling awal dan paling akhir dari semua slot absensi.
                </p>
              </div>

              <div className="admin-user-form-grid">
                <div className="field field-span-full">
                  <span>Cakupan</span>
                  <div className="dispensasi-mode-grid">
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <input
                        type="radio"
                        name="fixScope"
                        checked={fixScope === 'spesifik'}
                        onChange={() => setFixScope('spesifik')}
                      />
                      <span>Spesifik (1 Pegawai)</span>
                    </label>
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <input
                        type="radio"
                        name="fixScope"
                        checked={fixScope === 'batch'}
                        onChange={() => setFixScope('batch')}
                      />
                      <span>Batch (Semua Pegawai)</span>
                    </label>
                  </div>
                </div>

                {fixScope === 'spesifik' ? (
                  <label className="field field-span-full">
                    <span>Pilih Pegawai</span>
                    <select value={fixNik} onChange={(e) => setFixNik(e.target.value)} disabled={isLoadingUsers}>
                      <option value="">-- Pilih Pegawai --</option>
                      {allUsers.map((user) => (
                        <option key={user.nik_nip} value={user.nik_nip}>
                          {user.full_name} ({user.nik_nip})
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}

                <div className="field field-span-full">
                  <span>Mode Tanggal</span>
                  <div className="dispensasi-mode-grid">
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <input
                        type="radio"
                        name="fixDateMode"
                        checked={fixDateMode === 'spesifik'}
                        onChange={() => setFixDateMode('spesifik')}
                      />
                      <span>Spesifik Tanggal</span>
                    </label>
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <input
                        type="radio"
                        name="fixDateMode"
                        checked={fixDateMode === 'rentang'}
                        onChange={() => setFixDateMode('rentang')}
                      />
                      <span>Rentang Tanggal A–B</span>
                    </label>
                  </div>
                </div>

                <label className="field">
                  <span>{fixDateMode === 'rentang' ? 'Tanggal Awal' : 'Tanggal'}</span>
                  <input type="date" value={fixTanggal} onChange={(e) => setFixTanggal(e.target.value)} />
                </label>

                {fixDateMode === 'rentang' ? (
                  <label className="field">
                    <span>Tanggal Akhir</span>
                    <input type="date" value={fixTanggalAkhir} onChange={(e) => setFixTanggalAkhir(e.target.value)} min={fixTanggal || undefined} />
                  </label>
                ) : null}
              </div>

              <div className="button-row">
                <button
                  className="secondary-button"
                  type="button"
                  disabled={isLoadingPreview || isApplying}
                  onClick={handlePreviewFix}
                >
                  {isLoadingPreview ? 'Memuat...' : 'Preview Perbaikan'}
                </button>
              </div>
            </div>

            {fixPreview && fixPreview.length > 0 ? (
              <div className="card stack">
                <h3>Preview Perbaikan</h3>
                <p className="subtitle">
                  {fixPreview.length === 1 ? '1 record' : `${fixPreview.length} records`} akan diperbaiki
                </p>
                <table className="dispensasi-result-table">
                  <thead>
                    <tr>
                      <th>Tanggal</th>
                      <th>Jam Masuk (Sekarang)</th>
                      <th>Jam Pulang (Sekarang)</th>
                      <th>Jam Masuk (Usulan)</th>
                      <th>Jam Pulang (Usulan)</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {fixPreview.map((row, idx) => (
                      <tr key={idx}>
                        <td>{row.tanggal}</td>
                        <td>{row.current_jam_masuk || '—'}</td>
                        <td>{row.current_jam_pulang || '—'}</td>
                        <td className={row.has_changes ? 'dispensasi-fix-change' : ''}>
                          {row.proposed_jam_masuk || '—'}
                        </td>
                        <td className={row.has_changes ? 'dispensasi-fix-change' : ''}>
                          {row.proposed_jam_pulang || '—'}
                        </td>
                        <td>{row.has_changes ? '⚠ Ada perubahan' : '✓ Sudah sesuai'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {fixPreview.some((row) => row.has_changes) ? (
                  <div className="button-row">
                    <button
                      className="primary-button"
                      type="button"
                      disabled={isApplying}
                      onClick={handleApplyFix}
                    >
                      {isApplying ? 'Menerapkan...' : 'Terapkan Perbaikan'}
                    </button>
                  </div>
                ) : (
                  <p style={{ color: '#64748b', fontStyle: 'italic' }}>Semua data sudah sesuai, tidak ada perubahan yang perlu diterapkan.</p>
                )}
              </div>
            ) : null}

            {fixResult && fixResult.length > 0 ? (
              <div className="card stack">
                <h3>Hasil Perbaikan</h3>
                <table className="dispensasi-result-table">
                  <thead>
                    <tr>
                      <th>NIK</th>
                      <th>Nama</th>
                      <th>Tanggal</th>
                      <th>Jam Masuk (Lama)</th>
                      <th>Jam Pulang (Lama)</th>
                      <th>Jam Masuk (Baru)</th>
                      <th>Jam Pulang (Baru)</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {fixResult.map((row, idx) => (
                      <tr key={idx}>
                        <td>{row.nik_nip}</td>
                        <td>{row.nama}</td>
                        <td>{row.tanggal}</td>
                        <td>{row.old_jam_masuk || '—'}</td>
                        <td>{row.old_jam_pulang || '—'}</td>
                        <td className="dispensasi-fix-change">{row.new_jam_masuk || '—'}</td>
                        <td className="dispensasi-fix-change">{row.new_jam_pulang || '—'}</td>
                        <td className={row.applied ? 'dispensasi-result-applied-true' : 'dispensasi-result-applied-false'}>
                          {row.applied ? '✓ Berhasil' : row.message}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </React.Fragment>
        ) : null}

        {activeMode === 'cleaner' ? (
          <React.Fragment>
            <div className="card stack" style={{ borderColor: '#fecaca' }}>
              <div>
                <h2 style={{ color: '#b91c1c' }}>Cleaner Data Salah</h2>
                <p className="subtitle">
                  Hapus data absensi yang sudah terlanjur diisi padahal pegawai memiliki pengajuan izin/cuti/sakit yang disetujui.
                </p>
              </div>

              <div className="admin-user-form-grid">
                <div className="field field-span-full">
                  <span>Cakupan</span>
                  <div className="dispensasi-mode-grid">
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <input type="radio" name="cleanerScope" checked={cleanerScope === 'batch'} onChange={() => setCleanerScope('batch')} />
                      <span>Batch (Semua Pegawai)</span>
                    </label>
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <input type="radio" name="cleanerScope" checked={cleanerScope === 'spesifik'} onChange={() => setCleanerScope('spesifik')} />
                      <span>Spesifik (1 Pegawai)</span>
                    </label>
                  </div>
                </div>

                {cleanerScope === 'spesifik' ? (
                  <label className="field field-span-full">
                    <span>Pilih Pegawai</span>
                    <select value={cleanerNik} onChange={(e) => setCleanerNik(e.target.value)} disabled={isLoadingUsers}>
                      <option value="">-- Pilih Pegawai --</option>
                      {allUsers.map((user) => (<option key={user.nik_nip} value={user.nik_nip}>{user.full_name} ({user.nik_nip})</option>))}
                    </select>
                  </label>
                ) : null}

                <div className="field field-span-full">
                  <span>Mode Tanggal</span>
                  <div className="dispensasi-mode-grid">
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <input type="radio" name="cleanerDateMode" checked={cleanerDateMode === 'spesifik'} onChange={() => setCleanerDateMode('spesifik')} />
                      <span>Spesifik Tanggal</span>
                    </label>
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <input type="radio" name="cleanerDateMode" checked={cleanerDateMode === 'rentang'} onChange={() => setCleanerDateMode('rentang')} />
                      <span>Rentang Tanggal A–B</span>
                    </label>
                  </div>
                </div>

                <label className="field">
                  <span>{cleanerDateMode === 'rentang' ? 'Tanggal Awal' : 'Tanggal'}</span>
                  <input type="date" value={cleanerTanggal} onChange={(e) => setCleanerTanggal(e.target.value)} />
                </label>

                {cleanerDateMode === 'rentang' ? (
                  <label className="field">
                    <span>Tanggal Akhir</span>
                    <input type="date" value={cleanerTanggalAkhir} onChange={(e) => setCleanerTanggalAkhir(e.target.value)} min={cleanerTanggal || undefined} />
                  </label>
                ) : null}
              </div>

              <div className="button-row">
                <button className="secondary-button" type="button" disabled={isLoadingPreview || isApplying} onClick={handlePreviewCleaner}>
                  {isLoadingPreview ? 'Memuat...' : 'Cek Data Bentrok'}
                </button>
              </div>
            </div>

            {cleanerPreview && cleanerPreview.length > 0 ? (
              <div className="card stack" style={{ borderColor: '#fecaca' }}>
                <h3 style={{ color: '#b91c1c' }}>⚠ Data Bentrok — {cleanerPreview.length} record</h3>
                <p className="subtitle">Data absensi berikut bentrok dengan pengajuan izin/cuti/sakit yang DISETUJUI. Hapus?</p>
                <table className="dispensasi-result-table">
                  <thead>
                    <tr>
                      <th>NIK</th>
                      <th>Nama</th>
                      <th>Tanggal</th>
                      <th>Jenis Izin</th>
                      <th>Jam Masuk</th>
                      <th>Jam Pulang</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {cleanerPreview.map((row, idx) => (
                      <tr key={idx}>
                        <td>{row.nik_nip}</td>
                        <td>{row.nama}</td>
                        <td>{row.tanggal}</td>
                        <td><strong>{row.sa_type}</strong></td>
                        <td>{row.jam_masuk || '—'}</td>
                        <td>{row.jam_pulang || '—'}</td>
                        <td>{row.status_kehadiran === 'ada_data_absensi' ? '⚠ Ada data' : 'Kosong'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className="button-row">
                  <button className="primary-button" type="button" disabled={isApplying}
                    onClick={handleExecuteCleaner}
                    style={{ background: '#b91c1c', borderColor: '#b91c1c' }}>
                    {isApplying ? 'Menghapus...' : `🗑 Hapus ${cleanerPreview.length} Data`}
                  </button>
                </div>
              </div>
            ) : null}

            {cleanerResult && cleanerResult.length > 0 ? (
              <div className="card stack">
                <h3>Hasil Penghapusan</h3>
                <table className="dispensasi-result-table">
                  <thead>
                    <tr>
                      <th>NIK</th>
                      <th>Nama</th>
                      <th>Tanggal</th>
                      <th>Jenis Izin</th>
                      <th>Status</th>
                      <th>Pesan</th>
                    </tr>
                  </thead>
                  <tbody>
                    {cleanerResult.map((row, idx) => (
                      <tr key={idx}>
                        <td>{row.nik_nip}</td>
                        <td>{row.nama}</td>
                        <td>{row.tanggal}</td>
                        <td>{row.sa_type}</td>
                        <td className={row.deleted ? 'dispensasi-result-applied-true' : 'dispensasi-result-applied-false'}>
                          {row.deleted ? '✓ Dihapus' : 'Gagal'}
                        </td>
                        <td>{row.message}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </React.Fragment>
        ) : null}
      </div>
    </div>
  );
}
