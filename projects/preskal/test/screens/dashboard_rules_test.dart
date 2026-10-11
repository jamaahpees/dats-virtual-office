import 'package:aplikasiabsensi/screens/dashboard_screen.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('masuk is blocked before 04:00', () {
    final result = validateEarliestCheckIn(
      requestedType: 'masuk',
      now: DateTime(2026, 4, 4, 3, 59),
      isTesterUser: false,
    );

    expect(result, 'Absen masuk paling cepat diizinkan mulai jam 04:00.');
  });

  test('masuk at 04:00 is allowed', () {
    final result = validateEarliestCheckIn(
      requestedType: 'masuk',
      now: DateTime(2026, 4, 4, 4, 0),
      isTesterUser: false,
    );

    expect(result, isNull);
  });

  test('pulang is blocked after 00:01 as next day session', () {
    final result = validatePulangMidnightCutoff(
      requestedType: 'pulang',
      now: DateTime(2026, 4, 4, 0, 1),
      lastTime: DateTime(2026, 4, 3, 17, 30),
      lastType: 'masuk',
      isTesterUser: false,
    );

    expect(
      result,
      'Batas absen pulang hari sebelumnya maksimal jam 00:00. Mulai 00:01 sudah masuk hari berikutnya.',
    );
  });

  test('pulang same day is not blocked by midnight cutoff', () {
    final result = validatePulangMidnightCutoff(
      requestedType: 'pulang',
      now: DateTime(2026, 4, 3, 18, 0),
      lastTime: DateTime(2026, 4, 3, 8, 0),
      lastType: 'masuk',
      isTesterUser: false,
    );

    expect(result, isNull);
  });

  test('pulang before separator shows warning guard', () {
    final shouldWarn = shouldWarnEarlyPulang(
      requestedType: 'pulang',
      now: DateTime(2026, 4, 3, 15, 0),
      isTesterUser: false,
    );

    expect(shouldWarn, isTrue);
  });

  test('monitoring before separator does not show warning guard', () {
    final shouldWarn = shouldWarnEarlyPulang(
      requestedType: 'monitoring',
      now: DateTime(2026, 4, 3, 15, 0),
      isTesterUser: false,
    );

    expect(shouldWarn, isFalse);
  });

  test('pulang at 16:00 does not show warning guard', () {
    final shouldWarn = shouldWarnEarlyPulang(
      requestedType: 'pulang',
      now: DateTime(2026, 4, 3, 16, 0),
      isTesterUser: false,
    );

    expect(shouldWarn, isFalse);
  });

  test('pulang before separator is blocked without confirmation', () {
    final result = validateAttendanceTimeWindow(
      requestedType: 'pulang',
      now: DateTime(2026, 4, 3, 9, 0),
      isTesterUser: false,
    );

    expect(result, 'Sekarang masih jam datang. Silakan pilih Absen Datang.');
  });

  test('pulang before separator is allowed after confirmation', () {
    final result = validateAttendanceTimeWindow(
      requestedType: 'pulang',
      now: DateTime(2026, 4, 3, 9, 0),
      isTesterUser: false,
      allowEarlyPulang: true,
    );

    expect(result, isNull);
  });
}
