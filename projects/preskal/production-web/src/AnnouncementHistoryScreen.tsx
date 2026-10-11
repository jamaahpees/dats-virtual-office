import { useEffect, useState } from 'react';
import type { RuntimeConfig } from './config/runtimeConfig';
import type { AuthSessionSnapshot, AppRoute } from './auth';
import { appRoutes } from './auth';
import { getAllAnnouncementsForUser } from './announcementClient';
import type { Announcement } from './contracts/announcement';

export interface AnnouncementHistoryScreenProps {
  runtimeConfig: RuntimeConfig;
  session: AuthSessionSnapshot;
  onNavigate: (route: AppRoute) => void;
}

interface DateFilter {
  label: string;
  date: Date | null;
}

const DATE_FILTERS: DateFilter[] = [
  { label: 'Semua', date: null },
  { label: 'Hari Ini', date: new Date() },
  { label: 'Kemarin', date: new Date(Date.now() - 86400000) },
  { label: '7 Hari Lalu', date: new Date(Date.now() - 7 * 86400000) },
  { label: '30 Hari Lalu', date: new Date(Date.now() - 30 * 86400000) },
];

function isSameDay(d1: Date, d2: Date): boolean {
  return (
    d1.getFullYear() === d2.getFullYear() &&
    d1.getMonth() === d2.getMonth() &&
    d1.getDate() === d2.getDate()
  );
}

function formatDate(date: Date): string {
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];
  const day = String(date.getDate()).padStart(2, '0');
  const month = months[date.getMonth()];
  const year = date.getFullYear();
  const hours = String(date.getHours()).padStart(2, '0');
  const minutes = String(date.getMinutes()).padStart(2, '0');
  return `${day} ${month} ${year}, ${hours}:${minutes}`;
}

function stripHtml(html: string): string {
  return html.replace(/<[^>]*>/g, '');
}

function getContentPreview(content: string, maxLength = 100): string {
  const cleaned = stripHtml(content);
  if (cleaned.length <= maxLength) {
    return cleaned;
  }
  return `${cleaned.substring(0, maxLength)}...`;
}

export function AnnouncementHistoryScreen(props: AnnouncementHistoryScreenProps) {
  const [announcements, setAnnouncements] = useState<Announcement[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [selectedDate, setSelectedDate] = useState<Date | null>(null);

  const filteredAnnouncements =
    selectedDate === null
      ? announcements
      : announcements.filter((a) => isSameDay(new Date(a.created_at), selectedDate));

  useEffect(() => {
    void loadAnnouncements();
  }, []);

  async function loadAnnouncements() {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const data = await getAllAnnouncementsForUser({
        config: props.runtimeConfig,
        session: props.session,
      });
      setAnnouncements(data);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Terjadi kesalahan');
    } finally {
      setIsLoading(false);
    }
  }

  function handleAnnouncementClick(announcement: Announcement) {
    const detailUrl = `${appRoutes.announcementDetail}?id=${announcement.id}` as AppRoute;
    props.onNavigate(detailUrl);
  }

  function handleBackClick() {
    props.onNavigate(appRoutes.announcements);
  }

  return (
    <div className="screen-container announcement-history-screen">
      <div className="screen-header">
        <button
          className="secondary-button"
          type="button"
          onClick={handleBackClick}
          aria-label="Kembali"
        >
          ← Kembali
        </button>
        <h1>Riwayat Pengumuman</h1>
      </div>

      {isLoading ? (
        <div className="loading-state">
          <div className="spinner" />
          <p>Memuat riwayat...</p>
        </div>
      ) : errorMessage ? (
        <div className="error-state">
          <div className="error-icon">⚠️</div>
          <h2>Gagal Memuat</h2>
          <p>{errorMessage}</p>
          <button className="primary-button" type="button" onClick={() => void loadAnnouncements()}>
            Coba Lagi
          </button>
        </div>
      ) : (
        <>
          <div className="announcement-date-filter">
            <div className="announcement-date-filter-header">
              <p className="eyebrow">Filter Tanggal</p>
              {selectedDate !== null ? (
                <button
                  className="text-button"
                  type="button"
                  onClick={() => setSelectedDate(null)}
                >
                  Reset
                </button>
              ) : null}
            </div>
            <div className="announcement-date-filter-buttons">
              {DATE_FILTERS.map((filter) => {
                const isSelected =
                  filter.date === null
                    ? selectedDate === null
                    : selectedDate !== null && isSameDay(selectedDate, filter.date);
                return (
                  <button
                    key={filter.label}
                    className={`announcement-date-chip ${isSelected ? 'selected' : ''}`}
                    type="button"
                    onClick={() => setSelectedDate(filter.date)}
                  >
                    {filter.label}
                  </button>
                );
              })}
            </div>
          </div>

          {filteredAnnouncements.length === 0 ? (
            <div className="empty-state">
              <div className="empty-icon">📜</div>
              <h2>Belum Ada Riwayat</h2>
              <p>Belum ada pengumuman yang pernah dibuat</p>
            </div>
          ) : (
            <div className="announcement-list">
              {filteredAnnouncements.map((announcement) => (
                <button
                  key={announcement.id}
                  className={`announcement-card ${announcement.is_active ? 'active' : 'inactive'}`}
                  type="button"
                  onClick={() => handleAnnouncementClick(announcement)}
                >
                  <div className="announcement-card-header">
                    <div className="announcement-card-badges">
                      <span
                        className={`announcement-badge ${
                          announcement.priority > 0 ? 'priority-high' : 'priority-normal'
                        }`}
                      >
                        {announcement.priority > 0 ? 'Penting' : 'Info'}
                      </span>
                      <span
                        className={`announcement-badge ${
                          announcement.is_active ? 'status-active' : 'status-inactive'
                        }`}
                      >
                        {announcement.is_active ? 'Aktif' : 'Nonaktif'}
                      </span>
                    </div>
                    <span className="announcement-date">{formatDate(new Date(announcement.created_at))}</span>
                  </div>
                  <h3 className="announcement-card-title">{announcement.title}</h3>
                  <p className="announcement-card-preview">
                    {getContentPreview(announcement.content)}
                  </p>
                </button>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
