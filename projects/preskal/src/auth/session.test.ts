import { describe, expect, it } from 'vitest';
import { parseLoginWebhookResponse } from '../contracts/auth';
import { createAuthSession, clearAuthSession, getRoleHomeRoute, loadAuthSession, saveAuthSession } from './session';

function createMemoryStorage() {
  const values = new Map<string, string>();

  return {
    getItem(key: string) {
      return values.get(key) ?? null;
    },
    setItem(key: string, value: string) {
      values.set(key, value);
    },
    removeItem(key: string) {
      values.delete(key);
    },
    dump() {
      return new Map(values);
    },
  };
}

describe('auth session storage', () => {
  it('persists an explicit session/profile snapshot', () => {
    const storage = createMemoryStorage();
    const session = createAuthSession(
      parseLoginWebhookResponse({
        success: true,
        user: {
          id: '1',
          username: '123',
          full_name: 'Pegawai Contoh',
          role: 'pegawai',
          nik_nip: '123',
          is_active: true,
          work_lat: 1.23,
          work_lng: 4.56,
          work_radius_meters: 250,
          work_location: 'Embung A',
          jabatan: 'Operator',
          status_pegawai: 'ASN',
        },
      }).user,
      'secret',
    );

    saveAuthSession(storage, session);

    expect(Array.from(storage.dump().entries())).toEqual([
      [
        'preskal-web-auth-session',
        JSON.stringify({
          version: 2,
          session: {
            username: '123',
            role: 'user',
            password: 'secret',
          },
          profile: {
            fullName: 'Pegawai Contoh',
            nikNip: '123',
            workLat: 1.23,
            workLng: 4.56,
            workRadiusMeters: 250,
            workLocation: 'Embung A',
            jabatan: 'Operator',
            statusPegawai: 'ASN',
          },
        }),
      ],
    ]);
  });

  it('loads saved sessions and clears them on logout', () => {
    const storage = createMemoryStorage();
    storage.setItem(
      'preskal-web-auth-session',
      JSON.stringify({
        version: 2,
        session: {
          username: '123',
          role: 'pegawai',
          password: 'secret',
        },
        profile: {
          fullName: 'Pegawai Contoh',
          nikNip: '123',
          workLat: null,
          workLng: null,
          workRadiusMeters: 250,
          workLocation: 'Embung A',
          jabatan: 'Operator',
          statusPegawai: 'ASN',
        },
      }),
    );

    expect(loadAuthSession(storage)?.session.role).toBe('user');

    clearAuthSession(storage);

    expect(loadAuthSession(storage)).toBeNull();
  });

  it('returns null for corrupted or version-mismatched snapshots', () => {
    const storage = createMemoryStorage();

    storage.setItem('preskal-web-auth-session', 'not-json');
    expect(loadAuthSession(storage)).toBeNull();

    storage.setItem(
      'preskal-web-auth-session',
      JSON.stringify({
        version: 1,
        session: {
          username: '123',
          role: 'user',
          password: 'secret',
        },
        profile: {
          fullName: 'Pegawai Contoh',
          nikNip: '123',
          workLat: null,
          workLng: null,
          workRadiusMeters: 250,
          workLocation: 'Embung A',
          jabatan: 'Operator',
          statusPegawai: 'ASN',
        },
      }),
    );

    expect(loadAuthSession(storage)).toBeNull();
  });

  it('maps each role to its home route', () => {
    expect(getRoleHomeRoute('admin')).toBe('/admin');
    expect(getRoleHomeRoute('user')).toBe('/user');
  });
});
