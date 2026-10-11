import { useEffect, useMemo, useState } from 'react';
import { resolveRuntimeConfig, type RuntimeConfig } from './config/runtimeConfig';
import {
  appRoutes,
  authSessionStorageKey,
  getLoginLockoutState,
  getRoleHomeRoute,
  loadAdminSecuritySummary,
  loadAuthSession,
  loginChallengeThreshold,
  loginMaxFailedAttempts,
  loginWithWebhook,
  logoutStoredSession,
  recordAdminAccess,
  recordBlockedAdminAttempt,
  requestRecoveryCode,
  resolveRoute,
  verifyRecoveryCode,
  type AdminSecuritySummary,
  type AppRoute,
  type AuthSessionSnapshot,
  type LoginLockoutState,
  type RecoveryCodeIssueOutcome,
  type RecoveryCodeVerifyOutcome,
} from './auth';
import { TurnstileWidget } from './auth/turnstileWidget';
import { DashboardShellView, type DashboardConnectionState } from './dashboardShell';
import { AdminSpecialAttendanceReviewScreen } from './adminSpecialAttendanceReviewScreen';
import { SpecialAttendanceRequestScreen } from './specialAttendanceRequestScreen';
import { SpecialAttendanceStatusScreen } from './specialAttendanceStatusScreen';
import { AttendanceScreen } from './screenAttendance';
import { ProfileScreen, MonitoringHistoryScreen, NotificationsScreen } from './screenSupport';
import { AdminUserManagementPanel } from './adminUserManagement';
import { AdminEmployeeMonitoringPanel } from './dashboardSupportPanels';
import { AttendanceReportScreen } from './AttendanceReportScreen';
import { AnnouncementListScreen } from './AnnouncementListScreen';
import { AnnouncementDetailScreen } from './AnnouncementDetailScreen';
import { AnnouncementHistoryScreen } from './AnnouncementHistoryScreen';
import { AdminAnnouncementManagementScreen } from './AdminAnnouncementManagementScreen';
import { AdminDashboardScreen } from './AdminDashboardScreen';
import { AdminUserDetailScreen } from './AdminUserDetailScreen';
import { AdminInstitutionSettingsScreen } from './AdminInstitutionSettingsScreen';
import { AdminDispensasiFixScreen } from './AdminDispensasiFixScreen';
import { AdminPerbaikanDetailScreen } from './AdminPerbaikanDetailScreen';
import { AdminLaporanReviewScreen } from './AdminLaporanReviewScreen';

type StatusTone = 'neutral' | 'success' | 'warning' | 'error';

function readRouteFromHash(hash: string): string {
  const value = hash.trim();
  if (!value) {
    return '';
  }

  const withoutHash = value.startsWith('#') ? value.slice(1) : value;
  const withoutQuery = withoutHash.split('?')[0].split('&')[0].trim();
  if (!withoutQuery) {
    return '';
  }

  return withoutQuery.startsWith('/') ? withoutQuery : `/${withoutQuery}`;
}

function toHash(route: AppRoute): string {
  return `#${route}`;
}

export function LoginView(props: {
  session: AuthSessionSnapshot | null;
  isSubmitting: boolean;
  turnstileSiteKey?: string;
  isRecoveryConfigured: boolean;
  challengeResetSeed: number;
  loginMessage: { tone: StatusTone; text: string } | null;
  routeMessage: string | null;
  readLockoutState: (username: string) => LoginLockoutState;
  onSubmit: (credentials: { username: string; password: string; turnstileToken?: string | null }) => void;
  onRequestRecovery: (input: { username: string }) => Promise<RecoveryCodeIssueOutcome>;
  onVerifyRecovery: (input: {
    username: string;
    recoveryRequestId: string;
    recoveryCode: string;
  }) => Promise<RecoveryCodeVerifyOutcome>;
  onNavigate: (route: AppRoute) => void;
}) {
  const [username, setUsername] = useState(props.session?.session.username ?? '');
  const [password, setPassword] = useState('');
  const [turnstileToken, setTurnstileToken] = useState<string | null>(null);
  const [lockoutState, setLockoutState] = useState<LoginLockoutState>(() =>
    props.readLockoutState(props.session?.session.username ?? ''),
  );
  const [recoveryState, setRecoveryState] = useState<{
    kind: 'idle' | 'request-pending' | 'verify-pending' | 'code-issued' | 'error';
    message?: string;
    destinationHint?: string;
    recoveryRequestId?: string;
  }>({ kind: 'idle' });
  const [recoveryCodeInput, setRecoveryCodeInput] = useState('');


  useEffect(() => {
    setUsername(props.session?.session.username ?? '');
    setPassword('');
  }, [props.session]);

  useEffect(() => {
    setTurnstileToken(null);
  }, [props.challengeResetSeed]);

  useEffect(() => {
    const refreshLockoutState = () => setLockoutState(props.readLockoutState(username));
    refreshLockoutState();

    const intervalId = window.setInterval(refreshLockoutState, 1000);
    return () => window.clearInterval(intervalId);
  }, [props.readLockoutState, username]);

  const isTurnstileConfigured = Boolean(props.turnstileSiteKey?.trim());

  async function handleRequestRecovery() {
    setRecoveryState({ kind: 'request-pending' });
    const outcome = await props.onRequestRecovery({ username });

    if (outcome.kind === 'issued') {
      setRecoveryState({
        kind: 'code-issued',
        destinationHint: outcome.destinationHint ?? undefined,
        recoveryRequestId: outcome.requestId,
      });
      setRecoveryCodeInput('');
    } else {
      setRecoveryState({ kind: 'error', message: outcome.message });
    }
  }

  async function handleVerifyRecovery() {
    if (recoveryState.kind !== 'code-issued' || !recoveryState.recoveryRequestId) {
      return;
    }

    setRecoveryState({ ...recoveryState, kind: 'verify-pending' });
    const outcome = await props.onVerifyRecovery({
      username,
      recoveryRequestId: recoveryState.recoveryRequestId,
      recoveryCode: recoveryCodeInput,
    });

    if (outcome.kind === 'verified') {
      setRecoveryState({ kind: 'idle' });
    } else {
      setRecoveryState({ ...recoveryState, kind: 'error', message: outcome.message });
    }
  }

  return (
    <section className="card auth-card" aria-labelledby="login-title">
      <p className="eyebrow">Akses Pegawai</p>
      <h2 id="login-title">Masuk ke Presensi Kalibrasi</h2>
      <p className="subtitle">
        Silakan masukkan username dan password Anda untuk masuk ke sistem.
      </p>

      {props.routeMessage ? (
        <div className="status-banner warning" role="status">
          {props.routeMessage}
        </div>
      ) : null}

      {lockoutState.isLocked && lockoutState.message ? (
        <div className="status-banner warning" role="status">
          {lockoutState.message}
        </div>
      ) : null}

      {props.loginMessage ? (
        <div className={`status-banner ${props.loginMessage.tone}`} role="status">
          {props.loginMessage.text}
        </div>
      ) : null}

      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          props.onSubmit({ username, password, turnstileToken });
        }}
      >
        <label className="field">
          <span>Username</span>
          <input
            autoComplete="username"
            inputMode="text"
            name="username"
            value={username}
            onChange={(event) => {
              setUsername(event.target.value);
            }}
            placeholder="1234567890"
          />
        </label>

        <label className="field">
          <span>Password</span>
          <input
            autoComplete="current-password"
            name="password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            placeholder="••••••••"
          />
        </label>

        <p className="field-hint">
          Pengamanan browser akan mengunci login sementara setelah {loginMaxFailedAttempts} percobaan gagal beruntun.
        </p>

        {lockoutState.isChallengeRequired && lockoutState.challengeMessage ? (
          <div className="status-banner warning" role="status">
            {lockoutState.challengeMessage}
          </div>
        ) : null}

        {lockoutState.isChallengeRequired ? (
          isTurnstileConfigured ? (
            <div className="stack">
              <p className="field-hint">
                Setelah {loginChallengeThreshold} gagal, selesaikan Turnstile sebelum kirim login berikutnya.
              </p>
              <TurnstileWidget
                siteKey={props.turnstileSiteKey ?? ''}
                enabled={lockoutState.isChallengeRequired}
                refreshSeed={props.challengeResetSeed + lockoutState.failedAttempts}
                onTokenChange={setTurnstileToken}
              />
            </div>
          ) : (
            <div className="status-banner warning" role="status">
              Turnstile belum diaktifkan operator. Mode lokal tetap tidak putus, tetapi tantangan captcha belum bisa
              dipaksa sampai site key diisi.
            </div>
          )
        ) : null}

        <button className="primary-button" type="submit" disabled={props.isSubmitting || lockoutState.isLocked}>
          {props.isSubmitting ? 'Memproses…' : lockoutState.isLocked ? `Dikunci ${lockoutState.remainingLabel ?? ''}`.trim() : 'Masuk'}
        </button>
      </form>

      {props.isRecoveryConfigured && (
        <section className="stack" aria-labelledby="recovery-title">
          <h3 id="recovery-title">Kode pemulihan satu kali</h3>
          {recoveryState.kind === 'idle' && (
            <>
              <p className="subtitle">
                Gunakan kode pemulihan jika Anda lupa password atau tidak bisa login.
              </p>
              <button
                className="secondary-button"
                type="button"
                disabled={props.isSubmitting}
                onClick={handleRequestRecovery}
              >
                Minta kode pemulihan
              </button>
            </>
          )}

          {recoveryState.kind === 'request-pending' && (
            <p className="status-banner neutral">Mengirim permintaan kode pemulihan…</p>
          )}

          {recoveryState.kind === 'verify-pending' && (
            <p className="status-banner neutral">Memverifikasi kode pemulihan…</p>
          )}

          {recoveryState.kind === 'code-issued' && (
            <div className="stack">
              <p className="status-banner success">
                Kode pemulihan telah dikirim{recoveryState.destinationHint ? ` ke ${recoveryState.destinationHint}` : ''}.
              </p>
              <label className="field">
                <span>Kode Pemulihan</span>
                <input
                  type="text"
                  placeholder="Masukkan kode"
                  value={recoveryCodeInput}
                  disabled={props.isSubmitting}
                  onChange={(e) => setRecoveryCodeInput(e.target.value)}
                />
              </label>
              <div className="button-row">
                <button
                  className="primary-button"
                  type="button"
                  disabled={props.isSubmitting || !recoveryCodeInput.trim()}
                  onClick={handleVerifyRecovery}
                >
                  Verifikasi Kode
                </button>
                <button
                  className="secondary-button"
                  type="button"
                  disabled={props.isSubmitting}
                  onClick={() => setRecoveryState({ kind: 'idle' })}
                >
                  Batal
                </button>
              </div>
            </div>
          )}

          {recoveryState.kind === 'error' && (
            <div className="stack">
              <p className="status-banner error">{recoveryState.message}</p>
              <button
                className="secondary-button"
                type="button"
                onClick={() => setRecoveryState({ kind: 'idle' })}
              >
                Coba lagi
              </button>
            </div>
          )}
        </section>
      )}
    </section>
  );
}

export function App() {
  const runtimeConfig = useMemo<RuntimeConfig>(() => resolveRuntimeConfig(), []);

  const [session, setSession] = useState<AuthSessionSnapshot | null>(() => {
    if (typeof window === 'undefined') {
      return null;
    }

    return loadAuthSession(window.localStorage);
  });

  const [requestedRoute, setRequestedRoute] = useState<string>(() => {
    if (typeof window === 'undefined') {
      return '';
    }

    return readRouteFromHash(window.location.hash);
  });

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [challengeResetSeed, setChallengeResetSeed] = useState(0);
  const [loginMessage, setLoginMessage] = useState<{ tone: StatusTone; text: string } | null>(null);
  const [adminSecuritySummary, setAdminSecuritySummary] = useState<AdminSecuritySummary>(() => {
    if (typeof window === 'undefined') {
      return {
        blockedAttemptCount: 0,
        lastBlockedAttemptAt: null,
        lastAdminAccessAt: null,
      };
    }

    return loadAdminSecuritySummary(window.localStorage);
  });
  const [isBrowserOnline, setIsBrowserOnline] = useState(() => {
    if (typeof navigator === 'undefined') {
      return true;
    }

    return navigator.onLine;
  });

  useEffect(() => {
    const handleHashChange = () => setRequestedRoute(readRouteFromHash(window.location.hash));
    window.addEventListener('hashchange', handleHashChange);
    return () => window.removeEventListener('hashchange', handleHashChange);
  }, []);

  useEffect(() => {
    const syncBrowserConnectivity = () => setIsBrowserOnline(window.navigator.onLine);
    window.addEventListener('online', syncBrowserConnectivity);
    window.addEventListener('offline', syncBrowserConnectivity);
    return () => {
      window.removeEventListener('online', syncBrowserConnectivity);
      window.removeEventListener('offline', syncBrowserConnectivity);
    };
  }, []);

  useEffect(() => {
    const handleStorageChange = (event: StorageEvent) => {
      if (event.storageArea !== window.localStorage) {
        return;
      }

      if (event.key !== null && event.key !== authSessionStorageKey) {
        return;
      }

      setSession(loadAuthSession(window.localStorage));
    };

    window.addEventListener('storage', handleStorageChange);
    return () => window.removeEventListener('storage', handleStorageChange);
  }, []);

  const resolution = useMemo(() => resolveRoute(requestedRoute, session), [requestedRoute, session]);
  const activeSession = session ?? (typeof window === 'undefined' ? null : loadAuthSession(window.localStorage));

  useEffect(() => {
    if (typeof window === 'undefined') {
      return;
    }

    let nextSummary = loadAdminSecuritySummary(window.localStorage);
    let changed = false;

    if (resolution.reason === 'admin-only') {
      nextSummary = recordBlockedAdminAttempt(window.localStorage);
      changed = true;
    }

    const isAdminPanelRoute =
      activeSession?.session.role === 'admin' &&
      (resolution.route === appRoutes.admin || resolution.route === appRoutes.adminSpecialAttendanceReview);

    if (isAdminPanelRoute) {
      nextSummary = recordAdminAccess(window.localStorage);
      changed = true;
    }

    if (changed) {
      setAdminSecuritySummary(nextSummary);
      return;
    }

    setAdminSecuritySummary(nextSummary);
  }, [activeSession?.session.role, resolution.reason, resolution.route]);

  function readLockoutState(username: string): LoginLockoutState {
    if (typeof window === 'undefined') {
        return {
          isLocked: false,
          failedAttempts: 0,
          remainingAttemptsUntilLockout: loginMaxFailedAttempts,
          isChallengeRequired: false,
          challengeMessage: null,
          remainingMs: 0,
          remainingLabel: null,
          message: null,
      };
    }

    return getLoginLockoutState(window.localStorage, username);
  }

  useEffect(() => {
    const nextHash = toHash(resolution.route);
    if (window.location.hash !== nextHash) {
      window.location.hash = nextHash;
    }
  }, [resolution.route]);

  async function handleLogin(credentials: { username: string; password: string; turnstileToken?: string | null }) {
    setIsSubmitting(true);
    setLoginMessage(null);

    const outcome = await loginWithWebhook(
      {
        config: runtimeConfig,
        storage: window.localStorage,
      },
      credentials,
    );

    setIsSubmitting(false);

    if (outcome.kind === 'success') {
      setSession(outcome.session);
      setChallengeResetSeed((currentValue) => currentValue + 1);
      setLoginMessage({ tone: 'success', text: 'Login berhasil. Selamat bekerja!' });
      setRequestedRoute(getRoleHomeRoute(outcome.session.session.role));
      return;
    }

    if (outcome.clearChallenge) {
      setChallengeResetSeed((currentValue) => currentValue + 1);
    }

    setLoginMessage({
      tone: outcome.kind === 'invalid' ? 'error' : 'warning',
      text: outcome.message,
    });
  }

  async function handleRequestRecovery(input: { username: string }) {
    return requestRecoveryCode(
      {
        config: runtimeConfig,
      },
      input,
    );
  }

  async function handleVerifyRecovery(input: {
    username: string;
    recoveryRequestId: string;
    recoveryCode: string;
  }) {
    return verifyRecoveryCode(
      {
        config: runtimeConfig,
      },
      input,
    );
  }

  function handleLogout() {
    logoutStoredSession(window.localStorage);
    setSession(null);
    setLoginMessage({ tone: 'neutral', text: 'Anda telah keluar dari sistem.' });
    setRequestedRoute(appRoutes.login);
  }

  function handleNavigate(route: AppRoute) {
    setLoginMessage(null);
    setRequestedRoute(route);
  }

  const connectionState: DashboardConnectionState = isBrowserOnline ? 'online' : 'offline';
  const isRecoveryConfigured = Boolean(
    runtimeConfig.recoveryCodeRequestWebhookUrl && runtimeConfig.recoveryCodeVerifyWebhookUrl,
  );
  const showPublicHeader = resolution.route === appRoutes.login || !activeSession;

  return (
    <main className="app-shell">
      {showPublicHeader ? (
        <header className="app-header">
          <div>
            <p className="eyebrow">Sistem Kehadiran</p>
            <h1>Presensi Kalibrasi</h1>
          </div>
        </header>
      ) : null}

      {resolution.message && resolution.reason !== 'ok' ? (
        <div className="status-banner warning app-banner" role="status">
          {resolution.message}
        </div>
      ) : null}

      {resolution.route === appRoutes.login || !activeSession ? (
        <LoginView
          session={activeSession}
          isSubmitting={isSubmitting}
          turnstileSiteKey={runtimeConfig.turnstileSiteKey}
          isRecoveryConfigured={isRecoveryConfigured}
          challengeResetSeed={challengeResetSeed}
          loginMessage={loginMessage}
          routeMessage={resolution.route === appRoutes.login ? null : resolution.message ?? null}
          readLockoutState={readLockoutState}
          onSubmit={handleLogin}
          onRequestRecovery={handleRequestRecovery}
          onVerifyRecovery={handleVerifyRecovery}
          onNavigate={handleNavigate}
        />
      ) : (
        (() => {
          if (resolution.route === appRoutes.specialAttendanceRequest) {
            return (
              <SpecialAttendanceRequestScreen
                session={activeSession}
                runtimeConfig={runtimeConfig}
                onNavigate={handleNavigate}
              />
            );
          }

          if (resolution.route === appRoutes.specialAttendanceStatus) {
            return (
              <SpecialAttendanceStatusScreen
                session={activeSession}
                runtimeConfig={runtimeConfig}
                onNavigate={handleNavigate}
              />
            );
          }

          if (resolution.route === appRoutes.adminSpecialAttendanceReview) {
            return (
              <AdminSpecialAttendanceReviewScreen
                session={activeSession}
                runtimeConfig={runtimeConfig}
                onNavigate={handleNavigate}
              />
            );
          }

          // Full-screen attendance routes
          if (
            resolution.route === appRoutes.attendanceCheckIn ||
            resolution.route === appRoutes.attendanceCheckOut ||
            resolution.route === appRoutes.attendanceMonitoring
          ) {
            return (
              <AttendanceScreen
                session={activeSession}
                activeRoute={resolution.route}
                runtimeConfig={runtimeConfig}
                onNavigate={handleNavigate}
                onBack={() => handleNavigate(getRoleHomeRoute(activeSession.session.role))}
              />
            );
          }

          // Full-screen profile
          if (resolution.route === appRoutes.profile) {
            return (
              <ProfileScreen
                session={activeSession}
                onBack={() => handleNavigate(getRoleHomeRoute(activeSession.session.role))}
              />
            );
          }

          // Full-screen monitoring history
          if (resolution.route === appRoutes.monitoringHistory) {
            return (
              <MonitoringHistoryScreen
                onBack={() => handleNavigate(getRoleHomeRoute(activeSession.session.role))}
              />
            );
          }

          // Full-screen notifications
          if (resolution.route === appRoutes.notifications) {
            return (
              <NotificationsScreen
                session={activeSession}
                adminSecuritySummary={adminSecuritySummary}
                onBack={() => handleNavigate(getRoleHomeRoute(activeSession.session.role))}
              />
            );
          }

          // Full-screen admin user management
          if (resolution.route === appRoutes.adminUsers) {
            return (
              <div className="screen-container">
                <header className="screen-appbar">
                  <button
                    className="screen-back-button"
                    aria-label="Kembali"
                    onClick={() => handleNavigate(getRoleHomeRoute(activeSession.session.role))}
                    type="button"
                  >
                    <span aria-hidden="true">←</span>
                  </button>
                  <h1 className="screen-title">Manajemen User</h1>
                </header>
                <div className="screen-body">
                  <AdminUserManagementPanel session={activeSession} runtimeConfig={runtimeConfig} onNavigate={handleNavigate as (route: string) => void} />
                </div>
              </div>
            );
          }

          // Full-screen admin employee monitoring
          if (resolution.route === appRoutes.adminEmployees) {
            return (
              <div className="screen-container">
                <header className="screen-appbar">
                  <button
                    className="screen-back-button"
                    aria-label="Kembali"
                    onClick={() => handleNavigate(getRoleHomeRoute(activeSession.session.role))}
                    type="button"
                  >
                    <span aria-hidden="true">←</span>
                  </button>
                  <h1 className="screen-title">Lihat Semua Pegawai</h1>
                </header>
                <div className="screen-body">
                  <AdminEmployeeMonitoringPanel session={activeSession} runtimeConfig={runtimeConfig} onNavigate={handleNavigate as (route: string) => void} />
                </div>
              </div>
            );
          }

          // Full-screen admin attendance report
          if (resolution.route === appRoutes.adminAttendanceReport) {
            return (
              <AttendanceReportScreen
                session={activeSession}
                runtimeConfig={runtimeConfig}
                onBack={() => handleNavigate(getRoleHomeRoute(activeSession.session.role))}
              />
            );
          }

          // User announcement routes
          if (resolution.route === appRoutes.announcements) {
            return (
              <AnnouncementListScreen
                session={activeSession}
                runtimeConfig={runtimeConfig}
                onNavigate={handleNavigate}
              />
            );
          }

          if (resolution.route === appRoutes.announcementHistory) {
            return (
              <AnnouncementHistoryScreen
                session={activeSession}
                runtimeConfig={runtimeConfig}
                onNavigate={handleNavigate}
              />
            );
          }

          if (resolution.route === appRoutes.announcementDetail) {
            const urlParams = new URLSearchParams(window.location.hash.split('?')[1] || '');
            const announcementId = urlParams.get('id') || undefined;
            return (
              <AnnouncementDetailScreen
                session={activeSession}
                runtimeConfig={runtimeConfig}
                onNavigate={handleNavigate}
                announcementId={announcementId}
              />
            );
          }

          // Admin announcement management
          if (resolution.route === appRoutes.adminAnnouncements) {
            return (
              <AdminAnnouncementManagementScreen
                session={activeSession}
                runtimeConfig={runtimeConfig}
                onNavigate={handleNavigate}
              />
            );
          }

          // Admin dashboard with chart
          if (resolution.route === appRoutes.adminDashboard) {
            return (
              <AdminDashboardScreen
                session={activeSession}
                runtimeConfig={runtimeConfig}
                onNavigate={handleNavigate}
              />
            );
          }

          // Admin user detail (clickable user from admin user management)
          if (resolution.route === appRoutes.adminUserDetail) {
            const queryString = window.location.hash.split('?')[1] ?? '';
            const params = new URLSearchParams(queryString);
            const username = params.get('username') ?? '';
            const fromRoute = params.get('from') ?? appRoutes.adminUsers;
            return (
              <AdminUserDetailScreen
                session={activeSession}
                runtimeConfig={runtimeConfig}
                username={username}
                onBack={() => handleNavigate(fromRoute as AppRoute)}
              />
            );
          }

          // Admin institution settings (logo, name, signature)
          if (resolution.route === appRoutes.adminInstitutionSettings) {
            return (
              <AdminInstitutionSettingsScreen
                session={activeSession}
                runtimeConfig={runtimeConfig}
                onBack={() => handleNavigate(appRoutes.dashboard)}
              />
            );
          }

          if (resolution.route === appRoutes.adminDispensasiFix) {
            return (
              <AdminDispensasiFixScreen
                session={activeSession}
                runtimeConfig={runtimeConfig}
                onBack={() => handleNavigate(appRoutes.dashboard)}
              />
            );
          }

          if (resolution.route === appRoutes.adminPerbaikanDetail) {
            return (
              <AdminPerbaikanDetailScreen
                session={activeSession}
                runtimeConfig={runtimeConfig}
                onBack={() => handleNavigate(appRoutes.dashboard)}
              />
            );
          }

          if (resolution.route === appRoutes.adminLaporanReview) {
            return (
              <AdminLaporanReviewScreen
                session={activeSession}
                runtimeConfig={runtimeConfig}
                onBack={() => handleNavigate(appRoutes.dashboard)}
              />
            );
          }

          return (
            <DashboardShellView
              session={activeSession}
              activeRoute={resolution.route}
              onLogout={handleLogout}
              onNavigate={handleNavigate}
              runtimeConfig={runtimeConfig}
              connectionState={connectionState}
              adminSecuritySummary={adminSecuritySummary}
              pendingSyncCount={0}
              syncLabel={isBrowserOnline ? 'Shell siap' : 'Menunggu koneksi'}
            />
          );
        })()
      )}
    </main>
  );
}
