import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { createAuthSession } from './auth';
import {
  filterOwnSpecialAttendanceRequests,
  getSpecialAttendanceStatusLabel,
  getSpecialAttendanceStatusTone,
  SpecialAttendanceStatusView,
} from './specialAttendanceStatusScreen';

describe('special attendance status screen', () => {
  it('filters out requests that belong to other identities', () => {
    expect(
      filterOwnSpecialAttendanceRequests(
        [
          {
            requester_identity: '1234567890',
            requester_name: 'Rina User',
            type: 'izin',
            selected_date: '2026-05-06',
            end_date: null,
            attendance_time: '08:00:00',
            keterangan: 'Pribadi',
            attachment_image_path: 'izin.jpg',
            attachment_url: null,
            review_status: 'pending',
            reject_reason: null,
            created_at: '2026-05-06T00:00:00.000Z',
            updated_at: '2026-05-06T00:00:00.000Z',
          },
          {
            requester_identity: '9999999999',
            requester_name: 'Pegawai Lain',
            type: 'sakit',
            selected_date: '2026-05-07',
            end_date: null,
            attendance_time: '08:00:00',
            keterangan: 'Tidak boleh tampil',
            attachment_image_path: 'sakit.jpg',
            attachment_url: null,
            review_status: 'approved',
            reject_reason: null,
            created_at: '2026-05-07T00:00:00.000Z',
            updated_at: '2026-05-07T00:00:00.000Z',
          },
        ],
        '1234567890',
      ),
    ).toHaveLength(1);
  });

  it('drops every request when the active identity is blank', () => {
    expect(
      filterOwnSpecialAttendanceRequests(
        [
          {
            requester_identity: '1234567890',
            requester_name: 'Rina User',
            type: 'izin',
            selected_date: '2026-05-06',
            end_date: null,
            attendance_time: '08:00:00',
            keterangan: 'Pribadi',
            attachment_image_path: 'izin.jpg',
            attachment_url: null,
            review_status: 'pending',
            reject_reason: null,
            created_at: '2026-05-06T00:00:00.000Z',
            updated_at: '2026-05-06T00:00:00.000Z',
          },
        ],
        '   ',
      ),
    ).toEqual([]);
  });

  it('maps each review status to the expected badge tone and label', () => {
    expect(getSpecialAttendanceStatusTone('pending')).toBe('warning');
    expect(getSpecialAttendanceStatusTone('approved')).toBe('success');
    expect(getSpecialAttendanceStatusTone('rejected')).toBe('error');
    expect(getSpecialAttendanceStatusLabel('pending')).toBe('Pending');
    expect(getSpecialAttendanceStatusLabel('approved')).toBe('Approved');
    expect(getSpecialAttendanceStatusLabel('rejected')).toBe('Rejected');
  });

  it('renders only own records with status badges in the UI', () => {
    const session = createAuthSession(
      {
        id: 'user-1',
        username: '1234567890',
        full_name: 'Rina User',
        role: 'user',
        nik_nip: '1234567890',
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

    const markup = renderToStaticMarkup(
      createElement(SpecialAttendanceStatusView, {
        requesterIdentity: session.profile.nikNip,
        requests: [
          {
            requester_identity: '1234567890',
            requester_name: 'Rina User',
            type: 'izin',
            selected_date: '2026-05-06',
            end_date: null,
            attendance_time: '08:00:00',
            keterangan: 'Pribadi',
            attachment_image_path: 'izin.jpg',
            attachment_url: null,
            review_status: 'pending',
            reject_reason: null,
            created_at: '2026-05-06T00:00:00.000Z',
            updated_at: '2026-05-06T00:00:00.000Z',
          },
          {
            requester_identity: '9999999999',
            requester_name: 'Pegawai Lain',
            type: 'sakit',
            selected_date: '2026-05-07',
            end_date: null,
            attendance_time: '08:00:00',
            keterangan: 'Tidak boleh tampil',
            attachment_image_path: 'sakit.jpg',
            attachment_url: null,
            review_status: 'approved',
            reject_reason: null,
            created_at: '2026-05-07T00:00:00.000Z',
            updated_at: '2026-05-07T00:00:00.000Z',
          },
          {
            requester_identity: '1234567890',
            requester_name: '',
            type: 'cuti',
            selected_date: '2026-05-08',
            end_date: null,
            attendance_time: '09:00:00',
            keterangan: 'Nama kosong',
            attachment_image_path: null,
            attachment_url: null,
            review_status: 'pending',
            reject_reason: null,
            created_at: '2026-05-08T00:00:00.000Z',
            updated_at: '2026-05-08T00:00:00.000Z',
          },
        ],
        isLoading: false,
        errorMessage: null,
        onNavigate: vi.fn(),
        onRefresh: vi.fn(),
      }),
    );

    expect(markup).toContain('Status Pengajuan Saya');
    expect(markup).toContain('Requester identity');
    expect(markup).toContain('1234567890');
    expect(markup).toContain('Pending');
    expect(markup).not.toContain('Pegawai Lain');
    // Web-consistency deviation (user-approved): user-side list shows Nama (identity),
    // mirroring the admin queue — Flutter user-side does NOT show name+identity.
    expect(markup).toContain('08:00:00 • Rina User (1234567890)');
    // Empty requester_name falls back to bare identity — no empty parens.
    expect(markup).toContain('09:00:00 • 1234567890');
    expect(markup).not.toContain('09:00:00 •  (');
  });
});
