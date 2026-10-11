import type { AuthSessionSnapshot } from './auth';

export function resolveSpecialAttendanceRequesterIdentity(session: AuthSessionSnapshot): string {
  const profileIdentity = session.profile.nikNip.trim();
  if (profileIdentity.length > 0) {
    return profileIdentity;
  }

  return session.session.username.trim();
}
