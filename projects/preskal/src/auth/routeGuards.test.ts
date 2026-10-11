import { describe, expect, it } from 'vitest';
import { createAuthSession } from './session';
import { appRoutes, normalizeRoutePath, resolveRoute } from './routeGuards';

const userSession = createAuthSession(
  {
    id: '1',
    username: '123',
    full_name: 'Pegawai User',
    role: 'user',
    nik_nip: '123',
    is_active: true,
    work_lat: null,
    work_lng: null,
    work_radius_meters: 250,
    work_location: 'Embung A',
    jabatan: 'Operator',
    status_pegawai: 'ASN',
  },
  'secret',
);

const adminSession = createAuthSession(
  {
    id: '2',
    username: '999',
    full_name: 'Pegawai Admin',
    role: 'admin',
    nik_nip: '999',
    is_active: true,
    work_lat: null,
    work_lng: null,
    work_radius_meters: 500,
    work_location: 'Kantor Utama',
    jabatan: 'Admin',
    status_pegawai: 'ASN',
  },
  'secret',
  { adminSessionToken: 'admin-session-token' },
);

describe('route guards', () => {
  it('redirects unauthenticated users to login', () => {
    expect(resolveRoute(appRoutes.admin, null)).toMatchObject({
      route: appRoutes.login,
      reason: 'login-required',
    });
  });

  it('blocks user sessions from admin routes', () => {
    expect(resolveRoute(appRoutes.admin, userSession)).toMatchObject({
      route: appRoutes.user,
      reason: 'admin-only',
    });
  });

  it('blocks admin sessions from user routes', () => {
    expect(resolveRoute(appRoutes.user, adminSession)).toMatchObject({
      route: appRoutes.admin,
      reason: 'user-only',
    });
  });

  it('allows user-only special attendance request routes', () => {
    expect(resolveRoute(appRoutes.specialAttendanceRequest, userSession)).toMatchObject({
      route: appRoutes.specialAttendanceRequest,
      reason: 'ok',
    });
  });

  it('blocks admin sessions from user special attendance routes', () => {
    expect(resolveRoute(appRoutes.specialAttendanceRequest, adminSession)).toMatchObject({
      route: appRoutes.admin,
      reason: 'user-only',
    });
  });

  it('normalizes hash and query routes before resolving', () => {
    expect(normalizeRoutePath('  #/admin?tab=users  ')).toBe('/admin');
    expect(resolveRoute('#/admin?tab=users', adminSession)).toMatchObject({
      route: appRoutes.admin,
      reason: 'ok',
    });
  });

  it('redirects authenticated users away from login and unknown routes', () => {
    expect(resolveRoute(appRoutes.login, userSession)).toMatchObject({
      route: appRoutes.user,
      reason: 'login-blocked',
    });

    expect(resolveRoute('/made-up/path', userSession)).toMatchObject({
      route: appRoutes.user,
      reason: 'unknown-route',
    });
  });

  it('allows admin review route only for admins', () => {
    expect(resolveRoute(appRoutes.adminSpecialAttendanceReview, adminSession)).toMatchObject({
      route: appRoutes.adminSpecialAttendanceReview,
      reason: 'ok',
    });

    expect(resolveRoute(appRoutes.adminSpecialAttendanceReview, userSession)).toMatchObject({
      route: appRoutes.user,
      reason: 'admin-only',
    });
  });
});
