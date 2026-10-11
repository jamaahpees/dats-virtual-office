import { useEffect, useMemo, useState } from 'react';
import type {
  CircleMarkerOptions,
  LatLngExpression,
  LatLngTuple,
  LeafletMouseEvent,
  MapOptions,
  PathOptions,
  TileLayerOptions,
} from 'leaflet';
import {
  Circle,
  CircleMarker,
  MapContainer,
  TileLayer,
  useMap,
  useMapEvents,
} from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import type { AuthSessionSnapshot } from './auth';
import { appRoutes } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import type {
  AdminLocationRadiusPresetRecord,
  AdminUserWorkLocationRecord,
  AppUserRecord,
  UserRole,
} from './contracts';
import {
  assignAdminUserWorkLocationBatch,
  createAdminUser,
  deleteAdminLocationRadiusPreset,
  deleteAdminUserWorkLocation,
  deleteAdminUser,
  editAdminUserData,
  isValidWorkRadius,
  listAdminLocationRadiusPresets,
  listAdminUserWorkLocations,
  listAdminUsers,
  maxWorkRadiusMeters,
  minWorkRadiusMeters,
  normalizeOptionalCoordinate,
  resetAdminUserPassword,
  upsertAdminUserWorkLocation,
  upsertAdminLocationRadiusPreset,
  updateAdminUserRadius,
} from './adminUserClient';
import {
  fetchFaceValidationSettings,
  updateFaceValidationSettings,
} from './faceValidationSettingsClient';
import {
  normalizeFaceValidationSettings,
  type FaceValidationSettings,
} from './faceValidationSettings';

interface AdminUserManagementPanelProps {
  session: AuthSessionSnapshot;
  runtimeConfig: RuntimeConfig;
  onNavigate?: (route: string) => void;
}

interface WebMapTileOption {
  label: string;
  urlTemplate: string;
  attribution: string;
}

interface AdminMapPickerDialogProps {
  open: boolean;
  initialLat: number;
  initialLng: number;
  initialRadius: number;
  presets: AdminLocationRadiusPresetRecord[];
  onClose: () => void;
  onApply: (value: {
    latitude: number;
    longitude: number;
    radiusMeters: number;
    presetName: string;
    workLocation: string;
  }) => void;
}

interface CreateFormState {
  username: string;
  password: string;
  fullName: string;
  nikNip: string;
  role: UserRole;
  jabatan: string;
  workLocation: string;
  workLat: string;
  workLng: string;
  workRadiusMeters: string;
}

const defaultCreateForm: CreateFormState = {
  username: '',
  password: '',
  fullName: '',
  nikNip: '',
  role: 'user',
  jabatan: '',
  workLocation: '',
  workLat: '',
  workLng: '',
  workRadiusMeters: '200',
};

const defaultMapLatitude = -2.5547;
const defaultMapLongitude = 118.0149;

const webMapTileOptions: WebMapTileOption[] = [
  {
    label: 'Google CN Satellite',
    urlTemplate: 'https://www.google.cn/maps/vt?lyrs=s@189&gl=cn&x={x}&y={y}&z={z}',
    attribution: '&copy; Google CN',
  },
  {
    label: 'ArcGIS World Imagery',
    urlTemplate: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attribution: '&copy; Esri, Maxar, Earthstar Geographics',
  },
  {
    label: 'OpenStreetMap',
    urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: '&copy; OpenStreetMap contributors',
  },
];

function clampLatitude(value: number) {
  if (!Number.isFinite(value)) {
    return defaultMapLatitude;
  }
  return Math.max(-90, Math.min(90, value));
}

function clampLongitude(value: number) {
  if (!Number.isFinite(value)) {
    return defaultMapLongitude;
  }
  return Math.max(-180, Math.min(180, value));
}

function normalizeMapRadius(value: number) {
  if (!Number.isFinite(value)) {
    return minWorkRadiusMeters;
  }
  return Math.max(minWorkRadiusMeters, Math.min(maxWorkRadiusMeters, Math.round(value)));
}

function AdminMapViewportSync(props: { latitude: number; longitude: number }) {
  const map = useMap();

  useEffect(() => {
    map.setView([props.latitude, props.longitude], map.getZoom(), { animate: false });
  }, [map, props.latitude, props.longitude]);

  return null;
}

function AdminMapPickerEvents(props: {
  latitude: number;
  longitude: number;
  onPick: (value: { latitude: number; longitude: number }) => void;
}) {
  const markerCenter: LatLngExpression = [props.latitude, props.longitude];
  const markerOptions: CircleMarkerOptions = {
    radius: 8,
    color: '#2563eb',
    fillColor: '#3b82f6',
    fillOpacity: 0.9,
  };

  useMapEvents({
    click(event: LeafletMouseEvent) {
      props.onPick({
        latitude: event.latlng.lat,
        longitude: event.latlng.lng,
      });
    },
  });

  return <CircleMarker center={markerCenter} pathOptions={markerOptions} radius={markerOptions.radius} />;
}

function AdminMapPickerDialog(props: AdminMapPickerDialogProps) {
  const [selectedTileIndex, setSelectedTileIndex] = useState(0);
  const [latitude, setLatitude] = useState(clampLatitude(props.initialLat));
  const [longitude, setLongitude] = useState(clampLongitude(props.initialLng));
  const [radiusMeters, setRadiusMeters] = useState(normalizeMapRadius(props.initialRadius));
  const [presetLabel, setPresetLabel] = useState('');
  const [workLocation, setWorkLocation] = useState('');
  const [isResolvingCurrentLocation, setIsResolvingCurrentLocation] = useState(false);
  const [currentLocationError, setCurrentLocationError] = useState('');

  useEffect(() => {
    if (!props.open) {
      return;
    }

    setLatitude(clampLatitude(props.initialLat));
    setLongitude(clampLongitude(props.initialLng));
    setRadiusMeters(normalizeMapRadius(props.initialRadius));
    setPresetLabel('');
    setWorkLocation('');
    setIsResolvingCurrentLocation(false);
    setCurrentLocationError('');
  }, [props.initialLat, props.initialLng, props.initialRadius, props.open]);

  function useCurrentBrowserLocation() {
    if (!navigator.geolocation) {
      setCurrentLocationError('Browser ini belum mendukung geolokasi untuk memilih titik saat ini.');
      return;
    }

    setIsResolvingCurrentLocation(true);
    setCurrentLocationError('');
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLatitude(clampLatitude(position.coords.latitude));
        setLongitude(clampLongitude(position.coords.longitude));
        setIsResolvingCurrentLocation(false);
      },
      (error) => {
        let message = 'Gagal mengambil lokasi saat ini dari browser.';
        if (error.code === error.PERMISSION_DENIED) {
          message = 'Izin lokasi ditolak. Izinkan akses lokasi browser lalu coba lagi.';
        } else if (error.code === error.POSITION_UNAVAILABLE) {
          message = 'Lokasi saat ini belum tersedia. Coba lagi setelah GPS aktif.';
        } else if (error.code === error.TIMEOUT) {
          message = 'Pengambilan lokasi terlalu lama. Coba lagi.';
        }

        setCurrentLocationError(message);
        setIsResolvingCurrentLocation(false);
      },
      {
        enableHighAccuracy: true,
        timeout: 10000,
        maximumAge: 0,
      },
    );
  }

  if (!props.open) {
    return null;
  }

  const activeTile = webMapTileOptions[selectedTileIndex] ?? webMapTileOptions[0];
  const mapCenter: LatLngTuple = [latitude, longitude];
  const mapOptions: MapOptions = {
    center: mapCenter,
    zoom: 15,
    scrollWheelZoom: true,
  };
  const tileLayerProps: TileLayerOptions & { url: string } = {
    attribution: activeTile.attribution,
    url: activeTile.urlTemplate,
  };
  const circlePathOptions: PathOptions = {
    color: '#22c55e',
    fillColor: '#4ade80',
    fillOpacity: 0.18,
  };
  const circleProps = {
    center: mapCenter,
    radius: radiusMeters,
    pathOptions: circlePathOptions,
  };

  return (
    <div className="admin-map-dialog-backdrop" role="dialog" aria-modal="true" aria-label="Pilih titik lokasi kerja dari peta">
      <div className="admin-map-dialog">
        <div className="admin-map-dialog-header">
          <div>
            <h3>Pilih titik dari peta</h3>
            <p>Klik peta untuk mengisi latitude, longitude, dan radius seperti alur Android. Favorit database juga bisa langsung diterapkan dari sini.</p>
          </div>
          <button className="secondary-button" type="button" onClick={props.onClose}>
            Tutup
          </button>
        </div>

        <div className="admin-map-toolbar">
          <div className="admin-map-basemap-group">
            {webMapTileOptions.map((option, index) => (
              <button
                key={option.label}
                className={index === selectedTileIndex ? 'primary-button' : 'secondary-button'}
                type="button"
                onClick={() => setSelectedTileIndex(index)}
              >
                {option.label}
              </button>
            ))}
          </div>
          <div className="admin-map-toolbar-secondary">
            <button
              className="secondary-button"
              type="button"
              disabled={isResolvingCurrentLocation}
              onClick={useCurrentBrowserLocation}
            >
              {isResolvingCurrentLocation ? 'Mengambil lokasi...' : 'Pakai lokasi saya saat ini'}
            </button>
            <div className="admin-map-radius-chip">Radius aktif: {radiusMeters} m</div>
          </div>
        </div>

        {currentLocationError ? (
          <div className="status-banner warning" role="status">
            {currentLocationError}
          </div>
        ) : null}

        <div className="admin-map-layout">
          <div className="admin-map-canvas">
            <MapContainer {...mapOptions} style={{ height: '100%', width: '100%' }}>
              <TileLayer {...tileLayerProps} />
              <AdminMapViewportSync latitude={latitude} longitude={longitude} />
              <AdminMapPickerEvents
                latitude={latitude}
                longitude={longitude}
                onPick={(value) => {
                  setLatitude(clampLatitude(value.latitude));
                  setLongitude(clampLongitude(value.longitude));
                }}
              />
              <Circle {...circleProps} />
            </MapContainer>
          </div>

          <div className="admin-map-sidebar">
            <div className="admin-map-sidebar-card stack">
              <div>
                <strong>Titik terpilih</strong>
                <p>Kamu bisa klik peta, geser basemap, lalu simpan ke form radius utama.</p>
              </div>

              <div className="admin-user-subsection-grid">
                <label className="field">
                  <span>Latitude</span>
                  <input
                    value={latitude}
                    onChange={(event) => setLatitude(clampLatitude(Number.parseFloat(event.target.value) || defaultMapLatitude))}
                  />
                </label>
                <label className="field">
                  <span>Longitude</span>
                  <input
                    value={longitude}
                    onChange={(event) => setLongitude(clampLongitude(Number.parseFloat(event.target.value) || defaultMapLongitude))}
                  />
                </label>
                <label className="field field-span-full">
                  <span>Nama preset favorit</span>
                  <input
                    value={presetLabel}
                    onChange={(event) => setPresetLabel(event.target.value)}
                    placeholder="Contoh: Kantor Utama BWS"
                  />
                </label>
                <label className="field field-span-full">
                  <span>Label lokasi kerja</span>
                  <input
                    value={workLocation}
                    onChange={(event) => setWorkLocation(event.target.value)}
                    placeholder="Contoh: Proyek Bendung A"
                  />
                </label>
                <label className="field field-span-full">
                  <span>Radius kerja (meter)</span>
                  <input
                    type="range"
                    min={minWorkRadiusMeters}
                    max={maxWorkRadiusMeters}
                    step={25}
                    value={radiusMeters}
                    onChange={(event) => setRadiusMeters(normalizeMapRadius(Number.parseInt(event.target.value, 10)))}
                  />
                </label>
              </div>

              <div className="admin-map-sidebar-actions">
                <button
                  className="primary-button"
                  type="button"
                  onClick={() => {
                    props.onApply({
                      latitude,
                      longitude,
                      radiusMeters,
                      presetName: presetLabel.trim(),
                      workLocation: workLocation.trim(),
                    });
                  }}
                >
                  Gunakan titik ini
                </button>
              </div>
            </div>

            <div className="admin-map-sidebar-card stack">
              <div>
                <strong>Favorit database</strong>
                <p>Preset favorit admin yang sudah tersimpan di database bisa diterapkan langsung ke peta.</p>
              </div>

              {props.presets.length === 0 ? (
                <div className="status-banner neutral" role="status">
                  Belum ada preset favorit database.
                </div>
              ) : (
                <div className="admin-map-preset-list">
                  {props.presets.map((preset) => (
                    <button
                      key={preset.preset_name}
                      className="admin-map-preset-button"
                      type="button"
                      onClick={() => {
                        setLatitude(clampLatitude(preset.work_lat));
                        setLongitude(clampLongitude(preset.work_lng));
                        setRadiusMeters(normalizeMapRadius(preset.work_radius_meters));
                        setPresetLabel(preset.preset_name);
                        setWorkLocation(preset.work_location);
                      }}
                    >
                      <strong>{preset.preset_name}</strong>
                      <small>
                        {preset.work_location || 'Lokasi tanpa nama'} • {preset.work_lat}, {preset.work_lng} • {preset.work_radius_meters} m
                      </small>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function getUserLabel(user: AppUserRecord) {
  return `${user.username} • ${user.full_name || '-'} • ${user.role}`;
}

function formatCoordinate(value: number | null) {
  return value === null ? 'Belum diatur' : value.toString();
}

export function AdminUserManagementPanel(props: AdminUserManagementPanelProps) {
  const [users, setUsers] = useState<AppUserRecord[]>([]);
  const [userSearchQuery, setUserSearchQuery] = useState('');
  const [selectedUsername, setSelectedUsername] = useState('');
  const [createForm, setCreateForm] = useState<CreateFormState>(defaultCreateForm);
  const [editNikNip, setEditNikNip] = useState('');
  const [editJabatan, setEditJabatan] = useState('');
  const [editWorkLocation, setEditWorkLocation] = useState('');
  const [radiusLat, setRadiusLat] = useState('');
  const [radiusLng, setRadiusLng] = useState('');
  const [radiusMeters, setRadiusMeters] = useState('200');
  const [presetName, setPresetName] = useState('');
  const [locationPresets, setLocationPresets] = useState<AdminLocationRadiusPresetRecord[]>([]);
  const [selectedUsernames, setSelectedUsernames] = useState<string[]>([]);
  const [userWorkLocations, setUserWorkLocations] = useState<AdminUserWorkLocationRecord[]>([]);
  const [workLocationName, setWorkLocationName] = useState('');
  const [setLocationAsPrimary, setSetLocationAsPrimary] = useState(true);
  const [isMapPickerOpen, setIsMapPickerOpen] = useState(false);
  const [faceSettings, setFaceSettings] = useState<FaceValidationSettings>(
    normalizeFaceValidationSettings(),
  );
  const [minimumConfidencePercentInput, setMinimumConfidencePercentInput] = useState(
    String(normalizeFaceValidationSettings().minimumConfidencePercent),
  );
  const [newPassword, setNewPassword] = useState('');
  const [isBusy, setIsBusy] = useState(false);
  const [isFaceSettingsBusy, setIsFaceSettingsBusy] = useState(false);
  const [statusMessage, setStatusMessage] = useState<{ tone: 'success' | 'warning' | 'error'; text: string } | null>(null);

  const clientDependencies = useMemo(
    () => ({ config: props.runtimeConfig, session: props.session }),
    [props.runtimeConfig, props.session],
  );

  const selectedUser = users.find((user) => user.username === selectedUsername) ?? null;

  useEffect(() => {
    if (props.session.session.role !== 'admin') {
      return;
    }

    let cancelled = false;

    void (async () => {
      setIsBusy(true);
      try {
        const [nextUsers, nextPresets] = await Promise.all([
          listAdminUsers(clientDependencies),
          listAdminLocationRadiusPresets(clientDependencies),
        ]);
        if (cancelled) {
          return;
        }

        setUsers(nextUsers);
        setLocationPresets(nextPresets);
        setSelectedUsername((current) => current || nextUsers[0]?.username || '');
      } catch (error) {
        if (!cancelled) {
          setStatusMessage({
            tone: 'error',
            text: error instanceof Error ? error.message : 'Gagal memuat daftar user admin.',
          });
        }
      } finally {
        if (!cancelled) {
          setIsBusy(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [clientDependencies, props.session.session.role]);

  const filteredUsers = useMemo(() => {
    const query = userSearchQuery.trim().toLowerCase();
    if (!query) return users;
    return users.filter((u) =>
      (u.full_name?.toLowerCase().includes(query)) ||
      (u.nik_nip?.toLowerCase().includes(query)) ||
      (u.username?.toLowerCase().includes(query)) ||
      (u.jabatan?.toLowerCase().includes(query)) ||
      (u.work_location?.toLowerCase().includes(query))
    );
  }, [users, userSearchQuery]);

  useEffect(() => {
    if (!selectedUser) {
      setEditNikNip('');
      setEditJabatan('');
      setEditWorkLocation('');
      setRadiusLat('');
      setRadiusLng('');
      setRadiusMeters('200');
      setNewPassword('');
      return;
    }

    setEditNikNip(selectedUser.nik_nip);
    setEditJabatan(selectedUser.jabatan);
    setEditWorkLocation(selectedUser.work_location);
    setRadiusLat(selectedUser.work_lat?.toString() ?? '');
    setRadiusLng(selectedUser.work_lng?.toString() ?? '');
    setRadiusMeters(selectedUser.work_radius_meters.toString());
    setWorkLocationName(selectedUser.work_location || 'Lokasi utama');
    setSetLocationAsPrimary(true);
    setNewPassword(selectedUser.username);
  }, [selectedUser]);

  useEffect(() => {
    if (!selectedUser) {
      setUserWorkLocations([]);
      return;
    }

    let cancelled = false;

    void (async () => {
      try {
        const nextLocations = await listAdminUserWorkLocations(clientDependencies, {
          p_target_username: selectedUser.username,
        });
        if (!cancelled) {
          setUserWorkLocations(nextLocations);
        }
      } catch (error) {
        if (!cancelled) {
          setUserWorkLocations([]);
          setStatusMessage({
            tone: 'warning',
            text: error instanceof Error ? error.message : 'Gagal memuat daftar multi-lokasi user.',
          });
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [clientDependencies, selectedUser]);

  useEffect(() => {
    if (props.session.session.role !== 'admin') {
      return;
    }

    let cancelled = false;

    void (async () => {
      setIsFaceSettingsBusy(true);
      try {
        const nextSettings = await fetchFaceValidationSettings({
          config: props.runtimeConfig,
        });

        if (cancelled) {
          return;
        }

        setFaceSettings(nextSettings);
        setMinimumConfidencePercentInput(String(nextSettings.minimumConfidencePercent));
      } catch (error) {
        if (!cancelled) {
          setStatusMessage({
            tone: 'warning',
            text:
              error instanceof Error
                ? `Pengaturan validasi selfie memakai fallback lokal: ${error.message}`
                : 'Pengaturan validasi selfie memakai fallback lokal.',
          });
        }
      } finally {
        if (!cancelled) {
          setIsFaceSettingsBusy(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [props.runtimeConfig, props.session.session.role]);

  async function refreshUsers(nextSelectedUsername?: string) {
    const nextUsers = await listAdminUsers(clientDependencies);
    setUsers(nextUsers);
    setSelectedUsername(nextSelectedUsername ?? nextUsers[0]?.username ?? '');
  }

  async function refreshLocationPresets() {
    const nextPresets = await listAdminLocationRadiusPresets(clientDependencies);
    setLocationPresets(nextPresets);
  }

  async function refreshSelectedUserWorkLocations(targetUsername?: string) {
    const username = targetUsername ?? selectedUser?.username;
    if (!username) {
      setUserWorkLocations([]);
      return;
    }

    const nextLocations = await listAdminUserWorkLocations(clientDependencies, {
      p_target_username: username,
    });
    setUserWorkLocations(nextLocations);
  }

  function openMapPicker() {
    setIsMapPickerOpen(true);
  }

  function applyMapPickerResult(value: {
    latitude: number;
    longitude: number;
    radiusMeters: number;
    presetName: string;
    workLocation: string;
  }) {
    setRadiusLat(String(value.latitude));
    setRadiusLng(String(value.longitude));
    setRadiusMeters(String(value.radiusMeters));
    if (value.presetName) {
      setPresetName(value.presetName);
    }
    if (value.workLocation) {
      setWorkLocationName(value.workLocation);
      setEditWorkLocation(value.workLocation);
    }
    setIsMapPickerOpen(false);
    setStatusMessage({
      tone: 'success',
      text: 'Titik dari peta berhasil diterapkan ke form radius.',
    });
  }

  function toggleSelectedUsername(username: string) {
    setSelectedUsernames((current) =>
      current.includes(username) ? current.filter((item) => item !== username) : [...current, username],
    );
  }

  if (props.session.session.role !== 'admin') {
    return (
      <section className="card admin-user-panel" aria-live="polite">
        <p className="eyebrow">Modul admin diblokir</p>
        <h2>Manajemen user hanya untuk admin</h2>
        <div className="status-banner warning" role="status">
          Role non-admin akan tetap diarahkan ke dashboard pegawai oleh guard yang sudah ada.
        </div>
      </section>
    );
  }

  return (
    <section className="card admin-user-panel" aria-live="polite" data-testid="admin-user-management-panel">
      <AdminMapPickerDialog
        open={isMapPickerOpen}
        initialLat={normalizeOptionalCoordinate(radiusLat) ?? selectedUser?.work_lat ?? defaultMapLatitude}
        initialLng={normalizeOptionalCoordinate(radiusLng) ?? selectedUser?.work_lng ?? defaultMapLongitude}
        initialRadius={Number.parseInt(radiusMeters.trim(), 10) || selectedUser?.work_radius_meters || 200}
        presets={locationPresets}
        onClose={() => setIsMapPickerOpen(false)}
        onApply={applyMapPickerResult}
      />

      <div className="dashboard-placeholder-header">
        <div>
          <p className="eyebrow">Modul admin aktif</p>
          <h2>Kelola user dan pengaturan radius kerja</h2>
          <p className="subtitle">
            Flow web ini mengikuti RPC admin yang sudah ada: list, create, edit data, update radius/lokasi, reset password, dan hapus user.
          </p>
        </div>
        <span className={`dashboard-state-badge ${isBusy ? 'warning' : 'success'}`}>
          {isBusy ? 'Memproses…' : userSearchQuery ? `${filteredUsers.length} / ${users.length} user` : `${users.length} user`}
        </span>
      </div>

      {statusMessage ? (
        <div className={`status-banner ${statusMessage.tone}`} role="status">
          {statusMessage.text}
        </div>
      ) : null}

      <section className="admin-user-section stack">
        <div className="admin-user-section-header">
          <div>
            <h3>Pengaturan validasi selfie</h3>
            <p>Berlaku global untuk web dan aplikasi Android tanpa mengubah flow absensi lain.</p>
          </div>
          <span className={`dashboard-state-badge ${isFaceSettingsBusy ? 'warning' : 'neutral'}`}>
            {isFaceSettingsBusy ? 'Memuat…' : `${faceSettings.minimumConfidencePercent}%`}
          </span>
        </div>

        <div className="admin-user-form-grid">
          <label className="field">
            <span>Minimal confidence wajah (%)</span>
            <input
              value={minimumConfidencePercentInput}
              onChange={(event) => setMinimumConfidencePercentInput(event.target.value)}
              inputMode="numeric"
              placeholder="60"
            />
          </label>
        </div>

        <p className="subtitle">
          Semakin tinggi nilainya, selfie akan makin ketat. Sistem tetap memakai fallback aman bila setting server belum bisa dibaca.
        </p>

        <div className="button-row">
          <button
            className="primary-button"
            type="button"
            disabled={isBusy || isFaceSettingsBusy}
            onClick={() => {
              void (async () => {
                const parsedValue = Number.parseInt(minimumConfidencePercentInput.trim(), 10);
                const normalized = normalizeFaceValidationSettings({ minimumConfidencePercent: parsedValue });

                if (!Number.isFinite(parsedValue) || parsedValue < 1 || parsedValue > 100) {
                  setStatusMessage({
                    tone: 'warning',
                    text: 'Minimal confidence wajah harus diisi dengan angka 1 - 100.',
                  });
                  return;
                }

                setIsFaceSettingsBusy(true);
                setStatusMessage(null);

                try {
                  const saved = await updateFaceValidationSettings(clientDependencies, normalized.minimumConfidencePercent);
                  setFaceSettings(saved);
                  setMinimumConfidencePercentInput(String(saved.minimumConfidencePercent));
                  setStatusMessage({
                    tone: 'success',
                    text: `Minimal confidence wajah berhasil disimpan ke ${saved.minimumConfidencePercent}% untuk web dan Android.`,
                  });
                } catch (error) {
                  setStatusMessage({
                    tone: 'error',
                    text: error instanceof Error ? error.message : 'Gagal menyimpan pengaturan validasi selfie.',
                  });
                } finally {
                  setIsFaceSettingsBusy(false);
                }
              })();
            }}
          >
            Simpan validasi selfie
          </button>
        </div>
      </section>

      <div className="admin-user-layout">
        <section className="admin-user-section stack">
          <div className="admin-user-section-header">
            <div>
              <h3>Tambah user baru</h3>
              <p>Field dijaga tetap sesuai shape bisnis yang sudah ada.</p>
            </div>
          </div>

          <div className="admin-user-form-grid">
            <label className="field">
              <span>Username</span>
              <input
                value={createForm.username}
                onChange={(event) => setCreateForm((current) => ({ ...current, username: event.target.value }))}
                placeholder="1234567890"
              />
            </label>

            <label className="field">
              <span>Password</span>
              <input
                type="password"
                value={createForm.password}
                onChange={(event) => setCreateForm((current) => ({ ...current, password: event.target.value }))}
                placeholder="Minimal 4 karakter"
              />
            </label>

            <label className="field">
              <span>Nama lengkap</span>
              <input
                value={createForm.fullName}
                onChange={(event) => setCreateForm((current) => ({ ...current, fullName: event.target.value }))}
                placeholder="Nama pegawai"
              />
            </label>

            <label className="field">
              <span>NIK/NIP</span>
              <input
                value={createForm.nikNip}
                onChange={(event) => setCreateForm((current) => ({ ...current, nikNip: event.target.value }))}
                placeholder="Nomor identitas"
              />
            </label>

            <label className="field">
              <span>Role</span>
              <select
                value={createForm.role}
                onChange={(event) => setCreateForm((current) => ({ ...current, role: event.target.value as UserRole }))}
              >
                <option value="user">user</option>
                <option value="admin">admin</option>
              </select>
            </label>

            <label className="field">
              <span>Jabatan / tipe pegawai</span>
              <input
                value={createForm.jabatan}
                onChange={(event) => setCreateForm((current) => ({ ...current, jabatan: event.target.value }))}
                placeholder="Operator / Admin"
              />
            </label>

            <label className="field field-span-full">
              <span>Lokasi kerja</span>
              <input
                value={createForm.workLocation}
                onChange={(event) => setCreateForm((current) => ({ ...current, workLocation: event.target.value }))}
                placeholder="Embung / kantor"
              />
            </label>

            <label className="field">
              <span>Latitude kerja (opsional)</span>
              <input
                value={createForm.workLat}
                onChange={(event) => setCreateForm((current) => ({ ...current, workLat: event.target.value }))}
                placeholder="3.12345"
              />
            </label>

            <label className="field">
              <span>Longitude kerja (opsional)</span>
              <input
                value={createForm.workLng}
                onChange={(event) => setCreateForm((current) => ({ ...current, workLng: event.target.value }))}
                placeholder="117.12345"
              />
            </label>

            <label className="field">
              <span>Radius kerja (meter)</span>
              <input
                value={createForm.workRadiusMeters}
                onChange={(event) => setCreateForm((current) => ({ ...current, workRadiusMeters: event.target.value }))}
                placeholder="200"
              />
            </label>
          </div>

          <div className="button-row">
            <button
              className="primary-button"
              type="button"
              disabled={isBusy}
              onClick={() => {
                void (async () => {
                  const radius = Number.parseInt(createForm.workRadiusMeters.trim(), 10);
                  if (!createForm.username.trim() || !createForm.password.trim() || !isValidWorkRadius(radius)) {
                    setStatusMessage({
                      tone: 'warning',
                      text: `Username, password, dan radius wajib valid (${minWorkRadiusMeters} - ${maxWorkRadiusMeters} meter).`,
                    });
                    return;
                  }

                  setIsBusy(true);
                  setStatusMessage(null);

                  try {
                    const created = await createAdminUser(clientDependencies, {
                      p_username: createForm.username,
                      p_password: createForm.password,
                      p_full_name: createForm.fullName,
                      p_nik_nip: createForm.nikNip,
                      p_role: createForm.role,
                      p_work_lat: normalizeOptionalCoordinate(createForm.workLat),
                      p_work_lng: normalizeOptionalCoordinate(createForm.workLng),
                      p_work_radius_meters: radius,
                      p_employee_type: createForm.jabatan,
                      p_work_location: createForm.workLocation,
                    });

                    setCreateForm(defaultCreateForm);
                    await refreshUsers(created.username);
                    setStatusMessage({ tone: 'success', text: `User ${created.username} berhasil ditambahkan.` });
                  } catch (error) {
                    setStatusMessage({
                      tone: 'error',
                      text: error instanceof Error ? error.message : 'Gagal menambahkan user.',
                    });
                  } finally {
                    setIsBusy(false);
                  }
                })();
              }}
            >
              Simpan user baru
            </button>
          </div>
        </section>

        <section className="admin-user-section stack">
          <div className="admin-user-section-header">
            <div>
              <h3>Daftar dan aksi user</h3>
              <p>Pilih satu user untuk edit detail, atau centang beberapa user untuk batch assign lokasi kerja.</p>
            </div>
            <div className="admin-user-batch-summary">
              <strong>{selectedUsernames.length}</strong>
              <span>user dipilih untuk batch</span>
            </div>
          </div>

          <label className="field">
            <span>User terpilih</span>
            <select value={selectedUsername} onChange={(event) => setSelectedUsername(event.target.value)}>
              {filteredUsers.length === 0 ? <option value="">Belum ada data user</option> : null}
              {filteredUsers.map((user) => (
                <option key={user.username} value={user.username}>
                  {getUserLabel(user)}
                </option>
              ))}
            </select>
          </label>

          {selectedUser ? (
            <>
              <dl className="summary-grid" aria-label="Ringkasan user terpilih">
                <div>
                  <dt>Nama lengkap</dt>
                  <dd>{selectedUser.full_name || '-'}</dd>
                </div>
                <div>
                  <dt>Status akun</dt>
                  <dd>{selectedUser.is_active ? 'Aktif' : 'Nonaktif'}</dd>
                </div>
                <div>
                  <dt>Latitude</dt>
                  <dd>{formatCoordinate(selectedUser.work_lat)}</dd>
                </div>
                <div>
                  <dt>Longitude</dt>
                  <dd>{formatCoordinate(selectedUser.work_lng)}</dd>
                </div>
              </dl>

              <div className="dashboard-search-bar" style={{ margin: '16px 0 8px' }}>
                <span className="dashboard-search-icon">🔍</span>
                <input
                  className="dashboard-search-input"
                  type="text"
                  placeholder="Cari Nama / NIK / Username / Jabatan / Lokasi..."
                  value={userSearchQuery}
                  onChange={(e) => setUserSearchQuery(e.target.value)}
                  aria-label="Pencarian pengguna"
                />
                {userSearchQuery ? (
                  <button className="dashboard-search-clear" type="button" onClick={() => setUserSearchQuery('')} aria-label="Hapus pencarian">✕</button>
                ) : null}
              </div>
              <div className="admin-user-card-list" aria-label="Daftar user admin">
                {filteredUsers.map((user) => (
                  <article
                    className={`admin-user-record${user.username === selectedUser.username ? ' is-selected' : ''}`}
                    key={user.username}
                  >
                    <label className="admin-user-record-check">
                      <input
                        type="checkbox"
                        checked={selectedUsernames.includes(user.username)}
                        onChange={() => toggleSelectedUsername(user.username)}
                      />
                      <span>Pilih batch</span>
                    </label>
                    <div className="admin-user-record-copy">
                      <strong>{user.full_name || user.username}</strong>
                      <p>
                        {user.username} • {user.role} • {user.jabatan || 'Tanpa jabatan'}
                      </p>
                      <small>
                        {user.work_location || 'Lokasi belum diisi'} • radius {user.work_radius_meters} m
                      </small>
                    </div>
                    <div className="button-row">
                      <button className="secondary-button" type="button" onClick={() => setSelectedUsername(user.username)}>
                        Pilih
                      </button>
                      {props.onNavigate ? (
                        <button
                          className="primary-button"
                          type="button"
                          onClick={() => props.onNavigate?.(`${appRoutes.adminUserDetail}?username=${encodeURIComponent(user.username)}`)}
                        >
                          Lihat Detail
                        </button>
                      ) : null}
                    </div>
                  </article>
                ))}
              </div>

              <div className="admin-user-edit-grid">
                <section className="admin-user-subsection admin-user-subsection-business stack">
                  <div>
                    <h3>Edit data bisnis</h3>
                    <p>Rapikan identitas inti user di satu panel yang lebih lega agar cepat dipakai dari desktop maupun layar ponsel.</p>
                  </div>
                  <div className="admin-user-subsection-grid">
                    <label className="field">
                      <span>NIK/NIP</span>
                      <input value={editNikNip} onChange={(event) => setEditNikNip(event.target.value)} />
                    </label>
                    <label className="field">
                      <span>Jabatan / tipe pegawai</span>
                      <input value={editJabatan} onChange={(event) => setEditJabatan(event.target.value)} />
                    </label>
                    <label className="field field-span-full">
                      <span>Lokasi kerja</span>
                      <input value={editWorkLocation} onChange={(event) => setEditWorkLocation(event.target.value)} />
                    </label>
                  </div>
                  <div className="admin-user-subsection-actions">
                    <button
                      className="primary-button"
                      type="button"
                      disabled={isBusy}
                      onClick={() => {
                        void (async () => {
                          setIsBusy(true);
                          setStatusMessage(null);
                          try {
                            await editAdminUserData(clientDependencies, {
                              p_target_username: selectedUser.username,
                              p_new_nik_nip: editNikNip,
                              p_new_jabatan: editJabatan,
                              p_new_work_location: editWorkLocation,
                            });
                            await refreshUsers(selectedUser.username);
                            setStatusMessage({ tone: 'success', text: `Data user ${selectedUser.username} berhasil diubah.` });
                          } catch (error) {
                            setStatusMessage({
                              tone: 'error',
                              text: error instanceof Error ? error.message : 'Gagal mengubah data user.',
                            });
                          } finally {
                            setIsBusy(false);
                          }
                        })();
                      }}
                    >
                      Simpan perubahan data
                    </button>
                  </div>
                </section>

                <section className="admin-user-subsection admin-user-subsection-radius stack">
                  <div>
                    <h3>Atur lokasi dan radius</h3>
                    <p>Kelola lokasi utama, multi-lokasi tambahan, preset favorit, dan batch assign dalam satu panel yang lebih lega untuk desktop maupun mobile.</p>
                  </div>
                  <div className="admin-user-subsection-grid admin-user-subsection-grid-wide">
                    <div className="field field-span-full">
                      <span>Pilih titik visual</span>
                      <div className="admin-map-launcher-row">
                        <button className="secondary-button" type="button" disabled={isBusy} onClick={openMapPicker}>
                          Pilih dari peta
                        </button>
                        <small>
                          Gunakan 3 basemap seperti Android: Google CN Satellite, ArcGIS World Imagery, dan OpenStreetMap.
                        </small>
                      </div>
                    </div>
                    <label className="field field-span-full">
                      <span>Nama lokasi kerja</span>
                      <input
                        value={workLocationName}
                        onChange={(event) => setWorkLocationName(event.target.value)}
                        placeholder="Contoh: Proyek Bendung A"
                      />
                    </label>
                    <label className="field field-span-full">
                      <span>Nama preset favorit</span>
                      <input
                        value={presetName}
                        onChange={(event) => setPresetName(event.target.value)}
                        placeholder="Contoh: Kantor Utama BWS"
                      />
                    </label>
                    <label className="field">
                      <span>Latitude</span>
                      <input value={radiusLat} onChange={(event) => setRadiusLat(event.target.value)} />
                    </label>
                    <label className="field">
                      <span>Longitude</span>
                      <input value={radiusLng} onChange={(event) => setRadiusLng(event.target.value)} />
                    </label>
                    <label className="field">
                      <span>Radius kerja (meter)</span>
                      <input value={radiusMeters} onChange={(event) => setRadiusMeters(event.target.value)} />
                    </label>
                    <label className="field field-checkbox field-span-full">
                      <input
                        type="checkbox"
                        checked={setLocationAsPrimary}
                        onChange={(event) => setSetLocationAsPrimary(event.target.checked)}
                      />
                      <span>Jadikan lokasi ini sebagai primary fallback user</span>
                    </label>
                  </div>
                  <div className="field field-span-full">
                    <span>Multi-lokasi user terpilih</span>
                    {userWorkLocations.length === 0 ? (
                      <div className="status-banner neutral" role="status">
                        User ini belum punya lokasi kerja tambahan. Sistem masih memakai lokasi primary lama.
                      </div>
                    ) : (
                      <div className="admin-location-preset-list">
                        {userWorkLocations.map((location) => (
                          <article
                            className="admin-location-preset-item"
                            key={`${location.username}-${location.location_name}`}
                          >
                            <div className="admin-location-preset-copy">
                              <strong>{location.location_name}</strong>
                              <small>
                                {location.work_location || 'Lokasi tanpa nama'} • {location.work_lat}, {location.work_lng} • {location.work_radius_meters} m
                              </small>
                            </div>
                            <div className="button-row">
                              <button
                                className="secondary-button"
                                type="button"
                                disabled={isBusy}
                                onClick={() => {
                                  setWorkLocationName(location.location_name);
                                  setEditWorkLocation(location.work_location);
                                  setRadiusLat(String(location.work_lat));
                                  setRadiusLng(String(location.work_lng));
                                  setRadiusMeters(String(location.work_radius_meters));
                                  setSetLocationAsPrimary(false);
                                  setStatusMessage({
                                    tone: 'success',
                                    text: `Lokasi ${location.location_name} diterapkan ke form.`,
                                  });
                                }}
                              >
                                Pakai
                              </button>
                              <button
                                className="danger-button"
                                type="button"
                                disabled={isBusy}
                                onClick={() => {
                                  void (async () => {
                                    setIsBusy(true);
                                    setStatusMessage(null);
                                    try {
                                      const nextLocations = await deleteAdminUserWorkLocation(clientDependencies, {
                                        p_target_username: selectedUser.username,
                                        p_location_name: location.location_name,
                                      });
                                      setUserWorkLocations(nextLocations);
                                      await refreshUsers(selectedUser.username);
                                      setStatusMessage({
                                        tone: 'success',
                                        text: `Lokasi ${location.location_name} berhasil dihapus dari user ${selectedUser.username}.`,
                                      });
                                    } catch (error) {
                                      setStatusMessage({
                                        tone: 'error',
                                        text: error instanceof Error ? error.message : 'Gagal menghapus lokasi kerja user.',
                                      });
                                    } finally {
                                      setIsBusy(false);
                                    }
                                  })();
                                }}
                              >
                                Hapus
                              </button>
                            </div>
                          </article>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="field field-span-full">
                    <span>Preset favorit tersimpan</span>
                    {locationPresets.length === 0 ? (
                      <div className="status-banner neutral" role="status">
                        Belum ada preset lokasi/radius favorit yang tersimpan.
                      </div>
                    ) : (
                      <div className="admin-location-preset-list">
                        {locationPresets.map((preset) => (
                          <article className="admin-location-preset-item" key={preset.preset_name}>
                            <div className="admin-location-preset-copy">
                              <strong>{preset.preset_name}</strong>
                              <small>
                                {preset.work_location || 'Lokasi tanpa nama'} • {preset.work_lat}, {preset.work_lng} • {preset.work_radius_meters} m
                              </small>
                            </div>
                            <div className="button-row">
                              <button
                                className="secondary-button"
                                type="button"
                                disabled={isBusy}
                                onClick={() => {
                                  setPresetName(preset.preset_name);
                                  setWorkLocationName(preset.preset_name);
                                  setEditWorkLocation(preset.work_location);
                                  setRadiusLat(String(preset.work_lat));
                                  setRadiusLng(String(preset.work_lng));
                                  setRadiusMeters(String(preset.work_radius_meters));
                                  setStatusMessage({
                                    tone: 'success',
                                    text: `Preset favorit ${preset.preset_name} diterapkan ke form.`,
                                  });
                                }}
                              >
                                Pakai preset
                              </button>
                              <button
                                className="danger-button"
                                type="button"
                                disabled={isBusy}
                                onClick={() => {
                                  void (async () => {
                                    setIsBusy(true);
                                    setStatusMessage(null);
                                    try {
                                      const nextPresets = await deleteAdminLocationRadiusPreset(clientDependencies, {
                                        p_preset_name: preset.preset_name,
                                      });
                                      setLocationPresets(nextPresets);
                                      if (presetName.trim() === preset.preset_name) {
                                        setPresetName('');
                                      }
                                      setStatusMessage({
                                        tone: 'success',
                                        text: `Preset favorit ${preset.preset_name} berhasil dihapus.`,
                                      });
                                    } catch (error) {
                                      setStatusMessage({
                                        tone: 'error',
                                        text: error instanceof Error ? error.message : 'Gagal menghapus preset favorit.',
                                      });
                                    } finally {
                                      setIsBusy(false);
                                    }
                                  })();
                                }}
                              >
                                Hapus
                              </button>
                            </div>
                          </article>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="button-row admin-user-subsection-actions-wrap">
                    <button
                      className="secondary-button"
                      type="button"
                      disabled={isBusy}
                      onClick={() => {
                        void (async () => {
                          const lat = normalizeOptionalCoordinate(radiusLat);
                          const lng = normalizeOptionalCoordinate(radiusLng);
                          const radius = Number.parseInt(radiusMeters.trim(), 10);
                          const trimmedLocationName = workLocationName.trim();

                          if (!trimmedLocationName || lat === null || lng === null || !isValidWorkRadius(radius)) {
                            setStatusMessage({
                              tone: 'warning',
                              text: `Nama lokasi, latitude, longitude, dan radius wajib valid (${minWorkRadiusMeters} - ${maxWorkRadiusMeters} meter).`,
                            });
                            return;
                          }

                          setIsBusy(true);
                          setStatusMessage(null);
                          try {
                            const nextLocations = await upsertAdminUserWorkLocation(clientDependencies, {
                              p_target_username: selectedUser.username,
                              p_location_name: trimmedLocationName,
                              p_work_lat: lat,
                              p_work_lng: lng,
                              p_work_radius_meters: radius,
                              p_is_active: true,
                              p_set_as_primary: setLocationAsPrimary,
                            });
                            setUserWorkLocations(nextLocations);
                            await refreshUsers(selectedUser.username);
                            setStatusMessage({
                              tone: 'success',
                              text: `Lokasi kerja ${trimmedLocationName} berhasil disimpan untuk ${selectedUser.username}.`,
                            });
                          } catch (error) {
                            setStatusMessage({
                              tone: 'error',
                              text: error instanceof Error ? error.message : 'Gagal menyimpan multi-lokasi user.',
                            });
                          } finally {
                            setIsBusy(false);
                          }
                        })();
                      }}
                    >
                      Simpan lokasi tambahan user
                    </button>
                    <button
                      className="secondary-button"
                      type="button"
                      disabled={isBusy}
                      onClick={() => {
                        void (async () => {
                          const lat = normalizeOptionalCoordinate(radiusLat);
                          const lng = normalizeOptionalCoordinate(radiusLng);
                          const radius = Number.parseInt(radiusMeters.trim(), 10);
                          const trimmedPresetName = presetName.trim();

                          if (!trimmedPresetName || lat === null || lng === null || !isValidWorkRadius(radius)) {
                            setStatusMessage({
                              tone: 'warning',
                              text: `Nama preset, latitude, longitude, dan radius wajib valid (${minWorkRadiusMeters} - ${maxWorkRadiusMeters} meter).`,
                            });
                            return;
                          }

                          setIsBusy(true);
                          setStatusMessage(null);
                          try {
                            const nextPresets = await upsertAdminLocationRadiusPreset(clientDependencies, {
                              p_preset_name: trimmedPresetName,
                              p_work_location: editWorkLocation.trim(),
                              p_work_lat: lat,
                              p_work_lng: lng,
                              p_work_radius_meters: radius,
                            });
                            setLocationPresets(nextPresets);
                            setPresetName(trimmedPresetName);
                            setStatusMessage({
                              tone: 'success',
                              text: `Preset favorit ${trimmedPresetName} berhasil disimpan ke database.`,
                            });
                          } catch (error) {
                            setStatusMessage({
                              tone: 'error',
                              text: error instanceof Error ? error.message : 'Gagal menyimpan preset favorit.',
                            });
                          } finally {
                            setIsBusy(false);
                          }
                        })();
                      }}
                    >
                      Simpan preset favorit
                    </button>
                    <button
                      className="secondary-button"
                      type="button"
                      disabled={isBusy || selectedUsernames.length === 0}
                      onClick={() => {
                        void (async () => {
                          const lat = normalizeOptionalCoordinate(radiusLat);
                          const lng = normalizeOptionalCoordinate(radiusLng);
                          const radius = Number.parseInt(radiusMeters.trim(), 10);
                          const trimmedLocationName = workLocationName.trim() || presetName.trim();

                          if (!trimmedLocationName || lat === null || lng === null || !isValidWorkRadius(radius)) {
                            setStatusMessage({
                              tone: 'warning',
                              text: `Centang user batch lalu isi nama lokasi, latitude, longitude, dan radius yang valid.`,
                            });
                            return;
                          }

                          setIsBusy(true);
                          setStatusMessage(null);
                          try {
                            const results = await assignAdminUserWorkLocationBatch(clientDependencies, {
                              p_target_usernames: selectedUsernames,
                              p_location_name: trimmedLocationName,
                              p_work_lat: lat,
                              p_work_lng: lng,
                              p_work_radius_meters: radius,
                              p_is_active: true,
                              p_set_as_primary: setLocationAsPrimary,
                            });
                            const successCount = results.filter((item) => item.applied).length;
                            const failedUsers = results.filter((item) => !item.applied).map((item) => item.username);
                            await refreshUsers(selectedUser.username);
                            await refreshSelectedUserWorkLocations(selectedUser.username);
                            setSelectedUsernames(failedUsers);
                            setStatusMessage({
                              tone: failedUsers.length > 0 ? 'warning' : 'success',
                              text:
                                failedUsers.length > 0
                                  ? `Batch lokasi selesai: ${successCount} user berhasil, gagal untuk ${failedUsers.join(', ')}.`
                                  : `Batch lokasi berhasil diterapkan ke ${successCount} user.`,
                            });
                          } catch (error) {
                            setStatusMessage({
                              tone: 'error',
                              text: error instanceof Error ? error.message : 'Gagal menerapkan batch lokasi kerja.',
                            });
                          } finally {
                            setIsBusy(false);
                          }
                        })();
                      }}
                    >
                      Terapkan batch ke user dicentang
                    </button>
                  </div>
                  <div className="admin-user-subsection-actions">
                    <button
                      className="primary-button"
                      type="button"
                      disabled={isBusy}
                      onClick={() => {
                        void (async () => {
                          const lat = normalizeOptionalCoordinate(radiusLat);
                          const lng = normalizeOptionalCoordinate(radiusLng);
                          const radius = Number.parseInt(radiusMeters.trim(), 10);
                          if (lat === null || lng === null || !isValidWorkRadius(radius)) {
                            setStatusMessage({
                              tone: 'warning',
                              text: `Latitude, longitude, dan radius wajib valid (${minWorkRadiusMeters} - ${maxWorkRadiusMeters} meter).`,
                            });
                            return;
                          }

                          setIsBusy(true);
                          setStatusMessage(null);
                          try {
                            await updateAdminUserRadius(clientDependencies, {
                              p_target_username: selectedUser.username,
                              p_work_lat: lat,
                              p_work_lng: lng,
                              p_work_radius_meters: radius,
                            });
                            await refreshUsers(selectedUser.username);
                            await refreshLocationPresets();
                            await refreshSelectedUserWorkLocations(selectedUser.username);
                            setStatusMessage({ tone: 'success', text: 'Radius kerja utama berhasil diperbarui.' });
                          } catch (error) {
                            setStatusMessage({
                              tone: 'error',
                              text: error instanceof Error ? error.message : 'Gagal memperbarui radius kerja.',
                            });
                          } finally {
                            setIsBusy(false);
                          }
                        })();
                      }}
                    >
                      Simpan radius kerja utama
                    </button>
                  </div>
                </section>

                <section className="admin-user-subsection admin-user-subsection-password stack">
                  <div>
                    <h3>Reset password</h3>
                    <p>Panel ringkas untuk ganti password dengan cepat tanpa membuat blok kecil ini terlihat sempit di mobile.</p>
                  </div>
                  <label className="field">
                    <span>Password baru</span>
                    <input type="password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} />
                  </label>
                  <div className="button-row admin-user-subsection-actions-wrap">
                    <button
                      className="secondary-button"
                      type="button"
                      disabled={isBusy}
                      onClick={() => setNewPassword(selectedUser.username)}
                    >
                      Pakai username sebagai default
                    </button>
                    <button
                      className="primary-button"
                      type="button"
                      disabled={isBusy}
                      onClick={() => {
                        void (async () => {
                          if (newPassword.trim().length < 4) {
                            setStatusMessage({ tone: 'warning', text: 'Password baru minimal 4 karakter.' });
                            return;
                          }

                          setIsBusy(true);
                          setStatusMessage(null);
                          try {
                            await resetAdminUserPassword(clientDependencies, {
                              p_target_username: selectedUser.username,
                              p_new_password: newPassword,
                            });
                            await refreshUsers(selectedUser.username);
                            setStatusMessage({ tone: 'success', text: `Password user ${selectedUser.username} berhasil direset.` });
                          } catch (error) {
                            setStatusMessage({
                              tone: 'error',
                              text: error instanceof Error ? error.message : 'Gagal mereset password user.',
                            });
                          } finally {
                            setIsBusy(false);
                          }
                        })();
                      }}
                    >
                      Reset password
                    </button>
                  </div>
                </section>
              </div>

              <section className="admin-user-danger stack">
                <div>
                  <h3>Hapus user</h3>
                  <p>Penghapusan memakai RPC admin yang sama dan meminta konfirmasi browser dulu.</p>
                </div>
                <button
                  className="danger-button"
                  type="button"
                  disabled={isBusy}
                  onClick={() => {
                    if (!window.confirm(`Yakin ingin menghapus user "${selectedUser.username}"?`)) {
                      return;
                    }

                    void (async () => {
                      setIsBusy(true);
                      setStatusMessage(null);
                      try {
                        const nextSelection = users.find((user) => user.username !== selectedUser.username)?.username;
                        await deleteAdminUser(clientDependencies, { p_target_username: selectedUser.username });
                        await refreshUsers(nextSelection);
                        setStatusMessage({ tone: 'success', text: `User ${selectedUser.username} berhasil dihapus.` });
                      } catch (error) {
                        setStatusMessage({
                          tone: 'error',
                          text: error instanceof Error ? error.message : 'Gagal menghapus user.',
                        });
                      } finally {
                        setIsBusy(false);
                      }
                    })();
                  }}
                >
                  Hapus user terpilih
                </button>
              </section>
            </>
          ) : (
            <div className="status-banner warning" role="status">
              Belum ada user yang bisa dipilih dari hasil list admin.
            </div>
          )}
        </section>
      </div>
    </section>
  );
}
