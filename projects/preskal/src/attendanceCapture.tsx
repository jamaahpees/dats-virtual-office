import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react';
import type { AuthSessionSnapshot } from './auth';
import { parseAdminListUserWorkLocationsResponse, type AdminUserWorkLocationRecord } from './contracts';
import type { AttendanceType } from './contracts/attendance';
import { identityTypeValue } from './contracts/profile';
import type { RuntimeConfig } from './config/runtimeConfig';
import { analyzeFaceInFile } from './browserFaceDetector';
import { fetchFaceValidationSettings } from './faceValidationSettingsClient';
import type { FaceValidationResult } from './faceValidation';
import {
  defaultWebFaceConfidenceThresholdPercent,
  normalizeFaceValidationSettings,
  type FaceValidationSettings,
} from './faceValidationSettings';
import {
  buildAttendanceUploadRequest,
  submitAttendanceUpload,
  type AttendanceSubmitOutcome,
} from './attendanceFlow';
import type { AttendanceHistoryEntry } from './attendanceHistory';

type StatusTone = 'neutral' | 'success' | 'warning' | 'error';
type SubmitOutcomeKind = AttendanceSubmitOutcome['kind'];

export interface AttendanceCapturePanelProps {
  attendanceType: AttendanceType;
  session: AuthSessionSnapshot;
  runtimeConfig: RuntimeConfig;
  connectionState: 'online' | 'offline' | 'degraded';
  onAttendanceRecorded?: (entry: AttendanceHistoryEntry) => void;
  onCameraFullScreen?: (active: boolean) => void;
}

const attendanceLabels: Record<AttendanceType, string> = {
  masuk: 'Absen Masuk',
  pulang: 'Absen Pulang',
  monitoring: 'Absen Monitoring',
};

const attendanceTypeColors: Record<AttendanceType, string> = {
  masuk: '#15803d',
  pulang: '#1d4ed8',
  monitoring: '#0f766e',
};

const attendanceHints: Record<AttendanceType, string> = {
  masuk: 'Silakan ambil foto selfie Anda untuk mencatat kehadiran masuk.',
  pulang: 'Silakan ambil foto selfie Anda untuk mencatat kehadiran pulang.',
  monitoring:
    'Lakukan pengambilan foto monitoring sesuai jadwal yang ditentukan.',
};

const mobileCameraConstraintPresets: MediaStreamConstraints[] = [
  {
    video: {
      facingMode: 'user',
    },
    audio: false,
  },
  {
    video: {
      facingMode: { ideal: 'user' },
      width: { ideal: 960 },
      height: { ideal: 1280 },
    },
    audio: false,
  },
  {
    video: true,
    audio: false,
  },
];

async function attachStreamToVideoElement(video: HTMLVideoElement, stream: MediaStream) {
  if (video.srcObject !== stream) {
    video.srcObject = stream;
  }

  video.autoplay = true;
  video.muted = true;
  video.defaultMuted = true;
  video.playsInline = true;
  video.setAttribute('autoplay', 'true');
  video.setAttribute('muted', 'true');
  video.setAttribute('playsinline', 'true');
  video.setAttribute('webkit-playsinline', 'true');

  if (video.readyState < HTMLMediaElement.HAVE_METADATA) {
    await new Promise<void>((resolve) => {
      const handleLoadedMetadata = () => {
        video.removeEventListener('loadedmetadata', handleLoadedMetadata);
        resolve();
      };

      video.addEventListener('loadedmetadata', handleLoadedMetadata, { once: true });
    });
  }

  const playResult = video.play();
  if (playResult && typeof playResult.then === 'function') {
    await playResult;
  }
}

async function startMobileUserCamera() {
  let lastError: unknown = null;

  for (const constraints of mobileCameraConstraintPresets) {
    try {
      return await navigator.mediaDevices.getUserMedia(constraints);
    } catch (error) {
      lastError = error;
    }
  }

  throw lastError instanceof Error ? lastError : new Error('Kamera depan tidak dapat diaktifkan pada browser ini.');
}

const SELFIE_MAX_DIMENSION = 1280;
const VIDEO_DIMENSION_WAIT_MS = 2000;
const VIDEO_DIMENSION_POLL_MS = 80;

export function computeCappedCanvasSize(width: number, height: number, maxDimension = SELFIE_MAX_DIMENSION) {
  if (width <= 0 || height <= 0) {
    return { width: 0, height: 0 };
  }
  const scale = Math.min(1, maxDimension / Math.max(width, height));
  return {
    width: Math.round(width * scale),
    height: Math.round(height * scale),
  };
}

export function isHeicFile(file: File) {
  if (file.type === 'image/heic' || file.type === 'image/heif') {
    return true;
  }
  return /\.hei[cf]$/i.test(file.name);
}

async function waitForVideoDimensions(video: HTMLVideoElement): Promise<{ width: number; height: number }> {
  if (video.videoWidth > 0 && video.videoHeight > 0) {
    return { width: video.videoWidth, height: video.videoHeight };
  }

  await new Promise<void>((resolve) => {
    let settled = false;
    const cleanup = () => {
      if (settled) return;
      settled = true;
      video.removeEventListener('loadeddata', onLoaded);
      video.removeEventListener('canplay', onLoaded);
    };
    const onLoaded = () => {
      cleanup();
      resolve();
    };
    video.addEventListener('loadeddata', onLoaded, { once: true });
    video.addEventListener('canplay', onLoaded, { once: true });
    setTimeout(() => {
      cleanup();
      resolve();
    }, VIDEO_DIMENSION_WAIT_MS);
  });

  return { width: video.videoWidth, height: video.videoHeight };
}

async function loadHeicIntoCanvas(file: File): Promise<HTMLCanvasElement> {
  const bitmapCtor = (globalThis as { createImageBitmap?: (b: Blob) => Promise<ImageBitmap> }).createImageBitmap;
  if (typeof bitmapCtor === 'function') {
    try {
      const bitmap = await bitmapCtor(file);
      const canvas = document.createElement('canvas');
      canvas.width = bitmap.width;
      canvas.height = bitmap.height;
      const ctx = canvas.getContext('2d');
      if (ctx) {
        ctx.drawImage(bitmap, 0, 0);
      }
      bitmap.close();
      if (ctx) return canvas;
    } catch {
      // bitmap unavailable or decode failed; fall through to <img>
    }
  }

  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.decoding = 'async';
    await new Promise<void>((resolve, reject) => {
      image.onload = () => resolve();
      image.onerror = () => reject(new Error('HEIC decode gagal di browser ini.'));
      image.src = url;
    });
    const canvas = document.createElement('canvas');
    canvas.width = image.naturalWidth;
    canvas.height = image.naturalHeight;
    const ctx = canvas.getContext('2d');
    if (!ctx) throw new Error('Canvas 2D context unavailable');
    ctx.drawImage(image, 0, 0);
    return canvas;
  } finally {
    URL.revokeObjectURL(url);
  }
}

async function convertHeicFileToJpeg(file: File): Promise<File> {
  const canvas = await loadHeicIntoCanvas(file);
  const blob = await new Promise<Blob>((resolve, reject) => {
    canvas.toBlob(
      (b) => (b ? resolve(b) : reject(new Error('HEIC conversion toBlob gagal.'))),
      'image/jpeg',
      0.9,
    );
  });
  const newName = file.name.replace(/\.hei[cf]$/i, '.jpg');
  return new File([blob], newName, { type: 'image/jpeg' });
}

async function burnWatermarkOntoBlob(params: {
  sourceBlob: Blob;
  attendanceType: AttendanceType;
  profileName: string;
  identityNumber: string;
  jabatan: string;
  statusPegawai: string;
  workLocation: string;
  snvt: string;
  address: string;
  workRadiusMeters: number;
  clockText: string;
}): Promise<Blob> {
  const img = new Image();
  const url = URL.createObjectURL(params.sourceBlob);
  await new Promise<void>((resolve, reject) => {
    img.onload = () => resolve();
    img.onerror = () => reject(new Error('Failed to load captured image for watermark'));
    img.src = url;
  });
  URL.revokeObjectURL(url);

  const canvas = document.createElement('canvas');
  canvas.width = img.naturalWidth;
  canvas.height = img.naturalHeight;
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('Canvas 2D context unavailable');

  ctx.drawImage(img, 0, 0);

  const w = canvas.width;
  const h = canvas.height;
  const baseFontSize = Math.max(14, Math.round(w * 0.028));

  const lines = [
    `Nama: ${params.profileName}`,
    `NIK/NIP: ${params.identityNumber}`,
    `Jabatan: ${params.jabatan}`,
    `Status: ${params.statusPegawai}`,
    `Lokasi Kerja: ${params.workLocation}`,
    `SNVT: ${params.snvt}`,
    `Alamat: ${params.address}`,
    `Radius Kerja: ${params.workRadiusMeters}m`,
  ];
  const lineHeight = baseFontSize + 6;
  const stripHeight = lines.length * lineHeight + 16;
  const stripY = h - stripHeight;

  ctx.fillStyle = 'rgba(0, 0, 0, 0.60)';
  ctx.fillRect(0, stripY, w, stripHeight);

  ctx.font = `${baseFontSize}px sans-serif`;
  ctx.fillStyle = '#ffffff';
  ctx.textBaseline = 'top';
  lines.forEach((line, i) => {
    ctx.fillText(line, 12, stripY + 8 + i * lineHeight, w - 24);
  });

  const typeColor = attendanceTypeColors[params.attendanceType] ?? '#2563eb';
  const typeLabel = attendanceLabels[params.attendanceType] ?? params.attendanceType;
  const badgeFontSize = Math.max(16, Math.round(w * 0.032));
  const badgeHeight = badgeFontSize + 16;

  ctx.fillStyle = typeColor;
  const typeBadgeWidth = Math.round(w * 0.38);
  ctx.fillRect(0, 0, typeBadgeWidth, badgeHeight);
  ctx.font = `bold ${badgeFontSize}px sans-serif`;
  ctx.fillStyle = '#ffffff';
  ctx.textBaseline = 'middle';
  ctx.fillText(typeLabel, 10, badgeHeight / 2, typeBadgeWidth - 20);

  const timeFontSize = Math.max(18, Math.round(w * 0.038));
  ctx.font = `bold ${timeFontSize}px sans-serif`;
  const timeWidth = ctx.measureText(params.clockText).width + 24;
  const timeX = w - timeWidth;
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(timeX, 0, timeWidth, badgeHeight);
  ctx.fillStyle = '#111827';
  ctx.fillText(params.clockText, timeX + 12, badgeHeight / 2);

  return new Promise<Blob>((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error('Canvas toBlob failed'))),
      'image/jpeg',
      0.92,
    );
  });
}

export interface AttendanceCaptureValidationInput {
  selectedFile: File | null;
  hasLiveLocation: boolean;
  latitude: string;
  longitude: string;
  allowedWorkLocations: AdminUserWorkLocationRecord[];
  workLat: number | null;
  workLng: number | null;
  workRadiusMeters: number;
  address: string;
  profileName: string;
  identityNumber: string;
  workLocation: string;
  snvt: string;
  isLoadingFaceSettings: boolean;
  minimumConfidencePercent: number;
  isAnalyzingFace: boolean;
  faceValidation: FaceValidationResult | null;
  faceAnalysisError: string | null;
  isAdmin: boolean;
  gpsAccuracyMeters: number;
}

export type AttendanceCaptureValidationResult =
  | { ok: true }
  | { ok: false; message: string };

async function parseRpcErrorMessage(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (body && typeof body === 'object' && 'message' in body && typeof body.message === 'string') {
      const trimmedMessage = body.message.trim();
      if (trimmedMessage) {
        return trimmedMessage;
      }
    }
  } catch {
    // Ignore and fall through to fallback message.
  }

  return 'Gagal memuat lokasi kerja aktif user.';
}

async function fetchOwnWorkLocations(
  session: AuthSessionSnapshot,
  runtimeConfig: RuntimeConfig,
  fetchImpl: typeof fetch = globalThis.fetch.bind(globalThis),
): Promise<AdminUserWorkLocationRecord[]> {
  const rpcName = session.session.role === 'admin'
    ? 'pn_admin_list_user_work_locations'
    : 'pn_list_own_work_locations';

  const params = session.session.role === 'admin'
    ? {
        p_admin_session_token: session.session.adminSessionToken,
        p_target_username: session.session.username.trim(),
      }
    : {
        p_username: session.session.username.trim(),
        p_password: session.session.password.trim(),
      };

  const response = await fetchImpl(`${runtimeConfig.supabase.url}/rest/v1/rpc/${rpcName}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Content-Profile': 'preskal_new',
      apikey: runtimeConfig.supabase.publishableKey,
      Authorization: `Bearer ${runtimeConfig.supabase.publishableKey}`,
    },
    body: JSON.stringify(params),
  });

  if (!response.ok) {
    throw new Error(await parseRpcErrorMessage(response));
  }

  return parseAdminListUserWorkLocationsResponse(await response.json()).filter((item) => item.is_active);
}

function calculateDistanceMeters(
  originLat: number,
  originLng: number,
  targetLat: number,
  targetLng: number,
) {
  const earthRadiusMeters = 6371000;
  const toRadians = (value: number) => (value * Math.PI) / 180;
  const deltaLat = toRadians(targetLat - originLat);
  const deltaLng = toRadians(targetLng - originLng);
  const lat1 = toRadians(originLat);
  const lat2 = toRadians(targetLat);

  const haversine =
    Math.sin(deltaLat / 2) * Math.sin(deltaLat / 2)
    + Math.cos(lat1) * Math.cos(lat2) * Math.sin(deltaLng / 2) * Math.sin(deltaLng / 2);

  return 2 * earthRadiusMeters * Math.atan2(Math.sqrt(haversine), Math.sqrt(1 - haversine));
}

function getEffectiveWorkLocationLabel(location: AdminUserWorkLocationRecord) {
  const workLocation = location.work_location.trim();
  if (workLocation) {
    return workLocation;
  }

  const locationName = location.location_name.trim();
  return locationName || 'Lokasi kerja';
}

function computeGpsToleranceMeters(gpsAccuracyMeters: number): number {
  if (!Number.isFinite(gpsAccuracyMeters) || gpsAccuracyMeters <= 0) {
    return 0;
  }
  return Math.min(gpsAccuracyMeters, 100);
}

export function validateAttendanceCaptureInput(
  input: AttendanceCaptureValidationInput,
): AttendanceCaptureValidationResult {
  if (!input.selectedFile) {
    return { ok: false, message: 'Ambil foto selfie terlebih dahulu sebelum mengirim absensi.' };
  }
  if (!input.hasLiveLocation) {
    return { ok: false, message: 'GPS live wajib aktif seperti Android. Ambil lokasi browser saat ini sebelum absensi dikirim.' };
  }
  if (input.isLoadingFaceSettings) {
    return { ok: false, message: 'Pengaturan validasi selfie sedang dimuat. Tunggu sebentar lalu coba lagi.' };
  }
  if (input.isAnalyzingFace) {
    return { ok: false, message: 'Analisis wajah sedang berjalan. Tunggu hingga selesai.' };
  }
  if (input.faceAnalysisError) {
    return { ok: false, message: input.faceAnalysisError };
  }
  if (input.faceValidation && !input.faceValidation.passes) {
    return { ok: false, message: input.faceValidation.failureReason ?? 'Validasi wajah selfie belum lolos.' };
  }
  if (!input.latitude.trim() || !input.longitude.trim()) {
    return { ok: false, message: 'Koordinat GPS belum tersedia.' };
  }
  const userLat = Number.parseFloat(input.latitude);
  const userLng = Number.parseFloat(input.longitude);
  if (!Number.isFinite(userLat) || !Number.isFinite(userLng)) {
    return { ok: false, message: 'Koordinat GPS browser tidak valid.' };
  }

  if (input.isAdmin) {
    return { ok: true };
  }

  const gpsToleranceMeters = computeGpsToleranceMeters(input.gpsAccuracyMeters);

  if (input.allowedWorkLocations.length > 0) {
    let nearestDistance: number | null = null;
    for (const location of input.allowedWorkLocations) {
      const distanceMeters = calculateDistanceMeters(location.work_lat, location.work_lng, userLat, userLng);
      if (nearestDistance === null || distanceMeters < nearestDistance) {
        nearestDistance = distanceMeters;
      }
      if (distanceMeters <= location.work_radius_meters + gpsToleranceMeters) {
        return { ok: true };
      }
    }

    return {
      ok: false,
      message:
        nearestDistance === null
          ? 'Di luar semua lokasi kerja yang diizinkan.'
          : `Di luar semua lokasi kerja yang diizinkan. Titik terdekat ${nearestDistance.toFixed(1)} m.`,
    };
  }

  if (input.workLat === null || input.workLng === null) {
    return { ok: false, message: 'Titik lokasi kerja belum diatur di database. Hubungi admin sebelum melakukan absensi web.' };
  }
  if (!Number.isFinite(input.workRadiusMeters) || input.workRadiusMeters <= 0) {
    return { ok: false, message: 'Radius lokasi kerja belum valid di database. Hubungi admin sebelum melakukan absensi web.' };
  }

  const distanceMeters = calculateDistanceMeters(input.workLat, input.workLng, userLat, userLng);
  const effectiveRadiusMeters = input.workRadiusMeters + gpsToleranceMeters;
  if (distanceMeters > effectiveRadiusMeters) {
    const roundedDistance = Math.round(distanceMeters);
    return {
      ok: false,
      message: `Anda berada di luar radius lokasi kerja. Jarak saat ini ${roundedDistance} meter, batas absensi ${Math.round(effectiveRadiusMeters)} meter${gpsToleranceMeters > 0 ? ` (termasuk toleransi GPS ${Math.round(gpsToleranceMeters)} m)` : ''}.`,
    };
  }
  // Profile fields (nama, NIK, lokasi kerja, SNVT) are no longer mandatory.
  // User requested profile menjadi tidak wajib — attendance can proceed
  // even with incomplete profile. Fields are still sent if available.
  return { ok: true };
}

export function buildAttendanceSubmitStatus(outcome: AttendanceSubmitOutcome): {
  tone: StatusTone;
  text: string;
} {
  const successKind: SubmitOutcomeKind = 'success';
  const timeoutKind: SubmitOutcomeKind = 'timeout';
  const networkKind: SubmitOutcomeKind = 'network-error';

  if (outcome.kind === successKind) {
    return { tone: 'success', text: `Berhasil! ${outcome.message}` };
  }
  if (outcome.kind === timeoutKind) {
    return { tone: 'warning', text: `Timeout: ${outcome.message} Data mungkin sudah tersimpan. Cek riwayat absensi sebelum mengirim ulang.` };
  }
  if (outcome.kind === networkKind) {
    return { tone: 'error', text: `Jaringan error: ${outcome.message} Cek koneksi lalu kirim ulang.` };
  }
  return { tone: 'error', text: `Gagal: ${outcome.message} Periksa metadata atau layanan backend lalu coba lagi.` };
}

type BrowserLocationResult = { latitude: string; longitude: string; address: string; accuracyMeters: number };

function normalizeBrowserLocationError(error: GeolocationPositionError) {
  if (error.code === error.PERMISSION_DENIED) {
    return 'Izin lokasi ditolak di browser. Izinkan akses lokasi untuk Safari lalu coba lagi.';
  }
  if (error.code === error.POSITION_UNAVAILABLE) {
    return 'Lokasi perangkat belum tersedia. Pastikan layanan lokasi iPhone aktif dan coba lagi.';
  }
  if (error.code === error.TIMEOUT) {
    return 'Pengambilan lokasi terlalu lama. Pastikan GPS aktif dan sinyal lokasi cukup.';
  }
  return error.message || 'Lokasi browser belum bisa diambil.';
}

function requestBrowserLocation(options: PositionOptions): Promise<BrowserLocationResult> {
  return new Promise((resolve, reject) => {
    navigator.geolocation.getCurrentPosition(
      (position) => {
        const lat = position.coords.latitude.toFixed(6);
        const lng = position.coords.longitude.toFixed(6);
        const accuracyMeters = Number.isFinite(position.coords.accuracy) ? position.coords.accuracy : 0;
        resolve({ latitude: lat, longitude: lng, address: `Koordinat live ${lat}, ${lng}`, accuracyMeters });
      },
      (error) => {
        reject(new Error(normalizeBrowserLocationError(error)));
      },
      options,
    );
  });
}

async function ensureLiveBrowserLocation(): Promise<BrowserLocationResult> {
  try {
    return await requestBrowserLocation({ enableHighAccuracy: true, timeout: 15000, maximumAge: 0 });
  } catch (highAccuracyError) {
    return requestBrowserLocation({
      enableHighAccuracy: false,
      timeout: 20000,
      maximumAge: 60000,
    }).catch((fallbackError) => {
      const primaryMessage = highAccuracyError instanceof Error ? highAccuracyError.message : 'Lokasi browser belum bisa diambil.';
      const fallbackMessage = fallbackError instanceof Error ? fallbackError.message : 'Percobaan ulang lokasi browser gagal.';
      throw new Error(`${primaryMessage} Percobaan ulang GPS browser juga gagal: ${fallbackMessage}`);
    });
  }
}

export function AttendanceCapturePanel(props: AttendanceCapturePanelProps) {
  const { attendanceType, session, runtimeConfig } = props;

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [isAnalyzingFace, setIsAnalyzingFace] = useState(false);
  const [faceValidation, setFaceValidation] = useState<FaceValidationResult | null>(null);
  const [faceAnalysisError, setFaceAnalysisError] = useState<string | null>(null);
  const [isLoadingFaceSettings, setIsLoadingFaceSettings] = useState(true);
  const [faceSettings, setFaceSettings] = useState<FaceValidationSettings>(normalizeFaceValidationSettings());

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const liveStreamRef = useRef<MediaStream | null>(null);
  const [cameraState, setCameraState] = useState<'idle' | 'ready' | 'error' | 'unsupported'>('idle');
  const [cameraMessage, setCameraMessage] = useState<string | null>(null);
  const [isStartingCamera, setIsStartingCamera] = useState(false);
  const [isCapturingFrame, setIsCapturingFrame] = useState(false);

  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');
  const [address, setAddress] = useState('');
  const [gpsAccuracyMeters, setGpsAccuracyMeters] = useState(0);
  const [hasLiveLocation, setHasLiveLocation] = useState(false);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitStatus, setSubmitStatus] = useState<{ tone: StatusTone; text: string } | null>(null);
  const autoSubmitAfterCaptureRef = useRef(false);
  const [isRetryingLocation, setIsRetryingLocation] = useState(false);
  const [allowedWorkLocations, setAllowedWorkLocations] = useState<AdminUserWorkLocationRecord[]>([]);

  const [liveClockText, setLiveClockText] = useState(() => {
    const now = new Date();
    return `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}:${String(now.getSeconds()).padStart(2, '0')}`;
  });

  const profileName = session.profile.fullName.trim();
  const identityNumber = session.profile.nikNip.trim();
  const workLocation = session.profile.workLocation.trim();
  const profileRecord = session.profile as Record<string, unknown>;
  const jabatan = typeof profileRecord.jabatan === 'string' ? profileRecord.jabatan : '';
  const statusPegawai = typeof profileRecord.statusPegawai === 'string' ? profileRecord.statusPegawai : '';
  const snvt = typeof profileRecord.snvt === 'string' ? (profileRecord.snvt as string).trim() : '';
  const workLat = session.profile.workLat;
  const workLng = session.profile.workLng;
  const workRadiusMeters = session.profile.workRadiusMeters;
  const userAgent = typeof navigator === 'undefined' ? '' : navigator.userAgent;
  const isIosBrowser = /iPhone|iPad|iPod/i.test(userAgent);

  void defaultWebFaceConfidenceThresholdPercent;

  useEffect(() => {
    let cancelled = false;
    setIsLoadingFaceSettings(true);
    fetchFaceValidationSettings({ config: runtimeConfig })
      .then((s) => { if (!cancelled) setFaceSettings(s); })
      .catch(() => {})
      .finally(() => { if (!cancelled) setIsLoadingFaceSettings(false); });
    return () => { cancelled = true; };
  }, [runtimeConfig]);

  useEffect(() => {
    let cancelled = false;
    fetchOwnWorkLocations(session, runtimeConfig)
      .then((locations) => {
        if (!cancelled) {
          setAllowedWorkLocations(locations);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setAllowedWorkLocations([]);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [runtimeConfig, session]);

  useEffect(() => {
    if (cameraState !== 'ready') return;
    const id = setInterval(() => {
      const now = new Date();
      setLiveClockText(`${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}:${String(now.getSeconds()).padStart(2, '0')}`);
    }, 1000);
    return () => clearInterval(id);
  }, [cameraState]);

  useEffect(() => {
    if (cameraState !== 'ready') return;
    const currentVideo = videoRef.current;
    const currentStream = liveStreamRef.current;
    if (!currentVideo || !currentStream) return;

    let cancelled = false;

    async function attachAndPlay() {
      const video = currentVideo!;
      const stream = currentStream!;

      try {
        await attachStreamToVideoElement(video, stream);
      } catch (error) {
        if (!cancelled) {
          setCameraMessage(
            error instanceof Error
              ? `Preview kamera gagal diputar: ${error.message}`
              : 'Preview kamera gagal diputar.',
          );
        }
      }
    }

    void attachAndPlay();

    return () => {
      cancelled = true;
    };
  }, [cameraState]);

  function stopLiveCamera() {
    if (liveStreamRef.current) {
      liveStreamRef.current.getTracks().forEach((t) => t.stop());
      liveStreamRef.current = null;
    }
    if (videoRef.current) videoRef.current.srcObject = null;
  }

  function resetSelectedFile() {
    setSelectedFile(null);
    setPreviewUrl(null);
    setFaceValidation(null);
    setFaceAnalysisError(null);
    setIsAnalyzingFace(false);
    stopLiveCamera();
    setCameraState('idle');
    setCameraMessage(null);
  }

  function resetLiveLocation() {
    setLatitude('');
    setLongitude('');
    setAddress('');
    setGpsAccuracyMeters(0);
    setHasLiveLocation(false);
  }

  useEffect(() => {
    resetSelectedFile();
    resetLiveLocation();
    setSubmitStatus(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attendanceType]);

  async function handleRetryLiveLocation() {
    setIsRetryingLocation(true);
    setCameraMessage('Meminta ulang akses GPS browser...');

    try {
      const loc = await ensureLiveBrowserLocation();
      setLatitude(loc.latitude);
      setLongitude(loc.longitude);
      setAddress(loc.address);
      setGpsAccuracyMeters(loc.accuracyMeters);
      setHasLiveLocation(true);
      setCameraMessage('GPS browser sudah aktif. Ambil selfie untuk melanjutkan absensi.');
    } catch (gpsError) {
      setHasLiveLocation(false);
      const retryHint = isIosBrowser
        ? ' Di iPhone, pastikan Safari diizinkan mengakses lokasi dan buka situs ini langsung dari Safari.'
        : '';
      setCameraMessage(
        gpsError instanceof Error
          ? `GPS gagal: ${gpsError.message}.${retryHint}`
          : `GPS gagal diaktifkan.${retryHint}`,
      );
    } finally {
      setIsRetryingLocation(false);
    }
  }

  async function analyzeFileForFace(file: File) {
    setIsAnalyzingFace(true);
    setFaceAnalysisError(null);
    setFaceValidation(null);
    try {
      const result = await analyzeFaceInFile(file, { minimumConfidencePercent: faceSettings.minimumConfidencePercent });
      setFaceValidation(result);
    } catch (err) {
      setFaceAnalysisError(err instanceof Error ? err.message : 'Analisis wajah gagal. Coba ambil ulang foto selfie.');
    } finally {
      setIsAnalyzingFace(false);
    }
  }

  async function submitAttendance(fileOverride?: File | null) {
    const activeFile = fileOverride ?? selectedFile;
    let resolvedLatitude = latitude;
    let resolvedLongitude = longitude;
    let resolvedAddress = address;
    let resolvedGpsAccuracyMeters = gpsAccuracyMeters;
    let resolvedHasLiveLocation = hasLiveLocation;

    if (!resolvedHasLiveLocation) {
      try {
        const liveLocation = await ensureLiveBrowserLocation();
        resolvedLatitude = liveLocation.latitude;
        resolvedLongitude = liveLocation.longitude;
        resolvedAddress = liveLocation.address;
        resolvedGpsAccuracyMeters = liveLocation.accuracyMeters;
        resolvedHasLiveLocation = true;
        setLatitude(liveLocation.latitude);
        setLongitude(liveLocation.longitude);
        setAddress(liveLocation.address);
        setGpsAccuracyMeters(liveLocation.accuracyMeters);
        setHasLiveLocation(true);
      } catch (gpsError) {
        setHasLiveLocation(false);
        setSubmitStatus({
          tone: 'warning',
          text:
            gpsError instanceof Error
              ? `GPS browser belum berhasil aktif: ${gpsError.message}`
              : 'GPS browser belum berhasil aktif.',
        });
        return false;
      }
    }

    const validation = validateAttendanceCaptureInput({
      selectedFile: activeFile,
      hasLiveLocation: resolvedHasLiveLocation,
      latitude: resolvedLatitude,
      longitude: resolvedLongitude,
      allowedWorkLocations,
      workLat,
      workLng,
      workRadiusMeters,
      address: resolvedAddress,
      profileName,
      identityNumber,
      workLocation,
      snvt,
      isLoadingFaceSettings,
      minimumConfidencePercent: faceSettings.minimumConfidencePercent,
      isAnalyzingFace,
      faceValidation,
      faceAnalysisError,
      isAdmin: session.session.role === 'admin',
      gpsAccuracyMeters: resolvedGpsAccuracyMeters,
    });
    if (!validation.ok) {
      setSubmitStatus({ tone: 'warning', text: validation.message });
      return false;
    }

    setIsSubmitting(true);
    setSubmitStatus(null);
    try {
      if (allowedWorkLocations.length > 0) {
        const userLat = Number.parseFloat(resolvedLatitude);
        const userLng = Number.parseFloat(resolvedLongitude);
        if (Number.isFinite(userLat) && Number.isFinite(userLng)) {
          const gpsToleranceMeters = computeGpsToleranceMeters(resolvedGpsAccuracyMeters);
          const matchedLocation = allowedWorkLocations.find((location) =>
            calculateDistanceMeters(location.work_lat, location.work_lng, userLat, userLng) <= location.work_radius_meters + gpsToleranceMeters);
          if (matchedLocation) {
            resolvedAddress = getEffectiveWorkLocationLabel(matchedLocation);
          }
        }
      }

      const draft = {
        attendanceType,
        capturedAt: new Date(),
        file: activeFile!,
        latitude: parseFloat(resolvedLatitude),
        longitude: parseFloat(resolvedLongitude),
        address: resolvedAddress,
        faceDetected: faceValidation?.faceDetected ?? true,
        isMocked: false,
        ntpVerified: false,
        profileName,
        identityType: identityTypeValue,
        identityNumber,
        workLocation,
        snvt,
      };
      const request = buildAttendanceUploadRequest(session, draft);
      const outcome = await submitAttendanceUpload({ config: runtimeConfig }, request);
      const status = buildAttendanceSubmitStatus(outcome);
      setSubmitStatus(status);

      if (outcome.kind === 'success') {
        props.onAttendanceRecorded?.({
          id: `web-${Date.now()}`,
          attendanceType,
          capturedAt: draft.capturedAt.toISOString(),
          address: resolvedAddress,
          latitude: draft.latitude,
          longitude: draft.longitude,
          profileName,
          identityNumber,
          workLocation,
          snvt,
        });
        resetSelectedFile();
      }

      return outcome.kind === 'success';
    } finally {
      setIsSubmitting(false);
      autoSubmitAfterCaptureRef.current = false;
    }
  }

  async function handleStartCamera() {
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraState('unsupported');
      setCameraMessage('Browser ini tidak mendukung akses kamera. Gunakan Chrome/Safari mobile terbaru.');
      return;
    }
    if (!navigator.geolocation) {
      setCameraState('unsupported');
      setCameraMessage('Browser ini tidak mendukung GPS. Gunakan Chrome/Safari mobile terbaru.');
      return;
    }
    if (!window.isSecureContext) {
      setCameraState('unsupported');
      setCameraMessage('Kamera dan GPS live hanya tersedia di HTTPS. Hubungi admin untuk mengaktifkan HTTPS.');
      return;
    }

    setIsStartingCamera(true);
    resetSelectedFile();
    resetLiveLocation();
    setCameraMessage(null);

    try {
      const stream = await startMobileUserCamera();
      liveStreamRef.current = stream;

      if (videoRef.current) {
        try {
          await attachStreamToVideoElement(videoRef.current, stream);
        } catch {
          // Fallback handled by the ready-state effect after render.
        }
      }

      setCameraState('ready');

      try {
        const loc = await ensureLiveBrowserLocation();
        setLatitude(loc.latitude);
        setLongitude(loc.longitude);
        setAddress(loc.address);
        setGpsAccuracyMeters(loc.accuracyMeters);
        setHasLiveLocation(true);
        setCameraMessage('Kamera depan dan GPS live sudah aktif. Ambil selfie untuk melanjutkan absensi.');
      } catch (gpsError) {
        setHasLiveLocation(false);
        setCameraMessage(
          gpsError instanceof Error
            ? `GPS gagal: ${gpsError.message}. Kamera tetap aktif, GPS akan dicoba lagi otomatis saat kirim absen.${isIosBrowser ? ' Jika memakai iPhone, tekan Coba GPS Lagi lalu pastikan izin lokasi Safari sudah diizinkan.' : ''}`
            : `GPS gagal. Kamera tetap aktif, GPS akan dicoba lagi otomatis saat kirim absen.${isIosBrowser ? ' Jika memakai iPhone, tekan Coba GPS Lagi lalu pastikan izin lokasi Safari sudah diizinkan.' : ''}`,
        );
      }
    } catch (err) {
      stopLiveCamera();
      setCameraState('error');
       setCameraMessage(
        err instanceof Error
          ? `Kamera gagal diaktifkan: ${err.message}. Jika membuka dari browser dalam aplikasi, coba buka di Chrome atau Safari biasa.`
          : 'Kamera gagal diaktifkan. Pastikan izin kamera diberikan dan gunakan Chrome/Safari biasa.',
      );
      resetLiveLocation();
    } finally {
      setIsStartingCamera(false);
    }
  }

  async function handleCaptureFromLiveCamera() {
    const video = videoRef.current;
    if (!video || isCapturingFrame) return;
    setIsCapturingFrame(true);
    try {
      const dimensions = await waitForVideoDimensions(video);
      if (dimensions.width <= 0 || dimensions.height <= 0) {
        throw new Error('Kamera belum siap, coba lagi');
      }

      const scale = Math.min(1, SELFIE_MAX_DIMENSION / Math.max(dimensions.width, dimensions.height));
      const canvas = document.createElement('canvas');
      canvas.width = Math.round(dimensions.width * scale);
      canvas.height = Math.round(dimensions.height * scale);
      const ctx = canvas.getContext('2d');
      if (!ctx) throw new Error('Canvas context unavailable');
      ctx.translate(canvas.width, 0);
      ctx.scale(-scale, scale);
      ctx.drawImage(video, 0, 0);

      const rawBlob = await new Promise<Blob>((resolve, reject) => {
        canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('Frame capture failed'))), 'image/jpeg', 0.92);
      });

      const watermarked = await burnWatermarkOntoBlob({
        sourceBlob: rawBlob, attendanceType, profileName, identityNumber,
        jabatan, statusPegawai, workLocation, snvt, address, workRadiusMeters, clockText: liveClockText,
      });

      const file = new File([watermarked], `selfie-${attendanceType}-${Date.now()}.jpg`, { type: 'image/jpeg' });
      stopLiveCamera();
      setCameraState('idle');
      setCameraMessage('Selfie berhasil diambil. Sedang menyiapkan kirim absensi...');
      setSelectedFile(file);
      setPreviewUrl(URL.createObjectURL(file));
      autoSubmitAfterCaptureRef.current = true;
      props.onCameraFullScreen?.(false);
      await analyzeFileForFace(file);
    } catch (err) {
      setCameraMessage(err instanceof Error ? `Gagal mengambil foto: ${err.message}` : 'Gagal mengambil foto.');
    } finally {
      setIsCapturingFrame(false);
    }
  }

  async function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const rawFile = event.target.files?.[0] ?? null;
    if (!rawFile) return;
    resetSelectedFile();

    try {
      const file = isHeicFile(rawFile) ? await convertHeicFileToJpeg(rawFile) : rawFile;
      setSelectedFile(file);
      setPreviewUrl(URL.createObjectURL(file));
      await analyzeFileForFace(file);
    } catch (heicError) {
      setSelectedFile(rawFile);
      setPreviewUrl(URL.createObjectURL(rawFile));
      await analyzeFileForFace(rawFile);
      if (isHeicFile(rawFile)) {
        setCameraMessage(
          heicError instanceof Error
            ? `Format HEIC tidak dapat dikonversi otomatis (${heicError.message}). Coba pilih foto berformat JPG atau ubah pengaturan kamera iPhone ke Most Compatible.`
            : 'Format HEIC tidak dapat dikonversi otomatis. Coba pilih foto berformat JPG.',
        );
      }
    }
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    await submitAttendance();
  }

  useEffect(() => {
    if (!autoSubmitAfterCaptureRef.current) return;
    if (!selectedFile || isAnalyzingFace || isSubmitting || isLoadingFaceSettings) return;

    if (faceAnalysisError && !faceValidation?.analysisUnavailable) {
      autoSubmitAfterCaptureRef.current = false;
      return;
    }

    if (faceValidation && !faceValidation.passes && !faceValidation.analysisUnavailable) {
      autoSubmitAfterCaptureRef.current = false;
      return;
    }

    if (!faceValidation?.passes) return;

    void submitAttendance(selectedFile);
  }, [selectedFile, isAnalyzingFace, isSubmitting, isLoadingFaceSettings, faceAnalysisError, faceValidation]);

  const submitLabel = `Kirim ${attendanceLabels[attendanceType]}`;
  const typeColor = attendanceTypeColors[attendanceType] ?? '#2563eb';

  let faceStatusText = '';
  let faceValidationText = '';
  let facePositionLabel = '';

  if (isLoadingFaceSettings) {
    faceStatusText = 'Memuat pengaturan validasi selfie dari server...';
  } else if (isAnalyzingFace) {
    faceStatusText = 'Menganalisis wajah pada foto selfie...';
  } else if (faceAnalysisError) {
    faceStatusText = faceAnalysisError;
  } else if (faceValidation) {
    if (faceValidation.analysisUnavailable) {
      faceStatusText = 'Analisis wajah tidak tersedia, selfie tetap dikirim';
      facePositionLabel = 'Peringatan: deteksi wajah gagal dimuat, kirim tanpa validasi wajah';
    } else if (faceValidation.passes) {
      faceStatusText = `Wajah terdeteksi (${faceValidation.confidencePercent}%)`;
      facePositionLabel = 'Posisi wajah baik';
    } else {
      faceStatusText = faceValidation.failureReason ?? 'Validasi wajah belum lolos.';
    }
    faceValidationText = `Kepercayaan: ${faceValidation.confidencePercent}% | Minimal: ${faceSettings.minimumConfidencePercent}%`;
  }

  let ovalBorderColor = 'rgba(255,255,255,0.5)';
  if (faceValidation?.passes) ovalBorderColor = '#4ade80';
  else if (faceValidation && !faceValidation.passes) ovalBorderColor = '#fb923c';
  else if (isAnalyzingFace) ovalBorderColor = '#fbbf24';

  // =============== FULL-SCREEN CAMERA MODE ===============
  if (cameraState === 'ready') {
    return (
      <div className="cam-fullscreen">
        <video ref={videoRef} className="cam-video" autoPlay muted playsInline />

        <div className="cam-overlay-face">
          <div className="cam-guide-hint">Posisikan 1 wajah penuh di tengah lalu tahan stabil sesaat</div>
          <div className="cam-guide-oval" style={{ borderColor: ovalBorderColor }} />
        </div>

        <div className="cam-overlay-top">
          <div className="cam-type-badge" style={{ backgroundColor: typeColor }}>{attendanceLabels[attendanceType]}</div>
          <div className="cam-time-badge">{liveClockText}</div>
        </div>

        <div className="cam-overlay-bottom-strip">
          <div className="cam-info-row">Nama: {profileName}</div>
          <div className="cam-info-row">NIK/NIP: {identityNumber} | SNVT: {snvt || '\u2014'}</div>
          <div className="cam-info-row">Jabatan: {jabatan || '\u2014'} | Status: {statusPegawai || '\u2014'}</div>
          <div className="cam-info-row">Lokasi Kerja: {workLocation || '\u2014'}</div>
          <div className="cam-info-row">GPS: {hasLiveLocation ? `${latitude}, ${longitude}` : 'Menunggu...'}</div>
        </div>

        <div className="cam-overlay-controls">
          <div>
            <div className={hasLiveLocation ? 'cam-face-ok' : 'cam-face-hint'}>
              {hasLiveLocation ? 'GPS aktif — siap ambil selfie' : 'GPS sedang dicoba otomatis...'}
            </div>
            {!hasLiveLocation ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 8 }}>
                <button
                  type="button"
                  onClick={handleRetryLiveLocation}
                  disabled={isRetryingLocation}
                  style={{
                    border: '1px solid rgba(255,255,255,0.35)',
                    background: 'rgba(15,23,42,0.45)',
                    color: '#fff',
                    borderRadius: 999,
                    padding: '8px 14px',
                    fontSize: '0.8rem',
                    fontWeight: 700,
                  }}
                >
                  {isRetryingLocation ? 'Meminta GPS...' : 'Coba GPS Lagi'}
                </button>
                {isIosBrowser ? (
                  <div style={{ maxWidth: 280, color: 'rgba(255,255,255,0.92)', fontSize: '0.72rem', lineHeight: 1.45 }}>
                    Jika koordinat belum muncul di iPhone, buka situs ini langsung di Safari lalu izinkan Location untuk Safari Websites.
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>
          <button className="cam-capture-btn" type="button" onClick={handleCaptureFromLiveCamera} disabled={isCapturingFrame} aria-label="Ambil selfie sekarang">
            {isCapturingFrame
              ? <span className="cam-spinner" />
              : <span className="cam-capture-inner" style={{ backgroundColor: typeColor }} />}
          </button>
        </div>

        <button className="cam-back-btn" type="button" onClick={() => { stopLiveCamera(); setCameraState('idle'); props.onCameraFullScreen?.(false); }} aria-label="Tutup kamera">{'\u2715'}</button>
      </div>
    );
  }

  // =============== NORMAL PANEL MODE ===============
  return (
    <section className="attendance-panel" aria-label={`Panel ${attendanceLabels[attendanceType]}`}>
      <h2 style={{ fontSize: '1.1rem', fontWeight: 700, marginBottom: 4 }}>Catat Kehadiran</h2>
      <p style={{ fontSize: '0.85rem', color: '#6b7280', marginBottom: 16 }}>
        {attendanceHints[attendanceType]} Tekan tombol di bawah untuk membuka kamera, GPS otomatis diambil.
      </p>

      {cameraMessage && <div className="dashboard-alert" role="status" style={{ marginBottom: 12, fontSize: '0.85rem' }}>{cameraMessage}</div>}
      {submitStatus && (
        <div
          className="dashboard-alert"
          role="status"
          aria-live="polite"
          data-tone={submitStatus.tone}
          style={{
            marginBottom: 12,
            fontSize: submitStatus.tone === 'success' ? '1.18rem' : '0.92rem',
            fontWeight: submitStatus.tone === 'success' ? 800 : 500,
            padding: submitStatus.tone === 'success' ? '18px 18px' : undefined,
            borderRadius: submitStatus.tone === 'success' ? 18 : undefined,
            background: submitStatus.tone === 'success' ? 'linear-gradient(135deg, #dcfce7 0%, #bbf7d0 100%)' : undefined,
            border: submitStatus.tone === 'success' ? '2px solid #22c55e' : undefined,
            color: submitStatus.tone === 'success' ? '#14532d' : undefined,
            boxShadow: submitStatus.tone === 'success' ? '0 12px 28px rgba(34, 197, 94, 0.18)' : undefined,
          }}
        >
          {submitStatus.tone === 'success' ? (
            <>
              <div style={{ fontSize: '1.35rem', fontWeight: 900, marginBottom: 6, lineHeight: 1.2 }}>
                ✅ Absensi berhasil disimpan
              </div>
              <div style={{ fontSize: '1.08rem', lineHeight: 1.5 }}>{submitStatus.text}</div>
            </>
          ) : (
            submitStatus.text
          )}
        </div>
      )}

      <div style={{ marginBottom: 12, padding: '10px 12px', background: hasLiveLocation ? '#f0fdf4' : '#fefce8', borderRadius: 12, fontSize: '0.84rem' }}>
        {hasLiveLocation
          ? `\ud83d\udccd GPS live aktif di ${latitude}, ${longitude}. Lokasi ini dikunci otomatis seperti Android.`
          : '📍 GPS sedang diambil otomatis dari browser. Jika belum dapat, sistem akan mencoba lagi saat kirim absen.'}
      </div>

      {previewUrl && (
        <div style={{ marginBottom: 12, textAlign: 'center' }}>
          <img src={previewUrl} alt="Preview selfie" style={{ maxWidth: '100%', maxHeight: 280, borderRadius: 12, border: '1px solid #e5e7eb' }} />
        </div>
      )}

      {(isLoadingFaceSettings || faceStatusText) && (
        <div style={{ marginBottom: 12, padding: '8px 12px', background: '#f8fafc', borderRadius: 12, fontSize: '0.84rem' }}>
          <div>{isLoadingFaceSettings ? 'Memuat pengaturan validasi selfie dari server...' : faceStatusText}</div>
          {faceValidationText && <div style={{ color: '#6b7280', marginTop: 2 }}>{faceValidationText}</div>}
          {facePositionLabel && <div style={{ color: '#16a34a', marginTop: 2 }}>{facePositionLabel}</div>}
        </div>
      )}

      <div className="attendance-summary-grid" aria-label="Ringkasan GPS dan profil aktif" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6, marginBottom: 12, fontSize: '0.82rem' }}>
        <div><strong>Latitude:</strong> {latitude || '\u2014'}</div>
        <div><strong>Longitude:</strong> {longitude || '\u2014'}</div>
        <div><strong>Profil:</strong> {profileName || '\u2014'}</div>
        <div><strong>Identitas:</strong> {identityNumber || '\u2014'}</div>
        <div><strong>Lokasi kerja:</strong> {workLocation || '\u2014'}</div>
        <div><strong>Alamat:</strong> {address || '\u2014'}</div>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {!selectedFile ? (
          <button className="primary-button" type="button" onClick={() => { props.onCameraFullScreen?.(true); handleStartCamera(); }} disabled={isStartingCamera}>
            {isStartingCamera ? 'Mengaktifkan kamera & GPS...' : 'Mulai Absen'}
          </button>
        ) : (
          <button className="secondary-button" type="button" onClick={() => { resetSelectedFile(); props.onCameraFullScreen?.(true); handleStartCamera(); }}>
            Ambil ulang selfie
          </button>
        )}
        {cameraState === 'unsupported' && (
          <div style={{ marginTop: 4 }}>
            <label className="secondary-button" style={{ display: 'inline-block', cursor: 'pointer', fontSize: '0.84rem' }}>
              Gunakan fallback kamera browser
              <input type="file" accept="image/*" capture="user" onChange={handleFileChange} style={{ display: 'none' }} />
            </label>
          </div>
        )}
        <p style={{ margin: '4px 0 0', fontSize: '0.78rem', color: '#6b7280' }}>
          Jika preview hitam saat dibuka dari browser dalam aplikasi, coba buka halaman ini langsung di Chrome Android atau Safari iPhone.
        </p>
      </div>

      <form onSubmit={handleSubmit} style={{ marginTop: 16 }}>
        <button className="primary-button" type="submit" disabled={isSubmitting || !selectedFile} style={{ width: '100%' }}>
          {isSubmitting ? 'Mengirim...' : submitLabel}
        </button>
      </form>
    </section>
  );
}
