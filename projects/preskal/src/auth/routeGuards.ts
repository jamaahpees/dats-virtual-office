import type { AuthSessionSnapshot } from './session';
import { getRoleHomeRoute } from './session';

export const appRoutes = {
  login: '/login',
  dashboard: '/dashboard',
  admin: '/admin',
  user: '/user',
  // User full-screen routes
  attendanceCheckIn: '/attendance/check-in',
  attendanceCheckOut: '/attendance/check-out',
  attendanceMonitoring: '/attendance/monitoring',
  monitoringHistory: '/monitoring-history',
  profile: '/profile',
  notifications: '/notifications',
  // Admin full-screen routes
  adminUsers: '/admin-users',
  adminEmployees: '/admin-employees',
  adminAttendanceReport: '/admin/attendance-report',
  adminAnnouncements: '/admin/announcements',
  adminDashboard: '/admin/dashboard',
  adminUserDetail: '/admin/users/detail',
  adminInstitutionSettings: '/admin/institution-settings',
  adminDispensasiFix: '/admin/dispensasi-fix',
  adminPerbaikanDetail: '/admin/perbaikan-detail',
  adminLaporanReview: '/admin-laporan',
  // Shared full-screen routes
  specialAttendanceRequest: '/special-attendance-request',
  specialAttendanceStatus: '/special-attendance-status',
  adminSpecialAttendanceReview: '/admin-special-attendance-review',
  // Announcement routes (user + admin)
  announcements: '/announcements',
  announcementHistory: '/announcements/history',
  announcementDetail: '/announcements/detail',
} as const;

export type AppRoute = (typeof appRoutes)[keyof typeof appRoutes];

export interface RouteResolution {
  route: AppRoute;
  reason:
    | 'ok'
    | 'login-required'
    | 'login-blocked'
    | 'admin-only'
    | 'user-only'
    | 'unknown-route';
  message?: string;
}

export function normalizeRoutePath(value: string): string {
  const trimmed = value.trim();
  const withoutHash = trimmed.startsWith('#') ? trimmed.slice(1) : trimmed;
  const withoutQuery = withoutHash.split('?')[0].split('&')[0].trim();

  if (!withoutQuery) {
    return '';
  }

  if (withoutQuery === '/') {
    return '/';
  }

  const normalized = withoutQuery.startsWith('/') ? withoutQuery : `/${withoutQuery}`;
  return normalized.replace(/\/+$/, '');
}

export function resolveRoute(
  requestedRoute: string,
  session: AuthSessionSnapshot | null,
): RouteResolution {
  const route = normalizeRoutePath(requestedRoute);

  if (!session) {
    if (route === '' || route === appRoutes.login) {
      return { route: appRoutes.login, reason: 'ok' };
    }

    return {
      route: appRoutes.login,
      reason: 'login-required',
      message: 'Login dulu untuk membuka halaman ini.',
    };
  }

  const homeRoute = getRoleHomeRoute(session.session.role);

  if (route === '' || route === appRoutes.dashboard) {
    return { route: homeRoute, reason: 'ok' };
  }

  if (route === appRoutes.login) {
    return {
      route: homeRoute,
      reason: 'login-blocked',
      message: 'Sesi aktif ditemukan. Mengarahkan ke menu Anda.',
    };
  }

  if (route === appRoutes.admin) {
    if (session.session.role === 'admin') {
      return { route: appRoutes.admin, reason: 'ok' };
    }

    return {
      route: homeRoute,
      reason: 'admin-only',
      message: 'Halaman admin hanya untuk admin.',
    };
  }

  if (route === appRoutes.user) {
    if (session.session.role === 'user') {
      return { route: appRoutes.user, reason: 'ok' };
    }

    return {
      route: homeRoute,
      reason: 'user-only',
      message: 'Halaman pegawai hanya untuk role user.',
    };
  }

  if (route === appRoutes.specialAttendanceRequest || route === appRoutes.specialAttendanceStatus) {
    if (session.session.role === 'user') {
      return { route, reason: 'ok' };
    }

    return {
      route: homeRoute,
      reason: 'user-only',
      message: 'Halaman pengajuan pegawai hanya untuk role user.',
    };
  }

  // User-only full-screen routes
  const userOnlyRoutes: string[] = [
    appRoutes.attendanceCheckIn,
    appRoutes.attendanceCheckOut,
    appRoutes.attendanceMonitoring,
    appRoutes.monitoringHistory,
    appRoutes.profile,
    appRoutes.notifications,
    appRoutes.announcements,
    appRoutes.announcementHistory,
    appRoutes.announcementDetail,
  ];
  if (userOnlyRoutes.includes(route)) {
    if (session.session.role === 'user') {
      return { route: route as AppRoute, reason: 'ok' };
    }
    return {
      route: homeRoute,
      reason: 'user-only',
      message: 'Halaman ini hanya untuk pegawai.',
    };
  }

  // Admin-only full-screen routes
  const adminOnlyRoutes: string[] = [
    appRoutes.adminUsers,
    appRoutes.adminEmployees,
    appRoutes.adminAttendanceReport,
    appRoutes.adminAnnouncements,
    appRoutes.adminDashboard,
    appRoutes.adminUserDetail,
    appRoutes.adminInstitutionSettings,
    appRoutes.adminDispensasiFix,
    appRoutes.adminPerbaikanDetail,
    appRoutes.adminLaporanReview,
  ];
  if (adminOnlyRoutes.includes(route)) {
    if (session.session.role === 'admin') {
      return { route: route as AppRoute, reason: 'ok' };
    }
    return {
      route: homeRoute,
      reason: 'admin-only',
      message: 'Halaman ini hanya untuk admin.',
    };
  }

  if (route === appRoutes.adminSpecialAttendanceReview) {
    if (session.session.role === 'admin') {
      return { route, reason: 'ok' };
    }

    return {
      route: homeRoute,
      reason: 'admin-only',
      message: 'Halaman review admin hanya untuk admin.',
    };
  }

  return {
    route: homeRoute,
    reason: 'unknown-route',
    message: 'Rute tidak dikenal, dialihkan ke menu Anda.',
  };
}
