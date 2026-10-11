import { useEffect, useState } from 'react';
import type { AuthSessionSnapshot } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import {
  getInstitutionSettings,
  updateInstitutionSettings,
  uploadInstitutionAsset,
  type InstitutionSettings,
} from './adminUserClient';

export interface AdminInstitutionSettingsScreenProps {
  session: AuthSessionSnapshot;
  runtimeConfig: RuntimeConfig;
  onBack: () => void;
}

export function AdminInstitutionSettingsScreen(props: AdminInstitutionSettingsScreenProps) {
  const [settings, setSettings] = useState<InstitutionSettings | null>(null);
  const [instansiName, setInstansiName] = useState('');
  const [signerName, setSignerName] = useState('');
  const [signerRole, setSignerRole] = useState('');
  const [isBusy, setIsBusy] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [statusMessage, setStatusMessage] = useState<{ tone: 'success' | 'warning' | 'error'; text: string } | null>(null);

  const clientDeps = { config: props.runtimeConfig, session: props.session };

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      setIsLoading(true);
      try {
        const data = await getInstitutionSettings({ config: props.runtimeConfig });
        if (!cancelled && data) {
          setSettings(data);
          setInstansiName(data.instansi_name);
          setSignerName(data.signer_name);
          setSignerRole(data.signer_role);
        }
      } catch {
        if (!cancelled) setStatusMessage({ tone: 'warning', text: 'Gagal memuat pengaturan. Coba refresh.' });
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [props.runtimeConfig]);

  async function handleSave() {
    setIsBusy(true);
    setStatusMessage(null);
    try {
      const updated = await updateInstitutionSettings(clientDeps, {
        instansi_name: instansiName.trim(),
        signer_name: signerName.trim(),
        signer_role: signerRole.trim(),
      });
      setSettings(updated);
      setStatusMessage({ tone: 'success', text: 'Pengaturan berhasil disimpan.' });
    } catch (error) {
      setStatusMessage({ tone: 'error', text: error instanceof Error ? error.message : 'Gagal menyimpan.' });
    } finally {
      setIsBusy(false);
    }
  }

  async function handleUploadLogo(file: File) {
    setIsBusy(true);
    setStatusMessage(null);
    try {
      const url = await uploadInstitutionAsset(clientDeps, file, 'logo');
      const updated = await updateInstitutionSettings(clientDeps, { logo_url: url });
      setSettings(updated);
      setStatusMessage({ tone: 'success', text: 'Logo berhasil diupload.' });
    } catch (error) {
      setStatusMessage({ tone: 'error', text: error instanceof Error ? error.message : 'Gagal upload logo.' });
    } finally {
      setIsBusy(false);
    }
  }

  async function handleUploadSignature(file: File) {
    setIsBusy(true);
    setStatusMessage(null);
    try {
      const url = await uploadInstitutionAsset(clientDeps, file, 'signature');
      const updated = await updateInstitutionSettings(clientDeps, { signer_signature_url: url });
      setSettings(updated);
      setStatusMessage({ tone: 'success', text: 'Tandatangan berhasil diupload.' });
    } catch (error) {
      setStatusMessage({ tone: 'error', text: error instanceof Error ? error.message : 'Gagal upload tandatangan.' });
    } finally {
      setIsBusy(false);
    }
  }

  async function handleRemoveLogo() {
    setIsBusy(true);
    setStatusMessage(null);
    try {
      await updateInstitutionSettings(clientDeps, { logo_url: null });
      setSettings((prev) => prev ? { ...prev, logo_url: null } : prev);
      setStatusMessage({ tone: 'success', text: 'Logo dihapus.' });
    } catch (error) {
      setStatusMessage({ tone: 'error', text: error instanceof Error ? error.message : 'Gagal hapus logo.' });
    } finally {
      setIsBusy(false);
    }
  }

  async function handleRemoveSignature() {
    setIsBusy(true);
    setStatusMessage(null);
    try {
      await updateInstitutionSettings(clientDeps, { signer_signature_url: null });
      setSettings((prev) => prev ? { ...prev, signer_signature_url: null } : prev);
      setStatusMessage({ tone: 'success', text: 'Tandatangan dihapus.' });
    } catch (error) {
      setStatusMessage({ tone: 'error', text: error instanceof Error ? error.message : 'Gagal hapus tandatangan.' });
    } finally {
      setIsBusy(false);
    }
  }

  return (
    <div className="screen-container">
      <header className="screen-appbar">
        <button className="screen-back-button" aria-label="Kembali" onClick={props.onBack} type="button">
          <span aria-hidden="true">←</span>
        </button>
        <h1 className="screen-title">Pengaturan Laporan</h1>
      </header>

      <div className="screen-body">
        {statusMessage ? (
          <div className={`status-banner ${statusMessage.tone}`} role="status">{statusMessage.text}</div>
        ) : null}

        <div className="card stack">
          <div>
            <p className="eyebrow">Profil Instansi</p>
            <h2>Logo, Nama, dan Tandatangan</h2>
            <p className="subtitle">Pengaturan ini digunakan di cetak laporan absensi. Logo dan tandatangan disimpan di Supabase Storage.</p>
          </div>

          <div className="admin-user-form-grid">
            <label className="field field-span-full">
              <span>Nama Instansi</span>
              <input value={instansiName} onChange={(e) => setInstansiName(e.target.value)} placeholder="Balai Wilayah Sungai Kalimantan V" />
            </label>

            <label className="field field-span-full">
              <span>Nama Penandatangan</span>
              <input value={signerName} onChange={(e) => setSignerName(e.target.value)} placeholder="Nama Kepala Bagian HRD" />
            </label>

            <label className="field field-span-full">
              <span>Jabatan Penandatangan</span>
              <input value={signerRole} onChange={(e) => setSignerRole(e.target.value)} placeholder="Kepala Bagian HRD" />
            </label>
          </div>

          <div className="button-row">
            <button className="primary-button" type="button" disabled={isBusy} onClick={handleSave}>
              {isBusy ? 'Menyimpan...' : 'Simpan Pengaturan'}
            </button>
          </div>
        </div>

        <div className="card stack">
          <div>
            <h3 style={{ margin: 0 }}>Logo Instansi</h3>
            <p className="subtitle">Upload logo untuk ditampilkan di header laporan (PNG/JPG, maks 500KB).</p>
          </div>
          {settings?.logo_url ? (
            <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
              <img src={settings.logo_url} alt="Logo" style={{ width: 80, height: 80, objectFit: 'contain', border: '1px solid #e2e8f0', borderRadius: 8 }} />
              <button className="danger-button" type="button" disabled={isBusy} onClick={handleRemoveLogo}>Hapus Logo</button>
            </div>
          ) : null}
          <label className="field">
            <span>Upload Logo Baru</span>
            <input type="file" accept="image/png,image/jpeg" onChange={(e) => { const f = e.target.files?.[0]; if (f) void handleUploadLogo(f); }} />
          </label>
        </div>

        <div className="card stack">
          <div>
            <h3 style={{ margin: 0 }}>Tandatangan</h3>
            <p className="subtitle">Upload gambar tandatangan untuk dicetak di laporan (PNG, maks 500KB, background transparan).</p>
          </div>
          {settings?.signer_signature_url ? (
            <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
              <img src={settings.signer_signature_url} alt="Tandatangan" style={{ height: 60, width: 'auto', objectFit: 'contain', border: '1px solid #e2e8f0', borderRadius: 8 }} />
              <button className="danger-button" type="button" disabled={isBusy} onClick={handleRemoveSignature}>Hapus Tandatangan</button>
            </div>
          ) : null}
          <label className="field">
            <span>Upload Tandatangan Baru</span>
            <input type="file" accept="image/png,image/jpeg" onChange={(e) => { const f = e.target.files?.[0]; if (f) void handleUploadSignature(f); }} />
          </label>
        </div>
      </div>
    </div>
  );
}
