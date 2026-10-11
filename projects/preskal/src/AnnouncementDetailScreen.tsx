import { useEffect, useState } from 'react';
import type { RuntimeConfig } from './config/runtimeConfig';
import type { AuthSessionSnapshot, AppRoute } from './auth';
import type { Announcement } from './contracts/announcement';
import { getAnnouncementById } from './announcementClient';

export interface AnnouncementDetailScreenProps {
  runtimeConfig: RuntimeConfig;
  session: AuthSessionSnapshot;
  onNavigate: (route: AppRoute) => void;
  announcementId?: string;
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

export function AnnouncementDetailScreen(props: AnnouncementDetailScreenProps) {
  const [announcement, setAnnouncement] = useState<Announcement | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (props.announcementId) {
      void loadAnnouncement(props.announcementId);
    } else {
      setErrorMessage('Pengumuman tidak ditemukan.');
      setIsLoading(false);
    }
  }, [props.announcementId]);

  async function loadAnnouncement(id: string) {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const data = await getAnnouncementById(
        { config: props.runtimeConfig, session: props.session },
        id
      );
      setAnnouncement(data);
      if (!data) {
        setErrorMessage('Pengumuman tidak ditemukan.');
      }
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Terjadi kesalahan');
    } finally {
      setIsLoading(false);
    }
  }

  function handleBack() {
    props.onNavigate(props.session.session.role === 'admin' ? '/admin/announcements' : '/announcements');
  }

  if (isLoading) {
    return (
      <div className="screen-container">
        <div className="screen-header">
          <button className="secondary-button" type="button" onClick={handleBack} aria-label="Kembali">
            ← Kembali
          </button>
          <h1>Detail Pengumuman</h1>
        </div>
        <div className="loading-state">
          <div className="spinner" />
          <p>Memuat pengumuman...</p>
        </div>
      </div>
    );
  }

  if (errorMessage || !announcement) {
    return (
      <div className="screen-container">
        <div className="screen-header">
          <button className="secondary-button" type="button" onClick={handleBack} aria-label="Kembali">
            ← Kembali
          </button>
          <h1>Detail Pengumuman</h1>
        </div>
        <div className="error-state">
          <div className="error-icon">⚠️</div>
          <h2>Pengumuman tidak ditemukan</h2>
          <p>{errorMessage || 'Terjadi kesalahan saat memuat pengumuman.'}</p>
          <button className="primary-button" type="button" onClick={handleBack}>
            Kembali
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="screen-container announcement-detail-screen">
      <div className="screen-header">
        <button className="secondary-button" type="button" onClick={handleBack} aria-label="Kembali">
          ← Kembali
        </button>
        <h1>Detail Pengumuman</h1>
      </div>

      <div className="announcement-detail-card">
        <div className="announcement-detail-badges">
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

        <h2 className="announcement-detail-title">{announcement.title}</h2>

        <div className="announcement-detail-meta">
          <span>🕐 {formatDate(new Date(announcement.created_at))}</span>
          {announcement.created_by_username ? (
            <span>👤 {announcement.created_by_username}</span>
          ) : null}
        </div>

        {announcement.updated_at ? (
          <p className="announcement-detail-updated">
            ✏️ Diperbarui: {formatDate(new Date(announcement.updated_at))}
          </p>
        ) : null}

        <hr className="announcement-detail-divider" />

        <div className="announcement-detail-content">
          {stripHtml(announcement.content)}
        </div>
      </div>
    </div>
  );
}
