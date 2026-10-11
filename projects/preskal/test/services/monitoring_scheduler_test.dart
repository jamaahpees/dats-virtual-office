import 'package:aplikasiabsensi/services/monitoring_scheduler.dart';
import 'package:flutter_test/flutter_test.dart';

DateTime _at(int hour, int minute, [int day = 6]) =>
    DateTime(2026, 8, day, hour, minute);

void main() {
  group('MonitoringScheduler.slotForTime', () {
    test('07:30 - 10:59 masuk Mon1', () {
      expect(MonitoringScheduler.slotForTime(_at(7, 30)), 0);
      expect(MonitoringScheduler.slotForTime(_at(9, 0)), 0);
      expect(MonitoringScheduler.slotForTime(_at(10, 59)), 0);
    });

    test('sebelum 07:30 bukan slot Mon (-1)', () {
      expect(MonitoringScheduler.slotForTime(_at(7, 29)), -1);
      expect(MonitoringScheduler.slotForTime(_at(6, 0)), -1);
      expect(MonitoringScheduler.slotForTime(_at(0, 0)), -1);
    });

    test('11:00 - 12:59 masuk Mon2', () {
      expect(MonitoringScheduler.slotForTime(_at(11, 0)), 1);
      expect(MonitoringScheduler.slotForTime(_at(12, 59)), 1);
    });

    test('13:00 - 14:59 masuk Mon3', () {
      expect(MonitoringScheduler.slotForTime(_at(13, 0)), 2);
      expect(MonitoringScheduler.slotForTime(_at(14, 59)), 2);
    });

    test('15:00 ke atas masuk Mon4', () {
      expect(MonitoringScheduler.slotForTime(_at(15, 0)), 3);
      expect(MonitoringScheduler.slotForTime(_at(16, 30)), 3);
      expect(MonitoringScheduler.slotForTime(_at(23, 59)), 3);
    });
  });

  group('MonitoringScheduler.summarizeSlots', () {
    test('3 event beda window -> Mon1, Mon3, Mon4 terisi; Mon2 kosong', () {
      final summary = MonitoringScheduler.summarizeSlots([
        _at(9, 30), // Mon1
        _at(13, 30), // Mon3
        _at(16, 0), // Mon4
      ]);

      expect(summary[0], _at(9, 30));
      expect(summary.containsKey(1), isFalse); // Mon2 kosong
      expect(summary[2], _at(13, 30));
      expect(summary[3], _at(16, 0));
    });

    test('event sebelum 07:30 diabaikan', () {
      final summary = MonitoringScheduler.summarizeSlots([
        _at(6, 0), // di luar window
        _at(9, 0), // Mon1
      ]);

      expect(summary.length, 1);
      expect(summary[0], _at(9, 0));
    });

    test('2 event dalam window yang sama -> paling awal', () {
      final summary = MonitoringScheduler.summarizeSlots([
        _at(9, 10),
        _at(10, 40),
      ]);

      expect(summary[0], _at(9, 10));
    });

    test('4 event -> semua slot terisi', () {
      final summary = MonitoringScheduler.summarizeSlots([
        _at(9, 0),
        _at(11, 5),
        _at(13, 10),
        _at(15, 15),
      ]);

      expect(summary.length, 4);
      expect(summary.keys.toSet(), {0, 1, 2, 3});
    });
  });

  group('MonitoringScheduler.validateBeforeCapture', () {
    test('slot kosong -> allowed', () {
      final result = MonitoringScheduler.validateBeforeCapture(
        now: _at(9, 30),
        todaysSummary: {},
      );

      expect(result.allowed, isTrue);
      expect(result.slot, 0);
    });

    test('Mon1 sudah terisi -> reject, suruh Mon2 jam 11:00', () {
      final result = MonitoringScheduler.validateBeforeCapture(
        now: _at(9, 30),
        todaysSummary: {0: _at(9, 15)},
      );

      expect(result.allowed, isFalse);
      expect(result.slot, 0);
      expect(result.message, contains('Mon1 sudah terisi pada jam 09:15'));
      expect(result.message, contains('Silakan absen Mon2 di jam 11:00'));
    });

    test('Mon2 sudah terisi -> reject, suruh Mon3 jam 13:00', () {
      final result = MonitoringScheduler.validateBeforeCapture(
        now: _at(12, 30),
        todaysSummary: {0: _at(9, 0), 1: _at(11, 10)},
      );

      expect(result.allowed, isFalse);
      expect(result.message, contains('Mon2 sudah terisi pada jam 11:10'));
      expect(result.message, contains('Silakan absen Mon3 di jam 13:00'));
    });

    test('semua slot penuh -> reject all-filled', () {
      final result = MonitoringScheduler.validateBeforeCapture(
        now: _at(16, 0),
        todaysSummary: {
          0: _at(9, 0),
          1: _at(11, 0),
          2: _at(13, 0),
          3: _at(15, 0),
        },
      );

      expect(result.allowed, isFalse);
      expect(result.message, contains('Semua slot monitoring hari ini'));
    });

    test('sebelum 07:30 -> reject, belum dibuka', () {
      final result = MonitoringScheduler.validateBeforeCapture(
        now: _at(6, 45),
        todaysSummary: {},
      );

      expect(result.allowed, isFalse);
      expect(result.message, contains('belum dibuka'));
    });

    test('Mon1 kosong tapi sekarang jam 10:00 -> allowed (window Mon1)', () {
      final result = MonitoringScheduler.validateBeforeCapture(
        now: _at(10, 0),
        todaysSummary: {},
      );

      expect(result.allowed, isTrue);
      expect(result.slot, 0);
    });
  });

  group('MonitoringScheduler label helpers', () {
    test('slotLabel', () {
      expect(MonitoringScheduler.slotLabel(0), 'Mon1');
      expect(MonitoringScheduler.slotLabel(3), 'Mon4');
    });

    test('targetTimeLabel', () {
      expect(MonitoringScheduler.targetTimeLabel(0), '09:00');
      expect(MonitoringScheduler.targetTimeLabel(1), '11:00');
      expect(MonitoringScheduler.targetTimeLabel(2), '13:00');
      expect(MonitoringScheduler.targetTimeLabel(3), '15:00');
    });
  });
}
