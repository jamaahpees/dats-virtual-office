import type { AdminEmployeeAttendanceStatusRecord } from './contracts';

export interface ReportColumnConfig {
  identitas: boolean;
  hadir: boolean;
  izin: boolean;
  sakit: boolean;
  cuti: boolean;
  kurangJam: boolean;
  detailPerHari: boolean;
}

export interface AttendanceReportViewerProps {
  employees: AdminEmployeeAttendanceStatusRecord[];
  startDate: string;
  endDate: string;
  summary: {
    total: number;
    hadir: number;
    belumHadir: number;
    persentaseKehadiran: number;
  };
  columns: ReportColumnConfig;
  institutionSettings: {
    instansi_name: string;
    logo_url: string | null;
    signer_name: string;
    signer_role: string;
    signer_signature_url: string | null;
  } | null;
  onBack: () => void;
  onPrint: () => void;
}

function formatDateIndonesia(dateString: string): string {
  const date = new Date(`${dateString}T00:00:00`);
  if (Number.isNaN(date.getTime())) {
    return dateString;
  }

  return date.toLocaleDateString('id-ID', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });
}

function saTypeLabel(saType: string | null | undefined): string | null {
  if (!saType) return null;
  if (saType === 'izin') return 'I';
  if (saType === 'sakit') return 'S';
  if (saType === 'cuti') return 'C';
  return null;
}

function formatDeficitHoursViewer(totalMinutes: number): string {
  if (totalMinutes <= 0) return '0';
  const hours = Math.floor(totalMinutes / 60);
  const mins = totalMinutes % 60;
  if (hours === 0) return `${mins}m`;
  if (mins === 0) return `${hours}j`;
  return `${hours}j ${mins}m`;
}

function formatTimeDisplay(timeString: string | null): string {
  if (!timeString || !timeString.trim()) {
    return '--:--';
  }
  return timeString.slice(0, 5);
}

function getCurrentDateTime(): string {
  const now = new Date();
  return now.toLocaleString('id-ID', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

// Derive attendance category counts for one employee.
// kurangJam counted when is_kurang_jam=true AND NOT compensated (is_kompensasi=false).
// Compensated deficits are NOT counted as kurang jam (sudah ditebus).
function deriveStatusCounts(employee: AdminEmployeeAttendanceStatusRecord) {
  const isHadir = employee.status_kehadiran !== 'belum_absen' && Boolean(employee.jam_masuk);
  const isActuallyKurangJam = Boolean(employee.is_kurang_jam) && !Boolean(employee.is_kompensasi);
  return {
    hadir: isHadir ? 1 : 0,
    izin: 0,
    sakit: 0,
    cuti: 0,
    kurangJam: isActuallyKurangJam ? (employee.deficit_minutes ?? 0) : 0,
  };
}

// Group records by NIK, then sum per-status counts across all records.
interface EmployeeAggregate {
  nik: string;
  nama: string;
  jabatan: string;
  work_location: string;
  hadir: number;
  izin: number;
  sakit: number;
  cuti: number;
  kurangJam: number;
  records: AdminEmployeeAttendanceStatusRecord[];
}

function aggregateEmployees(records: AdminEmployeeAttendanceStatusRecord[]): EmployeeAggregate[] {
  const byNik = new Map<string, EmployeeAggregate>();
  for (const record of records) {
    const nik = record.nik || record.tanggal_data || Math.random().toString();
    const existing = byNik.get(nik);
    if (existing) {
      const c = deriveStatusCounts(record);
      existing.hadir += c.hadir;
      existing.izin += c.izin;
      existing.sakit += c.sakit;
      existing.cuti += c.cuti;
      existing.kurangJam += c.kurangJam;
      existing.records.push(record);
    } else {
      const c = deriveStatusCounts(record);
      byNik.set(nik, {
        nik: record.nik,
        nama: record.nama,
        jabatan: record.jabatan,
        work_location: record.work_location,
        hadir: c.hadir,
        izin: c.izin,
        sakit: c.sakit,
        cuti: c.cuti,
        kurangJam: c.kurangJam,
        records: [record],
      });
    }
  }
  return Array.from(byNik.values()).sort((a, b) =>
    a.nama.localeCompare(b.nama, 'id'),
  );
}

// Build day headers between startDate and endDate (inclusive).
function buildDayHeaders(startDate: string, endDate: string): string[] {
  const start = new Date(`${startDate}T00:00:00`);
  const end = new Date(`${endDate}T00:00:00`);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime()) || start > end) {
    return [];
  }
  const days: string[] = [];
  const cursor = new Date(start);
  while (cursor <= end) {
    const y = cursor.getFullYear();
    const m = String(cursor.getMonth() + 1).padStart(2, '0');
    const d = String(cursor.getDate()).padStart(2, '0');
    days.push(`${y}-${m}-${d}`);
    cursor.setDate(cursor.getDate() + 1);
  }
  return days;
}

export function AttendanceReportViewer(props: AttendanceReportViewerProps) {
  const reportTitle = 'LAPORAN REKAPITULASI KEHADIRAN PEGAWAI';
  const periodText = `Periode: ${formatDateIndonesia(props.startDate)} s.d. ${formatDateIndonesia(props.endDate)}`;
  const printedAt = `Dicetak pada: ${getCurrentDateTime()}`;

  return (
    <>
      {/* Screen UI - Hidden on Print */}
      <div className="screen-container print-hide">
        <header className="screen-appbar">
          <button
            className="screen-back-button"
            aria-label="Kembali"
            onClick={props.onBack}
            type="button"
          >
            <span aria-hidden="true">←</span>
          </button>
          <h1 className="screen-title">Preview Laporan</h1>
          <button
            className="primary-button"
            type="button"
            onClick={props.onPrint}
            style={{ marginLeft: 'auto', minWidth: '100px' }}
          >
            🖨️ Cetak
          </button>
        </header>

        <div className="screen-body">
          <div className="status-banner neutral" role="status">
            Gunakan tombol <strong>"Cetak"</strong> di atas atau tekan <kbd>Ctrl+P</kbd> untuk mencetak laporan ini.
          </div>
        </div>
      </div>

      {/* Print Layout - Professional HRD Format */}
      <div className="report-container">
        <div className="report-page">
          {/* Header Section */}
          <header className="report-header">
            <div className="report-logo-placeholder">
              {props.institutionSettings?.logo_url ? (
                <img
                  src={props.institutionSettings.logo_url}
                  alt="Logo Instansi"
                  style={{ width: 80, height: 80, objectFit: 'contain' }}
                />
              ) : (
                <div className="report-logo-box">LOGO INSTANSI</div>
              )}
            </div>
            <div className="report-title-block">
              <p className="report-instansi-name">
                {props.institutionSettings?.instansi_name ?? 'BWS Kalimantan V'}
              </p>
              <h1 className="report-main-title">{reportTitle}</h1>
              <p className="report-period">{periodText}</p>
            </div>
          </header>

          <hr className="report-divider" />

          {/* Summary Section */}
          <section className="report-summary">
            <h2 className="report-section-title">Ringkasan Kehadiran</h2>
            <div className="report-summary-grid">
              <div className="report-summary-item">
                <span className="report-summary-label">Total Pegawai:</span>
                <span className="report-summary-value">{props.summary.total} orang</span>
              </div>
              <div className="report-summary-item">
                <span className="report-summary-label">Sudah Hadir:</span>
                <span className="report-summary-value">{props.summary.hadir} orang ({props.summary.persentaseKehadiran}%)</span>
              </div>
              <div className="report-summary-item">
                <span className="report-summary-label">Belum Hadir:</span>
                <span className="report-summary-value">{props.summary.belumHadir} orang</span>
              </div>
            </div>
          </section>

          <hr className="report-divider" />

          {/* Tabel Utama: Rekap per Pegawai (1 row per NIK) */}
          <section className="report-table-section">
            <h2 className="report-section-title">Rekap Kehadiran Pegawai</h2>
            <table className="report-table">
              <thead>
                <tr>
                  <th style={{ width: 32 }}>No</th>
                  {props.columns.identitas ? <th>Nama</th> : null}
                  {props.columns.identitas ? <th>NIK</th> : null}
                  {props.columns.identitas ? <th>Lokasi Kerja</th> : null}
                  {props.columns.hadir ? <th>Hadir</th> : null}
                  {props.columns.izin ? <th>Izin</th> : null}
                  {props.columns.sakit ? <th>Sakit</th> : null}
                  {props.columns.cuti ? <th>Cuti</th> : null}
                  {props.columns.kurangJam ? <th>Krg Jam</th> : null}
                </tr>
              </thead>
              <tbody>
                {aggregateEmployees(props.employees).map((emp, index) => (
                  <tr key={`agg-${emp.nik}-${index}`}>
                    <td className="report-table-center">{index + 1}</td>
                    {props.columns.identitas ? <td>{emp.nama}</td> : null}
                    {props.columns.identitas ? <td className="report-table-center">{emp.nik}</td> : null}
                    {props.columns.identitas ? <td>{emp.work_location || '-'}</td> : null}
                    {props.columns.hadir ? <td className="report-table-center">{emp.hadir}</td> : null}
                    {props.columns.izin ? <td className="report-table-center">{emp.izin}</td> : null}
                    {props.columns.sakit ? <td className="report-table-center">{emp.sakit}</td> : null}
                    {props.columns.cuti ? <td className="report-table-center">{emp.cuti}</td> : null}
                    {props.columns.kurangJam ? <td className="report-table-center">{formatDeficitHoursViewer(emp.kurangJam)}</td> : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          {/* Detail per Hari: Tabel Landscape per tanggal per pegawai */}
          {props.columns.detailPerHari ? (() => {
            const aggregated = aggregateEmployees(props.employees);
            const days = buildDayHeaders(props.startDate, props.endDate);
            // Index records by NIK + date for fast lookup
            const lookup = new Map<string, AdminEmployeeAttendanceStatusRecord>();
            for (const r of props.employees) {
              if (r.tanggal_data) {
                lookup.set(`${r.nik}|${r.tanggal_data}`, r);
              }
            }
            return (
              <section className="report-table-section report-detail-section">
                <h2 className="report-section-title">
                  Detail per Hari ({aggregated.length} pegawai × {days.length} hari)
                </h2>
                <table className="report-table report-detail-table">
                  <colgroup>
                    <col style={{ width: '3%' }} />
                    <col style={{ width: '15%' }} />
                    <col style={{ width: '10%' }} />
                    {days.map((d, i) => (
                      <col key={`col-${d}-${i}`} style={{ width: `${72 / days.length}%` }} />
                    ))}
                  </colgroup>
                  <thead>
                    <tr>
                      <th rowSpan={2}>No</th>
                      <th rowSpan={2}>Nama</th>
                      <th rowSpan={2}>NIK</th>
                      {days.map((d) => {
                        const dayNum = d.slice(8, 10);
                        return (
                          <th key={`hd-${d}`} style={{ fontSize: 8, padding: 2 }}>
                            {dayNum}
                          </th>
                        );
                      })}
                    </tr>
                    <tr>
                      {days.map((d) => (
                        <th key={`hs-${d}`} style={{ fontSize: 7, padding: 1, fontWeight: 500, color: '#475569' }}>
                          M/P
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {aggregated.map((emp, index) => (
                      <tr key={`detail-${emp.nik}-${index}`}>
                        <td className="report-table-center" style={{ fontSize: 7 }}>{index + 1}</td>
                        <td style={{ fontSize: 7, padding: 2, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {emp.nama}
                        </td>
                        <td className="report-table-center" style={{ fontSize: 7, padding: 2 }}>{emp.nik}</td>
                        {days.map((d) => {
                          const rec = lookup.get(`${emp.nik}|${d}`);
                          const saLabel = saTypeLabel(rec?.sa_type);
                          if (!rec) {
                            return (
                              <td key={`${emp.nik}-${d}-m`} className="report-table-center" style={{ color: '#94a3b8', fontSize: 7, padding: 1 }}>A</td>
                            );
                          }
                          if (saLabel) {
                            const saColor = rec.sa_type === 'izin' ? '#b45309' : rec.sa_type === 'sakit' ? '#b91c1c' : '#1e40af';
                            return (
                              <td key={`${emp.nik}-${d}-mp`} className="report-table-center" style={{ fontSize: 7, padding: 1, lineHeight: 1.2, color: saColor, fontWeight: 700 }}>
                                {saLabel}
                              </td>
                            );
                          }
                          const masuk = rec.jam_masuk ? rec.jam_masuk.slice(0, 5) : '—';
                          const pulang = rec.jam_pulang ? rec.jam_pulang.slice(0, 5) : '—';
                          return (
                            <td key={`${emp.nik}-${d}-mp`} className="report-table-center" style={{ fontSize: 7, padding: 1, lineHeight: 1.2 }}>
                              {masuk}<br/>{pulang}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            );
          })() : null}

          <hr className="report-divider" />

          {/* Notes Section */}
          <section className="report-notes">
            <h3 className="report-notes-title">Catatan:</h3>
            <ul className="report-notes-list">
              <li>Jam kerja standar: 08:00 - 16:00 WIB</li>
              <li>Toleransi keterlambatan: 60 menit</li>
              <li>Laporan ini dihasilkan secara otomatis oleh Sistem Presensi Kalimantan V (Preskal)</li>
            </ul>
            <p className="report-printed-at">{printedAt}</p>
          </section>

          {/* Signature Section */}
          <section className="report-signature">
            <div className="report-signature-block">
              <p className="report-signature-role">Mengetahui,</p>
              <p className="report-signature-title">
                {props.institutionSettings?.signer_role ?? 'Kepala Bagian HRD'}
              </p>
              {props.institutionSettings?.signer_signature_url ? (
                <img
                  src={props.institutionSettings.signer_signature_url}
                  alt="Tandatangan"
                  style={{ height: 60, width: 'auto', objectFit: 'contain', margin: '12px auto', display: 'block' }}
                />
              ) : (
                <div className="report-signature-space"></div>
              )}
              <p className="report-signature-name">
                ({props.institutionSettings?.signer_name || '.....................................'})
              </p>
            </div>
          </section>
        </div>
      </div>

      {/* Print-specific styles */}
      <style>{`
        @media print {
          .screen-container,
          .print-hide {
            display: none !important;
          }

          .report-container {
            display: block !important;
          }

          body {
            margin: 0;
            padding: 0;
            background: white;
            font-size: 10pt;
          }

          .report-page {
            page-break-after: auto;
            padding: 0;
            box-shadow: none;
          }

          .report-table {
            page-break-inside: auto;
            font-size: 9pt;
          }

          .report-table tr {
            page-break-inside: avoid;
            page-break-after: auto;
          }

          .report-table thead {
            display: table-header-group;
          }

          .report-table tfoot {
            display: table-footer-group;
          }

          .report-detail-section {
            page-break-before: always;
            break-before: page;
          }

          .report-detail-table {
            table-layout: fixed;
            width: 100%;
            font-size: 7pt;
            page-break-inside: auto;
          }

          .report-detail-table th,
          .report-detail-table td {
            border: 1px solid #333;
            padding: 1px 2px;
            line-height: 1.15;
            overflow: hidden;
            word-break: break-all;
            font-size: 7pt;
          }

          .report-detail-table tr {
            page-break-inside: avoid;
          }

          .report-detail-table thead {
            display: table-header-group;
          }

          .report-main-title {
            font-size: 14pt;
          }

          .report-period {
            font-size: 11pt;
          }

          .report-section-title {
            font-size: 11pt;
          }

          .report-summary-item {
            background: transparent;
            border: 1px solid #000;
            font-size: 10pt;
          }

          .report-table th {
            background: #d0d0d0;
          }

          .report-table tbody tr:nth-child(even) {
            background: #f5f5f5;
          }

          .report-notes-list {
            font-size: 9pt;
          }

          .report-printed-at {
            font-size: 8pt;
          }

          .report-signature-role,
          .report-signature-title,
          .report-signature-name {
            font-size: 10pt;
          }
        }

        @page {
          size: A4 portrait;
          margin: 12mm;
        }

        ${props.columns.detailPerHari ? `
        @page {
          size: A4 landscape;
          margin: 10mm;
        }
        ` : ''}

        @media screen {
          .report-container {
            display: block;
            max-width: 210mm;
            margin: 0 auto;
            background: white;
            padding: 20px;
          }

          @media screen and (max-width: 768px) {
            .report-container {
              padding: 12px;
            }
          }

          .report-page {
            background: white;
            padding: 30mm 20mm;
            min-height: 297mm;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
          }

          .report-detail-section {
            margin-top: 30px;
            padding-top: 20px;
            border-top: 2px dashed #cbd5e1;
          }

          .report-detail-table-wrapper {
            overflow-x: auto;
          }

          .report-detail-table {
            min-width: 600px;
            font-size: 9px;
          }

          .report-detail-table th,
          .report-detail-table td {
            padding: 3px 2px;
          }
        }

        /* Header */
        .report-header {
          display: flex;
          align-items: center;
          gap: 20px;
          margin-bottom: 20px;
        }

        .report-logo-placeholder {
          flex-shrink: 0;
        }

        .report-logo-box {
          width: 80px;
          height: 80px;
          border: 2px solid #333;
          display: flex;
          align-items: center;
          justify-content: center;
          font-size: 10px;
          font-weight: bold;
          color: #666;
          text-align: center;
        }

        .report-title-block {
          flex: 1;
          text-align: center;
        }

        .report-instansi-name {
          margin: 0 0 4px;
          font-size: 13px;
          font-weight: 700;
          color: #000;
          text-transform: uppercase;
          letter-spacing: 0.3px;
        }

        .report-main-title {
          margin: 0;
          font-size: 18px;
          font-weight: 800;
          color: #000;
          letter-spacing: 0.5px;
          text-transform: uppercase;
        }

        .report-period {
          margin: 8px 0 0;
          font-size: 14px;
          font-weight: 600;
          color: #333;
        }

        .report-divider {
          border: none;
          border-top: 2px solid #000;
          margin: 20px 0;
        }

        /* Summary */
        .report-summary {
          margin-bottom: 20px;
        }

        .report-section-title {
          margin: 0 0 12px;
          font-size: 14px;
          font-weight: 700;
          color: #000;
          text-transform: uppercase;
        }

        .report-summary-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
          gap: 12px;
          margin-bottom: 10px;
        }

        .report-summary-item {
          display: flex;
          justify-content: space-between;
          padding: 8px 12px;
          background: #f5f5f5;
          border: 1px solid #ddd;
          border-radius: 4px;
        }

        .report-summary-label {
          font-weight: 600;
          color: #333;
        }

        .report-summary-value {
          font-weight: 700;
          color: #000;
        }

        @media print {
          .report-summary-item {
            background: transparent;
            border: 1px solid #000;
          }
        }

        /* Table */
        .report-table-section {
          margin-bottom: 20px;
        }

        .report-table {
          width: 100%;
          border-collapse: collapse;
          font-size: 11px;
          margin-top: 12px;
        }

        .report-table th,
        .report-table td {
          border: 1px solid #333;
          padding: 8px 6px;
          text-align: left;
        }

        .report-table th {
          background: #e5e5e5;
          font-weight: 700;
          text-align: center;
          color: #000;
        }

        .report-table-center {
          text-align: center;
        }

        .report-table tbody tr:nth-child(even) {
          background: #f9f9f9;
        }

        @media print {
          .report-table th {
            background: #d0d0d0;
          }

          .report-table tbody tr:nth-child(even) {
            background: #f5f5f5;
          }
        }

        /* Notes */
        .report-notes {
          margin-bottom: 30px;
        }

        .report-notes-title {
          margin: 0 0 8px;
          font-size: 12px;
          font-weight: 700;
          color: #000;
        }

        .report-notes-list {
          margin: 0;
          padding-left: 20px;
          font-size: 11px;
          line-height: 1.6;
          color: #333;
        }

        .report-notes-list li {
          margin-bottom: 4px;
        }

        .report-printed-at {
          margin: 12px 0 0;
          font-size: 10px;
          color: #666;
          font-style: italic;
        }

        /* Signature */
        .report-signature {
          margin-top: 40px;
          display: flex;
          justify-content: flex-end;
        }

        .report-signature-block {
          min-width: 200px;
          text-align: center;
        }

        .report-signature-role,
        .report-signature-title {
          margin: 0 0 6px;
          font-size: 11px;
          font-weight: 600;
          color: #000;
        }

        .report-signature-space {
          height: 60px;
          margin: 12px 0;
        }

        .report-signature-name {
          margin: 0;
          font-size: 11px;
          font-weight: 600;
          color: #000;
          border-bottom: 1px solid #333;
          display: inline-block;
          min-width: 180px;
        }

        @media screen and (max-width: 768px) {
          .report-table {
            font-size: 9px;
          }

          .report-table th,
          .report-table td {
            padding: 6px 4px;
          }

          .report-main-title {
            font-size: 14px;
          }

          .report-period {
            font-size: 11px;
          }

          .report-logo-box {
            width: 60px;
            height: 60px;
            font-size: 8px;
          }
        }
      `}</style>
    </>
  );
}
