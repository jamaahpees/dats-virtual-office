// Logic untuk window Mon1..Mon4, sama di-camera gate dan tabel riwayat.

class MonitoringScheduler {
  const MonitoringScheduler._();

  // Jam target Mon1..Mon4 (hardcoded, derived from kMonitoringIntervalHours).
  // Mon1 09:00, Mon2 11:00, Mon3 13:00, Mon4 15:00.
  static const List<int> _targetHours = [9, 11, 13, 15];

  // Batas awal window Mon1 (07:30). Sebelum jam ini bukan slot Mon.
  static const int _mon1StartMinutes = 7 * 60 + 30; // 07:30

  // Window assignment.
  // Mon1: [07:30, 11:00)
  // Mon2: [11:00, 13:00)
  // Mon3: [13:00, 15:00)
  // Mon4: [15:00, 00:00)
  // Return -1 kalau sebelum 07:30 (di luar semua window Mon).
  static int slotForTime(DateTime t) {
    final minutes = t.hour * 60 + t.minute;
    if (minutes < _mon1StartMinutes) return -1;
    if (minutes < 11 * 60) return 0;
    if (minutes < 13 * 60) return 1;
    if (minutes < 15 * 60) return 2;
    return 3;
  }

  // Backward-compatible helper: window assignment by jam saja (00:00-10:59 = Mon1).
  static int slotForHour(int hour) {
    if (hour < 7) return -1;
    if (hour < 11) return 0;
    if (hour < 13) return 1;
    if (hour < 15) return 2;
    return 3;
  }

  // Total monitoring event hari ini, dirangkum ke monSlots[0..3].
  // Event di luar semua window (sebelum 07:30) diabaikan.
  static Map<int, DateTime> summarizeSlots(Iterable<DateTime> monTimes) {
    final slots = <int, DateTime>{};
    for (final t in monTimes) {
      final slot = slotForTime(t);
      if (slot < 0) continue;
      slots.putIfAbsent(slot, () => t);
    }
    return slots;
  }

  // Jam target slot tertentu (0..3). 0=09:00, 1=11:00, dst.
  static int targetHourForSlot(int slot) {
    if (slot < 0 || slot >= _targetHours.length) return 0;
    return _targetHours[slot];
  }

  // Label slot (Mon1..Mon4).
  static String slotLabel(int slot) => 'Mon${slot + 1}';

  // Label jam target (HH:mm).
  static String targetTimeLabel(int slot) {
    final h = targetHourForSlot(slot);
    return '${h.toString().padLeft(2, '0')}:00';
  }

  // Slot berikutnya yang BELUM terisi (slot 0..3).
  // Return null kalau semua 4 slot sudah penuh.
  static int? nextEmptySlot(Map<int, DateTime> summary) {
    for (var i = 0; i < 4; i++) {
      if (!summary.containsKey(i)) return i;
    }
    return null;
  }

  // Apakah slot ini masih valid sesuai jam sekarang + window logic.
  // True kalau jam `now` masuk window slot tsb.
  static bool isSlotCurrentWindow(int slot, DateTime now) {
    return slotForHour(now.hour) == slot;
  }

  // Result validasi sebelum user masuk camera mode monitoring.
  static MonitoringGateResult validateBeforeCapture({
    required DateTime now,
    required Map<int, DateTime> todaysSummary,
  }) {
    final currentSlot = slotForTime(now);

    if (currentSlot < 0) {
      // Sebelum 07:30 → belum waktunya monitoring.
      return MonitoringGateResult(
        allowed: false,
        slot: -1,
        message:
            'Absen Monitoring belum dibuka. Silakan mulai pukul 07:30 '
            '(Mon1) atau setelahnya.',
      );
    }

    final filled = todaysSummary[currentSlot] != null;

    if (filled) {
      // Slot ini udah keisi → reject, suruh ke slot berikutnya.
      final next = nextEmptySlot(todaysSummary);
      if (next == null) {
        return MonitoringGateResult.allFilled();
      }
      return MonitoringGateResult.slotAlreadyFilled(
        slot: currentSlot,
        filledAt: todaysSummary[currentSlot]!,
        nextSlot: next,
      );
    }

    // Slot kosong, boleh absen.
    return MonitoringGateResult.allowed(slot: currentSlot);
  }
}

class MonitoringGateResult {
  final bool allowed;
  final int slot;
  final DateTime? filledAt;
  final int? nextEmptySlot;
  final String? message;

  const MonitoringGateResult({
    required this.allowed,
    required this.slot,
    this.filledAt,
    this.nextEmptySlot,
    this.message,
  });

  /// Derived result: user may proceed (slot is empty).
  factory MonitoringGateResult.allowed({required int slot}) =>
      MonitoringGateResult(allowed: true, slot: slot);

  /// Derived result: this slot already filled; suggest next empty slot.
  factory MonitoringGateResult.slotAlreadyFilled({
    required int slot,
    required DateTime filledAt,
    required int nextSlot,
  }) {
    final slotName = MonitoringScheduler.slotLabel(slot);
    final timeStr = _fmt(filledAt);
    final nextName = MonitoringScheduler.slotLabel(nextSlot);
    final nextTime = MonitoringScheduler.targetTimeLabel(nextSlot);
    return MonitoringGateResult(
      allowed: false,
      slot: slot,
      filledAt: filledAt,
      nextEmptySlot: nextSlot,
      message:
          '$slotName sudah terisi pada jam $timeStr. '
          'Silakan absen $nextName di jam $nextTime.',
    );
  }

  /// Derived result: all 4 slots are full.
  factory MonitoringGateResult.allFilled() => MonitoringGateResult(
        allowed: false,
        slot: 3,
        nextEmptySlot: null,
        message:
            'Semua slot monitoring hari ini (Mon1-Mon4) sudah terisi. '
            'Tidak bisa absen lagi.',
      );

  static String _fmt(DateTime t) {
    String two(int n) => n.toString().padLeft(2, '0');
    return '${two(t.hour)}:${two(t.minute)}';
  }
}
