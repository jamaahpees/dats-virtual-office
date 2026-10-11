import { describe, expect, it, vi } from 'vitest';
import type {
  SpecialAttendanceCreateRpcParams,
  SpecialAttendanceRequestRecord,
} from './contracts/specialAttendance';
import {
  computeSpecialAttendanceOverlap,
  SpecialAttendanceSubmitError,
  submitSpecialAttendanceRequests,
  validateSpecialAttendanceRange,
} from './specialAttendanceRequestFlow';
import { getSubmissionStatusTone } from './specialAttendanceRequestScreen';

describe('special attendance request flow', () => {
  it('splits a multi-day request into daily ISO dates inside the active month', () => {
    expect(
      validateSpecialAttendanceRange({
        activeMonth: '2026-05',
        startDate: '2026-05-06',
        endDate: '2026-05-08',
      }),
    ).toEqual({
      dates: ['2026-05-06', '2026-05-07', '2026-05-08'],
      endDate: '2026-05-08',
    });
  });

  it('surfaces partial overlap by separating blocked and valid dates', () => {
    expect(
      computeSpecialAttendanceOverlap(
        [
          { type: 'izin', selected_date: '2026-05-07' },
          { type: 'sakit', selected_date: '2026-05-08' },
        ],
        'izin',
        ['2026-05-06', '2026-05-07', '2026-05-08'],
      ),
    ).toEqual({
      blockedDates: ['2026-05-07'],
      validDates: ['2026-05-06', '2026-05-08'],
    });
  });

  it('continues per day when duplicate and service failures happen in the same range', async () => {
    const createdPayloads: SpecialAttendanceCreateRpcParams[] = [];
    const createRequest = vi.fn(async (payload: SpecialAttendanceCreateRpcParams): Promise<SpecialAttendanceRequestRecord> => {
      createdPayloads.push(payload);

      if (payload.p_selected_date === '2026-05-08') {
        throw new Error('gateway error');
      }

      return {
        requester_identity: payload.p_requester_identity,
        requester_name: 'Rina Pegawai',
        type: payload.p_type,
        selected_date: payload.p_selected_date,
        end_date: null,
        attendance_time: payload.p_attendance_time,
        keterangan: payload.p_keterangan,
        attachment_image_path: payload.p_attachment_image_path,
        attachment_url: payload.p_attachment_url ?? null,
        review_status: 'pending',
        reject_reason: null,
        created_at: '2026-05-06T00:00:00.000Z',
        updated_at: '2026-05-06T00:00:00.000Z',
      };
    });

    const result = await submitSpecialAttendanceRequests(
      {
        uploadAttachment: vi.fn(async ({ selectedDate }) => ({
          attachmentImagePath: `bukti-${selectedDate}.jpg`,
          attachmentUrl: `https://files.local/${selectedDate}.jpg`,
        })),
        createRequest,
      },
      {
        requesterIdentity: '1234567890',
        type: 'izin',
        attendanceTime: '08:00',
        keterangan: 'Keperluan keluarga',
        attachmentFile: new Blob(['hello'], { type: 'text/plain' }),
        attachmentFileName: 'bukti.txt',
        requesterName: 'Rina Pegawai',
        identityType: 'NIP/NIK',
        identityNumber: '1234567890',
        nikNip: '1234567890',
        username: '1234567890',
        dates: ['2026-05-06', '2026-05-08'],
        prevalidatedDuplicateDates: ['2026-05-07'],
      },
    );

    expect(createdPayloads.map((payload) => payload.p_selected_date)).toEqual([
      '2026-05-06',
      '2026-05-08',
    ]);
    expect(result).toEqual({
      submittedDates: ['2026-05-06'],
      duplicateDates: ['2026-05-07'],
      networkDates: [],
      failedDates: ['2026-05-08'],
    });
  });

  it('rejects invalid date ranges before any submission starts', () => {
    expect(() =>
      validateSpecialAttendanceRange({
        activeMonth: '2026-05',
        startDate: '2026-04-30',
      }),
    ).toThrow('Tanggal mulai harus berada di bulan aktif 2026-05.');

    expect(() =>
      validateSpecialAttendanceRange({
        activeMonth: '2026-05',
        startDate: '2026-05-08',
        endDate: '2026-05-07',
      }),
    ).toThrow('Tanggal akhir tidak boleh lebih awal dari tanggal mulai.');
  });

  it('rejects malformed attendance times before upload or RPC work begins', async () => {
    const uploadAttachment = vi.fn();
    const createRequest = vi.fn();

    await expect(
      submitSpecialAttendanceRequests(
        {
          uploadAttachment: uploadAttachment as never,
          createRequest: createRequest as never,
        },
        {
          requesterIdentity: '1234567890',
          type: 'izin',
          attendanceTime: '9',
          keterangan: 'Keperluan keluarga',
          attachmentFile: new Blob(['hello'], { type: 'image/jpeg' }),
          attachmentFileName: 'bukti.jpg',
          requesterName: 'Rina Pegawai',
          identityType: 'NIP/NIK',
          identityNumber: '1234567890',
          nikNip: '1234567890',
          username: '1234567890',
          dates: ['2026-05-06'],
        },
      ),
    ).rejects.toThrow('Jam pengajuan harus memakai format HH:MM atau HH:MM:SS.');

    expect(uploadAttachment).not.toHaveBeenCalled();
    expect(createRequest).not.toHaveBeenCalled();
  });

  it('submits every valid day with normalized attendance time on the happy path', async () => {
    const uploadAttachment = vi.fn(async ({ selectedDate }) => ({
      attachmentImagePath: `lampiran-${selectedDate}.pdf`,
      attachmentUrl: `https://files.local/${selectedDate}.pdf`,
    }));
    const createRequest = vi.fn(async (payload: SpecialAttendanceCreateRpcParams): Promise<SpecialAttendanceRequestRecord> => ({
      requester_identity: payload.p_requester_identity,
      requester_name: 'Rina Pegawai',
      type: payload.p_type,
      selected_date: payload.p_selected_date,
      end_date: null,
      attendance_time: payload.p_attendance_time,
      keterangan: payload.p_keterangan,
      attachment_image_path: payload.p_attachment_image_path,
      attachment_url: payload.p_attachment_url ?? null,
      review_status: 'pending',
      reject_reason: null,
      created_at: '2026-05-06T00:00:00.000Z',
      updated_at: '2026-05-06T00:00:00.000Z',
    }));

    const result = await submitSpecialAttendanceRequests(
      {
        uploadAttachment,
        createRequest,
      },
      {
        requesterIdentity: '1234567890',
        type: 'sakit',
        attendanceTime: '08:15',
        keterangan: 'Perawatan dokter',
        attachmentFile: new Blob(['medical-note'], { type: 'application/pdf' }),
        attachmentFileName: 'surat-dokter.pdf',
        requesterName: 'Rina Pegawai',
        identityType: 'NIP/NIK',
        identityNumber: '1234567890',
        nikNip: '1234567890',
        username: '1234567890',
        dates: ['2026-05-06', '2026-05-07'],
      },
    );

    expect(uploadAttachment).toHaveBeenNthCalledWith(
      1,
      expect.objectContaining({
        attendanceTime: '08:15:00',
        selectedDate: '2026-05-06',
      }),
    );
    expect(createRequest).toHaveBeenNthCalledWith(
      2,
      expect.objectContaining({
        p_selected_date: '2026-05-07',
        p_attendance_time: '08:15:00',
        p_attachment_image_path: 'lampiran-2026-05-07.pdf',
      }),
    );
    expect(result).toEqual({
      submittedDates: ['2026-05-06', '2026-05-07'],
      duplicateDates: [],
      networkDates: [],
      failedDates: [],
    });
    expect(getSubmissionStatusTone(result)).toBe('success');
  });

  it('marks partial overlap and network issues as warning while valid dates still proceed', async () => {
    const result = await submitSpecialAttendanceRequests(
      {
        uploadAttachment: vi.fn(async ({ selectedDate }) => {
          if (selectedDate === '2026-05-08') {
            throw new SpecialAttendanceSubmitError(
              'network-error',
              'Lampiran gagal diunggah karena koneksi sedang bermasalah.',
            );
          }

          return {
            attachmentImagePath: `bukti-${selectedDate}.jpg`,
            attachmentUrl: `https://files.local/${selectedDate}.jpg`,
          };
        }),
        createRequest: vi.fn(async (payload: SpecialAttendanceCreateRpcParams): Promise<SpecialAttendanceRequestRecord> => {
          if (payload.p_selected_date === '2026-05-07') {
            throw new SpecialAttendanceSubmitError(
              'duplicate-request',
              'Pengajuan untuk tipe dan tanggal tersebut sudah ada.',
            );
          }

          return {
            requester_identity: payload.p_requester_identity,
            requester_name: 'Rina Pegawai',
            type: payload.p_type,
            selected_date: payload.p_selected_date,
            end_date: null,
            attendance_time: payload.p_attendance_time,
            keterangan: payload.p_keterangan,
            attachment_image_path: payload.p_attachment_image_path,
            attachment_url: payload.p_attachment_url ?? null,
            review_status: 'pending',
            reject_reason: null,
            created_at: '2026-05-06T00:00:00.000Z',
            updated_at: '2026-05-06T00:00:00.000Z',
          } satisfies SpecialAttendanceRequestRecord;
        }),
      },
      {
        requesterIdentity: '1234567890',
        type: 'izin',
        attendanceTime: '08:00:00',
        keterangan: 'Keperluan keluarga',
        attachmentFile: new Blob(['hello'], { type: 'image/jpeg' }),
        attachmentFileName: 'bukti.jpg',
        requesterName: 'Rina Pegawai',
        identityType: 'NIP/NIK',
        identityNumber: '1234567890',
        nikNip: '1234567890',
        username: '1234567890',
        dates: ['2026-05-06', '2026-05-07', '2026-05-08'],
      },
    );

    expect(result).toEqual({
      submittedDates: ['2026-05-06'],
      duplicateDates: ['2026-05-07'],
      networkDates: ['2026-05-08'],
      failedDates: [],
    });
    expect(getSubmissionStatusTone(result)).toBe('warning');
  });

  it('keeps pure service failures in the error tone when nothing succeeds', () => {
    expect(
      getSubmissionStatusTone({
        submittedDates: [],
        duplicateDates: [],
        networkDates: [],
        failedDates: ['2026-05-06'],
      }),
    ).toBe('error');
  });
});
