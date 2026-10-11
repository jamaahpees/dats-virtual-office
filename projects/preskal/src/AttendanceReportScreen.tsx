import { useEffect, useState } from 'react';
import type { AuthSessionSnapshot } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import type { AdminEmployeeAttendanceStatusRecord } from './contracts';
import { listAdminAttendanceRecordsByDateRange, getInstitutionSettings } from './adminUserClient';
import { AttendanceReportViewer } from './AttendanceReportViewer';

export interface AttendanceReportScreenProps {
  session: AuthSessionSnapshot;
  runtimeConfig: RuntimeConfig;
  onBack: () => void;
}

interface ReportFilters {
  startDate: string;
  endDate: string;
  employeeFilter: string;
  statusFilter: 'all' | 'hadir' | 'belum_hadir';
}

export interface ReportColumnConfig {
  identitas: boolean; // Nama, NIK, Jabatan, Lokasi
  hadir: boolean;
  izin: boolean;
  sakit: boolean;
  cuti: boolean;
  kurangJam: boolean;
  detailPerHari: boolean; // detail per day breakdown
}

const defaultColumnConfig: ReportColumnConfig = {
  identitas: true,
  hadir: true,
  izin: true,
  sakit: true,
  cuti: true,
  kurangJam: true,
  detailPerHari: false, // default tanpa detail per hari
};

function formatDateForInput(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

// CSV export helpers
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
  return Array.from(byNik.values()).sort((a, b) => a.nama.localeCompare(b.nama, 'id'));
}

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

function escapeCSV(value: string | number | null | undefined): string {
  if (value == null) return '';
  const str = String(value);
  if (str.includes(',') || str.includes('"') || str.includes('\n')) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function formatDeficitHours(totalMinutes: number): string {
  if (totalMinutes <= 0) return '0';
  const hours = Math.floor(totalMinutes / 60);
  const mins = totalMinutes % 60;
  if (hours === 0) return `${mins}m`;
  if (mins === 0) return `${hours}j`;
  return `${hours}j ${mins}m`;
}

function exportReportToCSV(options: {
  employees: AdminEmployeeAttendanceStatusRecord[];
  columns: ReportColumnConfig;
  startDate: string;
  endDate: string;
  institutionSettings: {
    instansi_name: string;
    logo_url: string | null;
    signer_name: string;
    signer_role: string;
    signer_signature_url: string | null;
  } | null;
}) {
  const { employees, columns, startDate, endDate, institutionSettings } = options;
  const aggregated = aggregateEmployees(employees);

  // Build main table CSV
  const mainHeaders: string[] = ['No'];
  if (columns.identitas) {
    mainHeaders.push('Nama', 'NIK', 'Lokasi Kerja');
  }
  if (columns.hadir) mainHeaders.push('Hadir');
  if (columns.izin) mainHeaders.push('Izin');
  if (columns.sakit) mainHeaders.push('Sakit');
  if (columns.cuti) mainHeaders.push('Cuti');
  if (columns.kurangJam) mainHeaders.push('Kurang Jam');

  const mainRows: string[][] = [
    [`Laporan Kehadiran - ${institutionSettings?.instansi_name ?? 'BWS Kalimantan V'}`],
    [`Periode: ${startDate} s.d. ${endDate}`],
    [],
    mainHeaders,
  ];

  aggregated.forEach((emp, index) => {
    const row: string[] = [String(index + 1)];
    if (columns.identitas) {
      row.push(escapeCSV(emp.nama), escapeCSV(emp.nik), escapeCSV(emp.work_location || '-'));
    }
    if (columns.hadir) row.push(String(emp.hadir));
    if (columns.izin) row.push(String(emp.izin));
    if (columns.sakit) row.push(String(emp.sakit));
    if (columns.cuti) row.push(String(emp.cuti));
    if (columns.kurangJam) row.push(formatDeficitHours(emp.kurangJam));
    mainRows.push(row);
  });

  let csvContent = mainRows.map((row) => row.join(',')).join('\n');

  // Build detail table CSV (if enabled)
  if (columns.detailPerHari) {
    const days = buildDayHeaders(startDate, endDate);
    const lookup = new Map<string, AdminEmployeeAttendanceStatusRecord>();
    for (const r of employees) {
      if (r.tanggal_data) {
        lookup.set(`${r.nik}|${r.tanggal_data}`, r);
      }
    }

    csvContent += '\n\n\n';
    csvContent += `Detail Per Hari\n`;
    csvContent += `Periode: ${startDate} s.d. ${endDate}\n\n`;

    const detailHeaders = ['No', 'Nama', 'NIK'];
    days.forEach((d) => {
      const dayNum = d.slice(8, 10);
      detailHeaders.push(`${dayNum}-Masuk`, `${dayNum}-Pulang`);
    });
    csvContent += detailHeaders.join(',') + '\n';

    aggregated.forEach((emp, index) => {
      const row = [String(index + 1), escapeCSV(emp.nama), escapeCSV(emp.nik)];
      days.forEach((d) => {
        const rec = lookup.get(`${emp.nik}|${d}`);
        if (rec) {
          row.push(rec.jam_masuk ? rec.jam_masuk.slice(0, 5) : '-');
          row.push(rec.jam_pulang ? rec.jam_pulang.slice(0, 5) : '-');
        } else {
          row.push('-', '-');
        }
      });
      csvContent += row.join(',') + '\n';
    });
  }

  // Download
  const blob = new Blob(['﻿' + csvContent], { type: 'text/csv;charset=utf-8;' });
  const link = document.createElement('a');
  const url = URL.createObjectURL(blob);
  link.setAttribute('href', url);
  link.setAttribute('download', `Laporan_Kehadiran_${startDate}_${endDate}.csv`);
  link.style.visibility = 'hidden';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

function getDefaultDateRange(): { startDate: string; endDate: string } {
  const today = new Date();
  const endDate = formatDateForInput(today);

  const firstDayOfMonth = new Date(today.getFullYear(), today.getMonth(), 1);
  const startDate = formatDateForInput(firstDayOfMonth);

  return { startDate, endDate };
}

export function AttendanceReportScreen(props: AttendanceReportScreenProps) {
  const defaultRange = getDefaultDateRange();

  const [filters, setFilters] = useState<ReportFilters>({
    startDate: defaultRange.startDate,
    endDate: defaultRange.endDate,
    employeeFilter: '',
    statusFilter: 'all',
  });

  const [allEmployees, setAllEmployees] = useState<AdminEmployeeAttendanceStatusRecord[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [showPreview, setShowPreview] = useState(false);
  const [columns, setColumns] = useState<ReportColumnConfig>(defaultColumnConfig);
  const [institutionSettings, setInstitutionSettings] = useState<{
    instansi_name: string;
    logo_url: string | null;
    signer_name: string;
    signer_role: string;
    signer_signature_url: string | null;
  } | null>(null);
  const [exportFormat, setExportFormat] = useState<'pdf' | 'csv'>('pdf');

  useEffect(() => {
    if (props.session.session.role !== 'admin') {
      return;
    }

    let cancelled = false;
    void (async () => {
      setIsLoading(true);
      setErrorMessage(null);
      try {
        const [data, settings] = await Promise.all([
          listAdminAttendanceRecordsByDateRange(
            { config: props.runtimeConfig, session: props.session },
            defaultRange.startDate,
            defaultRange.endDate,
          ),
          getInstitutionSettings({ config: props.runtimeConfig }).catch(() => null),
        ]);
        if (!cancelled) {
          setAllEmployees(data);
          if (settings) setInstitutionSettings(settings);
        }
      } catch (error) {
        if (!cancelled) {
          setAllEmployees([]);
          setErrorMessage(error instanceof Error ? error.message : 'Gagal memuat data pegawai.');
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [props.runtimeConfig, props.session, filters.startDate, filters.endDate]);

  const filteredEmployees = allEmployees.filter((employee) => {
    // Filter by name/NIK
    if (filters.employeeFilter.trim()) {
      const search = filters.employeeFilter.toLowerCase();
      const matchesName = employee.nama.toLowerCase().includes(search);
      const matchesNik = employee.nik.toLowerCase().includes(search);
      if (!matchesName && !matchesNik) {
        return false;
      }
    }

    // Filter by status
    if (filters.statusFilter !== 'all') {
      if (filters.statusFilter === 'hadir') {
        if (employee.status_kehadiran === 'belum_absen') {
          return false;
        }
      } else if (filters.statusFilter === 'belum_hadir') {
        if (employee.status_kehadiran !== 'belum_absen') {
          return false;
        }
      }
    }

    // Filter by date range (basic check on tanggal_data)
    if (employee.tanggal_data) {
      const employeeDate = employee.tanggal_data;
      if (employeeDate < filters.startDate || employeeDate > filters.endDate) {
        return false;
      }
    }

    return true;
  });

  // Summary: count unique employees (by NIK), not records
  const uniqueEmployees = new Map<string, typeof filteredEmployees[0]>();
  for (const emp of filteredEmployees) {
    if (!uniqueEmployees.has(emp.nik)) {
      uniqueEmployees.set(emp.nik, emp);
    }
  }
  const employeesArray = Array.from(uniqueEmployees.values());
  const hadirCount = employeesArray.filter((emp) => emp.status_kehadiran !== 'belum_absen').length;
  const belumHadirCount = employeesArray.filter((emp) => emp.status_kehadiran === 'belum_absen').length;

  const summary = {
    total: employeesArray.length,
    hadir: hadirCount,
    belumHadir: belumHadirCount,
    persentaseKehadiran:
      employeesArray.length > 0
        ? Math.round((hadirCount / employeesArray.length) * 100)
        : 0,
  };

  function handlePreview() {
    if (filteredEmployees.length === 0) {
      setErrorMessage('Tidak ada data pegawai untuk periode dan filter yang dipilih.');
      return;
    }
    setShowPreview(true);
  }

  function handlePrint() {
    if (filteredEmployees.length === 0) {
      setErrorMessage('Tidak ada data pegawai untuk dicetak.');
      return;
    }
    window.print();
  }

  function handleExport() {
    if (filteredEmployees.length === 0) {
      setErrorMessage('Tidak ada data pegawai untuk diekspor.');
      return;
    }
    if (exportFormat === 'pdf') {
      handlePrint();
    } else {
      exportReportToCSV({
        employees: filteredEmployees,
        columns,
        startDate: filters.startDate,
        endDate: filters.endDate,
        institutionSettings,
      });
    }
  }

  if (showPreview) {
    return (
      <AttendanceReportViewer
        employees={filteredEmployees}
        startDate={filters.startDate}
        endDate={filters.endDate}
        summary={summary}
        columns={columns}
        institutionSettings={institutionSettings}
        onBack={() => setShowPreview(false)}
        onPrint={handlePrint}
      />
    );
  }

  return (
    <div className="screen-container wide">
      <header className="screen-appbar">
        <button
          className="screen-back-button"
          aria-label="Kembali"
          onClick={props.onBack}
          type="button"
        >
          <span aria-hidden="true">←</span>
        </button>
        <h1 className="screen-title">Cetak Laporan Absensi</h1>
      </header>

      <div className="screen-body">
        <div className="card stack">
          <div>
            <p className="eyebrow">Laporan Kehadiran</p>
            <h2>Generate Laporan Absensi</h2>
            <p className="subtitle">
              Pilih periode dan filter data untuk membuat laporan rekap kehadiran pegawai dalam format HRD profesional.
            </p>
          </div>

          {errorMessage ? (
            <div className="status-banner error" role="alert">
              {errorMessage}
            </div>
          ) : null}

          <form className="stack" onSubmit={(e) => e.preventDefault()}>
            <div className="attendance-grid">
              <label className="field">
                <span>Tanggal Mulai</span>
                <input
                  type="date"
                  value={filters.startDate}
                  onChange={(e) => setFilters({ ...filters, startDate: e.target.value })}
                  max={filters.endDate}
                />
              </label>

              <label className="field">
                <span>Tanggal Akhir</span>
                <input
                  type="date"
                  value={filters.endDate}
                  onChange={(e) => setFilters({ ...filters, endDate: e.target.value })}
                  min={filters.startDate}
                />
              </label>
            </div>

            <label className="field">
              <span>Cari Pegawai (Nama atau NIK)</span>
              <input
                type="text"
                placeholder="Ketik nama atau NIK pegawai..."
                value={filters.employeeFilter}
                onChange={(e) => setFilters({ ...filters, employeeFilter: e.target.value })}
              />
              <span className="field-hint">Kosongkan untuk menampilkan semua pegawai</span>
            </label>

            <label className="field">
              <span>Filter Status Kehadiran</span>
              <select
                value={filters.statusFilter}
                onChange={(e) => setFilters({ ...filters, statusFilter: e.target.value as ReportFilters['statusFilter'] })}
              >
                <option value="all">Semua Status</option>
                <option value="hadir">Sudah Absen (Hadir)</option>
                <option value="belum_hadir">Belum Absen</option>
              </select>
            </label>
          </form>

          <div className="card report-column-config">
            <h3 style={{ margin: '0 0 8px', fontSize: '0.95rem', color: '#1e3a8a' }}>
              Format Export
            </h3>
            <p className="subtitle" style={{ marginTop: 0, marginBottom: 12, fontSize: '0.82rem' }}>
              Pilih format output: PDF untuk dicetak, CSV untuk dibuka di Excel/spreadsheet.
            </p>
            <div className="report-column-config-grid">
              <label className="report-column-check">
                <input
                  type="radio"
                  name="exportFormat"
                  checked={exportFormat === 'pdf'}
                  onChange={() => setExportFormat('pdf')}
                />
                <span>📄 PDF (Cetak / Print)</span>
              </label>
              <label className="report-column-check">
                <input
                  type="radio"
                  name="exportFormat"
                  checked={exportFormat === 'csv'}
                  onChange={() => setExportFormat('csv')}
                />
                <span>📊 CSV (Excel / Spreadsheet)</span>
              </label>
            </div>
          </div>

          <div className="card report-column-config">
            <h3 style={{ margin: '0 0 8px', fontSize: '0.95rem', color: '#1e3a8a' }}>
              Pilihan Kolom Cetak
            </h3>
            <p className="subtitle" style={{ marginTop: 0, marginBottom: 12, fontSize: '0.82rem' }}>
              Centang kolom yang ingin ditampilkan di laporan. Default: kolom ringkasan diaktifkan, detail per hari nonaktif.
            </p>
            <div className="report-column-config-grid">
              <label className="report-column-check">
                <input
                  type="checkbox"
                  checked={columns.identitas}
                  onChange={(e) => setColumns({ ...columns, identitas: e.target.checked })}
                />
                <span>Identitas (Nama, NIK, Jabatan, Lokasi)</span>
              </label>
              <label className="report-column-check">
                <input
                  type="checkbox"
                  checked={columns.hadir}
                  onChange={(e) => setColumns({ ...columns, hadir: e.target.checked })}
                />
                <span>✅ Hadir</span>
              </label>
              <label className="report-column-check">
                <input
                  type="checkbox"
                  checked={columns.izin}
                  onChange={(e) => setColumns({ ...columns, izin: e.target.checked })}
                />
                <span>📋 Izin</span>
              </label>
              <label className="report-column-check">
                <input
                  type="checkbox"
                  checked={columns.sakit}
                  onChange={(e) => setColumns({ ...columns, sakit: e.target.checked })}
                />
                <span>🏥 Sakit</span>
              </label>
              <label className="report-column-check">
                <input
                  type="checkbox"
                  checked={columns.cuti}
                  onChange={(e) => setColumns({ ...columns, cuti: e.target.checked })}
                />
                <span>🏖️ Cuti</span>
              </label>
              <label className="report-column-check">
                <input
                  type="checkbox"
                  checked={columns.kurangJam}
                  onChange={(e) => setColumns({ ...columns, kurangJam: e.target.checked })}
                />
                <span>⏰ Kurang Jam</span>
              </label>
              <label className="report-column-check report-column-check-detail">
                <input
                  type="checkbox"
                  checked={columns.detailPerHari}
                  onChange={(e) => setColumns({ ...columns, detailPerHari: e.target.checked })}
                />
                <span>📅 Detail per hari (tanggal per tanggal)</span>
              </label>
            </div>
          </div>

          <div className="card" style={{ background: '#f8fbff', border: '1px solid #dbeafe' }}>
            <h3 style={{ margin: '0 0 12px', fontSize: '0.95rem', color: '#1e3a8a' }}>
              Ringkasan Data
            </h3>
            <dl className="summary-grid">
              <div>
                <dt>Total Pegawai</dt>
                <dd>{isLoading ? '...' : summary.total}</dd>
              </div>
              <div>
                <dt>Sudah Hadir</dt>
                <dd style={{ color: '#166534' }}>{isLoading ? '...' : summary.hadir}</dd>
              </div>
              <div>
                <dt>Belum Hadir</dt>
                <dd style={{ color: '#991b1b' }}>{isLoading ? '...' : summary.belumHadir}</dd>
              </div>
              <div>
                <dt>Persentase Kehadiran</dt>
                <dd style={{ color: '#1d4ed8' }}>{isLoading ? '...' : `${summary.persentaseKehadiran}%`}</dd>
              </div>
            </dl>
          </div>

          <div className="button-row">
            <button
              className="primary-button"
              type="button"
              onClick={handlePreview}
              disabled={isLoading || filteredEmployees.length === 0}
            >
              {isLoading ? 'Memuat Data...' : 'Preview Laporan'}
            </button>
            <button
              className="secondary-button"
              type="button"
              onClick={handleExport}
              disabled={isLoading || filteredEmployees.length === 0}
            >
              {exportFormat === 'pdf' ? '🖨️ Cetak PDF' : '📊 Export CSV'}
            </button>
          </div>
        </div>

        {!isLoading && filteredEmployees.length > 0 ? (
          <div className="card stack">
            <div>
              <h3 style={{ margin: 0, fontSize: '1rem' }}>Preview Data Pegawai</h3>
              <p className="subtitle" style={{ marginTop: 4 }}>
                {filteredEmployees.length} pegawai akan ditampilkan dalam laporan
              </p>
            </div>
            <div style={{ maxHeight: '300px', overflowY: 'auto' }}>
              <div className="dashboard-support-list">
                {filteredEmployees.slice(0, 10).map((employee) => (
                  <article
                    key={`${employee.nik}-preview`}
                    className="dashboard-support-item"
                    style={{ padding: '10px', fontSize: '0.88rem' }}
                  >
                    <strong>{employee.nama}</strong>
                    <p style={{ margin: '2px 0', color: '#64748b', fontSize: '0.82rem' }}>
                      {employee.nik} • {employee.jabatan || 'Jabatan belum diatur'}
                    </p>
                    <small style={{ color: '#94a3b8' }}>
                      {employee.status_kehadiran === 'belum_absen' ? 'Belum absen' : `Masuk: ${employee.jam_masuk || '--:--'} | Pulang: ${employee.jam_pulang || '--:--'}`}
                    </small>
                  </article>
                ))}
                {filteredEmployees.length > 10 ? (
                  <p style={{ textAlign: 'center', color: '#64748b', fontSize: '0.82rem', padding: '8px' }}>
                    ... dan {filteredEmployees.length - 10} pegawai lainnya
                  </p>
                ) : null}
              </div>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
