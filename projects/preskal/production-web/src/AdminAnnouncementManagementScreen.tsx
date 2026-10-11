import { useEffect, useState } from 'react';
import type { RuntimeConfig } from './config/runtimeConfig';
import type { AuthSessionSnapshot, AppRoute } from './auth';
import { appRoutes } from './auth';
import {
  adminCreateAnnouncement,
  adminDeleteAnnouncement,
  adminGetAllAnnouncements,
  adminUpdateAnnouncement,
} from './announcementClient';
import type { Announcement, AnnouncementCreatePayload, AnnouncementUpdatePayload } from './contracts/announcement';

export interface AdminAnnouncementManagementScreenProps {
  runtimeConfig: RuntimeConfig;
  session: AuthSessionSnapshot;
  onNavigate: (route: AppRoute) => void;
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

export function AdminAnnouncementManagementScreen(props: AdminAnnouncementManagementScreenProps) {
  const [announcements, setAnnouncements] = useState<Announcement[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isDialogOpen, setIsDialogOpen] = useState(false);
  const [editingAnnouncement, setEditingAnnouncement] = useState<Announcement | null>(null);
  const [actionMessage, setActionMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  useEffect(() => {
    void loadAnnouncements();
  }, []);

  async function loadAnnouncements() {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const data = await adminGetAllAnnouncements({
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

  function showActionMessage(type: 'success' | 'error', text: string) {
    setActionMessage({ type, text });
    window.setTimeout(() => setActionMessage(null), 3500);
  }

  function openCreateDialog() {
    setEditingAnnouncement(null);
    setIsDialogOpen(true);
  }

  function openEditDialog(announcement: Announcement) {
    setEditingAnnouncement(announcement);
    setIsDialogOpen(true);
  }

  function closeDialog() {
    setIsDialogOpen(false);
    setEditingAnnouncement(null);
  }

  async function handleSave(payload: AnnouncementCreatePayload) {
    try {
      if (editingAnnouncement) {
        const updatePayload: AnnouncementUpdatePayload = {
          title: payload.title,
          content: payload.content,
          priority: payload.priority,
        };
        await adminUpdateAnnouncement(
          { config: props.runtimeConfig, session: props.session },
          editingAnnouncement.id,
          updatePayload
        );
        showActionMessage('success', 'Pengumuman berhasil diupdate');
      } else {
        await adminCreateAnnouncement(
          { config: props.runtimeConfig, session: props.session },
          payload
        );
        showActionMessage('success', 'Pengumuman berhasil dibuat');
      }
      closeDialog();
      await loadAnnouncements();
    } catch (err) {
      showActionMessage('error', err instanceof Error ? err.message : 'Gagal menyimpan');
    }
  }

  async function handleToggleActive(announcement: Announcement) {
    try {
      await adminUpdateAnnouncement(
        { config: props.runtimeConfig, session: props.session },
        announcement.id,
        { is_active: !announcement.is_active }
      );
      showActionMessage('success', announcement.is_active ? 'Pengumuman dinonaktifkan' : 'Pengumuman diaktifkan');
      await loadAnnouncements();
    } catch (err) {
      showActionMessage('error', err instanceof Error ? err.message : 'Gagal mengubah status');
    }
  }

  async function handleDelete(announcement: Announcement) {
    const confirmed = window.confirm(`Apakah Anda yakin ingin menghapus pengumuman "${announcement.title}"?`);
    if (!confirmed) return;
    try {
      const success = await adminDeleteAnnouncement(
        { config: props.runtimeConfig, session: props.session },
        announcement.id
      );
      if (success) {
        showActionMessage('success', 'Pengumuman berhasil dihapus');
        await loadAnnouncements();
      } else {
        showActionMessage('error', 'Gagal menghapus pengumuman');
      }
    } catch (err) {
      showActionMessage('error', err instanceof Error ? err.message : 'Gagal menghapus');
    }
  }

  function handleView(announcement: Announcement) {
    const detailUrl = `${appRoutes.announcementDetail}?id=${announcement.id}` as AppRoute;
    props.onNavigate(detailUrl);
  }

  function handleBack() {
    props.onNavigate(appRoutes.dashboard);
  }

  return (
    <div className="screen-container wide admin-announcement-screen">
      <div className="screen-header">
        <button className="secondary-button" type="button" onClick={handleBack} aria-label="Kembali">
          ← Kembali
        </button>
        <h1>Manajemen Pengumuman</h1>
        <button
          className="secondary-button"
          type="button"
          onClick={() => void loadAnnouncements()}
          aria-label="Refresh"
        >
          🔄 Refresh
        </button>
      </div>

      {actionMessage ? (
        <div className={`status-banner ${actionMessage.type === 'success' ? 'success' : 'error'}`} role="alert">
          {actionMessage.type === 'success' ? '✅' : '⚠️'} {actionMessage.text}
        </div>
      ) : null}

      {isLoading ? (
        <div className="loading-state">
          <div className="spinner" />
          <p>Memuat pengumuman...</p>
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
      ) : announcements.length === 0 ? (
        <div className="empty-state">
          <div className="empty-icon">📢</div>
          <h2>Belum Ada Pengumuman</h2>
          <p>Tekan tombol "+ Buat" untuk membuat pengumuman baru</p>
        </div>
      ) : (
        <div className="announcement-list">
          {announcements.map((announcement) => (
            <div
              key={announcement.id}
              className={`announcement-card admin ${announcement.is_active ? 'active' : 'inactive'}`}
            >
              <button
                className="announcement-card-clickable"
                type="button"
                onClick={() => handleView(announcement)}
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
                <p className="announcement-card-preview">{stripHtml(announcement.content)}</p>
              </button>
              <div className="announcement-card-actions">
                <button
                  className="secondary-button small"
                  type="button"
                  onClick={() => handleToggleActive(announcement)}
                >
                  {announcement.is_active ? '👁️‍🗨️ Nonaktifkan' : '👁️ Aktifkan'}
                </button>
                <button
                  className="secondary-button small"
                  type="button"
                  onClick={() => openEditDialog(announcement)}
                >
                  ✏️ Edit
                </button>
                <button
                  className="danger-button small"
                  type="button"
                  onClick={() => void handleDelete(announcement)}
                >
                  🗑️ Hapus
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <button
        className="floating-action-button"
        type="button"
        onClick={openCreateDialog}
        aria-label="Buat pengumuman baru"
      >
        + Buat Pengumuman
      </button>

      {isDialogOpen ? (
        <AnnouncementFormDialog
          announcement={editingAnnouncement}
          onCancel={closeDialog}
          onSave={(payload) => void handleSave(payload)}
        />
      ) : null}
    </div>
  );
}

interface AnnouncementFormDialogProps {
  announcement: Announcement | null;
  onCancel: () => void;
  onSave: (payload: AnnouncementCreatePayload) => void;
}

function AnnouncementFormDialog(props: AnnouncementFormDialogProps) {
  const [title, setTitle] = useState(props.announcement?.title ?? '');
  const [content, setContent] = useState(props.announcement?.content ?? '');
  const [priority, setPriority] = useState<number>(props.announcement?.priority ?? 0);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);

  function handleSubmit() {
    const trimmedTitle = title.trim();
    const trimmedContent = content.trim();
    if (!trimmedTitle) {
      setValidationError('Judul wajib diisi');
      return;
    }
    if (!trimmedContent) {
      setValidationError('Konten wajib diisi');
      return;
    }
    setValidationError(null);
    setIsSubmitting(true);
    try {
      props.onSave({ title: trimmedTitle, content: trimmedContent, priority });
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true">
      <div className="modal-dialog">
        <h2 className="modal-title">
          {props.announcement ? 'Edit Pengumuman' : 'Buat Pengumuman Baru'}
        </h2>
        <div className="modal-body">
          <div className="form-group">
            <label htmlFor="announcement-title">Judul</label>
            <input
              id="announcement-title"
              type="text"
              className="form-input"
              placeholder="Masukkan judul pengumuman"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              maxLength={120}
            />
          </div>
          <div className="form-group">
            <label htmlFor="announcement-content">Konten</label>
            <textarea
              id="announcement-content"
              className="form-textarea"
              placeholder="Masukkan konten pengumuman"
              value={content}
              onChange={(e) => setContent(e.target.value)}
              rows={6}
            />
            <p className="form-hint">
              Tips: Gunakan URL lengkap (http:// atau https://) untuk tautan yang dapat diklik
            </p>
          </div>
          <div className="form-group">
            <label>Prioritas</label>
            <div className="radio-group">
              <label className="radio-label">
                <input
                  type="radio"
                  name="announcement-priority"
                  value="0"
                  checked={priority === 0}
                  onChange={() => setPriority(0)}
                />
                <span>Normal</span>
              </label>
              <label className="radio-label">
                <input
                  type="radio"
                  name="announcement-priority"
                  value="1"
                  checked={priority === 1}
                  onChange={() => setPriority(1)}
                />
                <span>Penting</span>
              </label>
            </div>
          </div>
          {validationError ? (
            <div className="form-error" role="alert">
              ⚠️ {validationError}
            </div>
          ) : null}
        </div>
        <div className="modal-actions">
          <button
            className="secondary-button"
            type="button"
            onClick={props.onCancel}
            disabled={isSubmitting}
          >
            Batal
          </button>
          <button
            className="primary-button"
            type="button"
            onClick={handleSubmit}
            disabled={isSubmitting}
          >
            {isSubmitting ? 'Menyimpan...' : props.announcement ? 'Simpan' : 'Buat'}
          </button>
        </div>
      </div>
    </div>
  );
}
