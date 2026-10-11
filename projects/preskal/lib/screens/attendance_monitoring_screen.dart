import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models/special_attendance_request.dart';
import '../services/special_attendance_request_service.dart';
import '../utils/constants.dart';

class AttendanceMonitoringScreen extends StatefulWidget {
  const AttendanceMonitoringScreen({super.key});

  @override
  State<AttendanceMonitoringScreen> createState() =>
      _AttendanceMonitoringScreenState();
}

class _AttendanceMonitoringScreenState
    extends State<AttendanceMonitoringScreen> {
  List<Map<String, dynamic>> _history = [];
  List<SpecialAttendanceRequest> _specialRequests = [];
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _loadHistory();
  }

  Future<void> _loadHistory() async {
    final prefs = await SharedPreferences.getInstance();

    // Coba fetch dari server dulu (untuk pull-to-refresh & fresh load)
    final username = prefs.getString(kPrefUsername)?.trim() ?? '';
    final password = prefs.getString(kPrefUserPassword)?.trim() ?? '';
    final role = (prefs.getString(kPrefUserRole) ?? '').trim().toLowerCase();

    if (username.isNotEmpty && password.isNotEmpty && role != 'admin') {
      try {
        final historyResp = await Supabase.instance.client.rpc(
          'pn_get_own_attendance_history',
          params: {
            'p_username': username,
            'p_password': password,
          },
        );

        if (historyResp is List) {
          // Sukses fetch server → simpan ke lokal
          await prefs.setString(kPrefAttendanceHistory, jsonEncode(historyResp));
        }
      } catch (_) {
        // Gagal (offline / error) → tetap pakai data lokal yang ada
      }
    }

    // Baca dari lokal (baru saja di-update dari server, atau data lama)
    final raw = prefs.getString(kPrefAttendanceHistory);

    final records = <Map<String, dynamic>>[];
    if (raw != null && raw.isNotEmpty) {
      final decoded = jsonDecode(raw) as List<dynamic>;
      for (final item in decoded) {
        if (item is Map<String, dynamic>) {
          records.add(item);
        }
      }
    }

    records.sort((a, b) {
      final aTime = DateTime.tryParse((a['timestamp'] ?? '').toString());
      final bTime = DateTime.tryParse((b['timestamp'] ?? '').toString());
      if (aTime == null && bTime == null) return 0;
      if (aTime == null) return 1;
      if (bTime == null) return -1;
      return bTime.compareTo(aTime);
    });

    if (!mounted) return;
    setState(() {
      _history = records;
    });

    // Fetch special requests after history (offline-safe with try-catch)
    final specialRequests = <SpecialAttendanceRequest>[];
    try {
      final prefs = await SharedPreferences.getInstance();
      final identity = prefs.getString(kPrefProfileIdentityNumber)?.trim() ??
          prefs.getString(kPrefUsername)?.trim() ?? '';
      if (identity.isNotEmpty) {
        final service = SpecialAttendanceRequestService();
        final requests = await service.fetchUserRequests(requesterIdentity: identity);
        specialRequests.addAll(requests);
      }
    } catch (_) {
      // Offline or error → fallback to empty list
    }

    if (!mounted) return;
    setState(() {
      _specialRequests = specialRequests;
      _isLoading = false;
    });
  }

  Widget _buildSummaryCard() {
    final today = DateTime.now();
    final todayItems = _history.where((item) {
      final dt = DateTime.tryParse((item['timestamp'] ?? '').toString());
      if (dt == null) return false;
      return dt.year == today.year &&
          dt.month == today.month &&
          dt.day == today.day;
    }).toList();

    DateTime? firstIn;
    DateTime? lastOut;
    for (final item in todayItems) {
      final dt = DateTime.tryParse((item['timestamp'] ?? '').toString());
      if (dt == null) continue;
      final type = (item['attendance_type'] ?? '').toString().toLowerCase();
      if (type == 'masuk') {
        if (firstIn == null || dt.isBefore(firstIn)) firstIn = dt;
      }
      if (type == 'pulang') {
        if (lastOut == null || dt.isAfter(lastOut)) lastOut = dt;
      }
    }

    Duration? worked;
    if (firstIn != null && lastOut != null && lastOut.isAfter(firstIn)) {
      worked = lastOut.difference(firstIn);
    }

    final timeFmt = DateFormat('HH:mm');

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(20),
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFF2563EB), Color(0xFF1D4ED8), Color(0xFF1E40AF)],
        ),
        boxShadow: [
          BoxShadow(
            color: const Color(0xFF2563EB).withValues(alpha: 0.30),
            blurRadius: 20,
            offset: const Offset(0, 8),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: 0.15),
                  borderRadius: BorderRadius.circular(14),
                ),
                child: const Icon(Icons.analytics_outlined, color: Colors.white, size: 22),
              ),
              const SizedBox(width: 12),
              const Text(
                'Ringkasan Hari Ini',
                style: TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.w800,
                  fontSize: 17,
                ),
              ),
            ],
          ),
          const SizedBox(height: 20),
          Row(
            children: [
              Expanded(
                child: _summaryItem(
                  icon: Icons.login_rounded,
                  label: 'Bertugas',
                  value: firstIn != null ? timeFmt.format(firstIn) : '--:--',
                ),
              ),
              Container(
                width: 1,
                height: 48,
                color: Colors.white.withValues(alpha: 0.20),
              ),
              Expanded(
                child: _summaryItem(
                  icon: Icons.schedule_outlined,
                  label: 'Durasi Kerja',
                  value: worked != null
                      ? '${worked.inHours}j ${worked.inMinutes.remainder(60)}m'
                      : '0j 0m',
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _summaryItem({
    required IconData icon,
    required String label,
    required String value,
  }) {
    return Column(
      children: [
        Icon(icon, color: Colors.white.withValues(alpha: 0.70), size: 20),
        const SizedBox(height: 6),
        Text(
          label,
          style: TextStyle(color: Colors.white.withValues(alpha: 0.70), fontSize: 12),
        ),
        const SizedBox(height: 4),
        Text(
          value,
          style: const TextStyle(
            color: Colors.white,
            fontWeight: FontWeight.w800,
            fontSize: 22,
          ),
        ),
      ],
    );
  }

  // ── Daily Grouped View ──────────────────────────────────────────────

  /// Groups all history events by date (newest first) and renders a day card
  /// for each date.
  List<Widget> _buildDailyGroupedView() {
    // 1. Bucket events by date key "yyyy-MM-dd"
    final buckets = <String, List<Map<String, dynamic>>>{};
    for (final item in _history) {
      final dt = DateTime.tryParse((item['timestamp'] ?? '').toString());
      if (dt == null) continue;
      final key = '${dt.year}-${_two(dt.month)}-${_two(dt.day)}';
      buckets.putIfAbsent(key, () => []).add(item);
    }

    // 2. Sort keys newest first
    final sortedKeys = buckets.keys.toList()
      ..sort((a, b) => b.compareTo(a));

    // 3. Build a card per day
    return sortedKeys.map((key) {
      final date = DateTime.parse(key);
      return _buildDayCard(date, buckets[key]!);
    }).toList();
  }

  static String _two(int n) => n.toString().padLeft(2, '0');

  /// One day's attendance card: date header + completeness badge + table +
  /// optional pengajuan row.
  Widget _buildDayCard(DateTime date, List<Map<String, dynamic>> events) {
    final timeFmt = DateFormat('HH:mm');

    // Extract events by type, including photo_url
    DateTime? masukTime;
    String? masukPhoto;
    DateTime? pulangTime;
    String? pulangPhoto;
    final monTimes = <DateTime>[];
    final monPhotos = <DateTime, String>{};

    for (final e in events) {
      final dt = DateTime.tryParse((e['timestamp'] ?? '').toString());
      if (dt == null) continue;
      final type = (e['attendance_type'] ?? '').toString().toLowerCase();
      final photo = (e['photo_url'] ?? '').toString().trim();
      if (type == 'masuk') {
        if (masukTime == null) {
          masukTime = dt;
          if (photo.isNotEmpty) masukPhoto = photo;
        }
      } else if (type == 'pulang') {
        if (pulangTime == null || dt.isAfter(pulangTime)) {
          pulangTime = dt;
          pulangPhoto = photo.isNotEmpty ? photo : null;
        }
      } else if (type == 'monitoring') {
        monTimes.add(dt);
        if (photo.isNotEmpty) monPhotos[dt] = photo;
      }
    }
    monTimes.sort();

    // Mon1..Mon4 (earliest → latest)
    final mon1 = monTimes.isNotEmpty ? monTimes[0] : null;
    final mon2 = monTimes.length > 1 ? monTimes[1] : null;
    final mon3 = monTimes.length > 2 ? monTimes[2] : null;
    final mon4 = monTimes.length > 3 ? monTimes[3] : null;

    // Photo URLs per slot
    final mon1Photo = mon1 != null ? monPhotos[mon1] : null;
    final mon2Photo = mon2 != null ? monPhotos[mon2] : null;
    final mon3Photo = mon3 != null ? monPhotos[mon3] : null;
    final mon4Photo = mon4 != null ? monPhotos[mon4] : null;

    // Find special request for this date (handle endDate range)
    SpecialAttendanceRequest? dayRequest;
    for (final r in _specialRequests) {
      final start = DateTime(r.selectedDate.year, r.selectedDate.month, r.selectedDate.day);
      final end = r.endDate != null
          ? DateTime(r.endDate!.year, r.endDate!.month, r.endDate!.day)
          : start;
      final check = DateTime(date.year, date.month, date.day);
      if (!check.isBefore(start) && !check.isAfter(end)) {
        dayRequest = r;
        break;
      }
    }

    // Completeness
    final hasApproved = dayRequest != null &&
        dayRequest.reviewStatus == SpecialAttendanceReviewStatus.approved;
    final isComplete = masukTime != null && pulangTime != null && monTimes.isNotEmpty;
    final isPartial = masukTime != null || pulangTime != null || monTimes.isNotEmpty;

    String badgeLabel;
    Color badgeBg;
    Color badgeFg;
    IconData badgeIcon;
    if (hasApproved) {
      badgeLabel = 'Pengajuan';
      badgeBg = const Color(0xFF2563EB).withValues(alpha: 0.10);
      badgeFg = const Color(0xFF2563EB);
      badgeIcon = Icons.assignment_turned_in_outlined;
    } else if (isComplete) {
      badgeLabel = 'Lengkap';
      badgeBg = const Color(0xFF059669).withValues(alpha: 0.10);
      badgeFg = const Color(0xFF059669);
      badgeIcon = Icons.check_circle_outline;
    } else if (isPartial) {
      badgeLabel = 'Tidak Lengkap';
      badgeBg = const Color(0xFFF59E0B).withValues(alpha: 0.10);
      badgeFg = const Color(0xFFF59E0B);
      badgeIcon = Icons.warning_amber_outlined;
    } else {
      badgeLabel = 'Tidak Lengkap';
      badgeBg = const Color(0xFFF59E0B).withValues(alpha: 0.10);
      badgeFg = const Color(0xFFF59E0B);
      badgeIcon = Icons.warning_amber_outlined;
    }

    final dayLabel = DateFormat('EEEE, dd MMMM yyyy').format(date);

    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: const Color(0xFFE5E7EB), width: 0.5),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // ── Date header row ──
          Row(
            children: [
              Expanded(
                child: Text(
                  dayLabel,
                  style: const TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 13,
                    color: Color(0xFF111827),
                  ),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: badgeBg,
                  borderRadius: BorderRadius.circular(6),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(badgeIcon, size: 13, color: badgeFg),
                    const SizedBox(width: 4),
                    Text(
                      badgeLabel,
                      style: TextStyle(
                        color: badgeFg,
                        fontWeight: FontWeight.w700,
                        fontSize: 10,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),

          // ── Table header ──
          _tableRow(
            labels: ['Masuk', 'Mon1', 'Mon2', 'Mon3', 'Mon4', 'Pulang'],
            subLabels: [
              '',
              '07:30-11:00',
              '11:00-13:00',
              '13:00-15:00',
              '15:00-24:00',
              '',
            ],
            values: [
              masukTime, mon1, mon2, mon3, mon4, pulangTime,
            ],
            colors: [
              const Color(0xFF059669),
              const Color(0xFF0D9488),
              const Color(0xFF0D9488),
              const Color(0xFF0D9488),
              const Color(0xFF0D9488),
              const Color(0xFF2563EB),
            ],
            photoUrls: [
              masukPhoto, mon1Photo, mon2Photo, mon3Photo, mon4Photo, pulangPhoto,
            ],
            timeFmt: timeFmt,
          ),

          // ── Pengajuan row ──
          if (dayRequest != null) ...[
            const SizedBox(height: 8),
            _buildPengajuanRow(dayRequest),
          ],
        ],
      ),
    );
  }

  /// 6-column table: header row + optional subheader row + value row + optional photo button row.
  Widget _tableRow({
    required List<String> labels,
    required List<DateTime?> values,
    required List<Color> colors,
    required List<String?> photoUrls,
    required DateFormat timeFmt,
    List<String?> subLabels = const [
      '',
      '07:30-11:00',
      '11:00-13:00',
      '13:00-15:00',
      '15:00-24:00',
      '',
    ],
  }) {
    final hasAnyPhoto = photoUrls.any((u) => u != null && u.isNotEmpty);
    final hasAnySubLabel = subLabels.any((s) => s != null && s.isNotEmpty);

    return Column(
      children: [
        // Header
        Row(
          children: List.generate(labels.length, (i) {
            return Expanded(
              child: Text(
                labels[i],
                textAlign: TextAlign.center,
                style: const TextStyle(
                  fontSize: 9,
                  fontWeight: FontWeight.w600,
                  color: Color(0xFF9CA3AF),
                ),
              ),
            );
          }),
        ),
        // Subheader: jam window tiap kolom (hanya kalau ada yang terisi)
        if (hasAnySubLabel) ...[
          const SizedBox(height: 2),
          Row(
            children: List.generate(subLabels.length, (i) {
              final sub = subLabels[i];
              return Expanded(
                child: (sub != null && sub.isNotEmpty)
                    ? Text(
                        sub,
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                          fontSize: 7,
                          fontWeight: FontWeight.w500,
                          color: Color(0xFFB0B7C3),
                        ),
                      )
                    : const SizedBox.shrink(),
              );
            }),
          ),
        ],
        const SizedBox(height: 4),
        // Values
        Row(
          children: List.generate(values.length, (i) {
            final v = values[i];
            final c = colors[i];
            return Expanded(
              child: Text(
                v != null ? timeFmt.format(v) : '–',
                textAlign: TextAlign.center,
                style: TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w700,
                  color: v != null ? c : const Color(0xFF9CA3AF),
                ),
              ),
            );
          }),
        ),
        // Photo buttons row — only shown if at least one slot has a photo
        if (hasAnyPhoto) ...[
          const SizedBox(height: 6),
          Row(
            children: List.generate(photoUrls.length, (i) {
              final url = photoUrls[i];
              final c = colors[i];
              return Expanded(
                child: url != null && url.isNotEmpty
                    ? GestureDetector(
                        behavior: HitTestBehavior.opaque,
                        onTap: () async {
                          // Pattern matches dashboard "Aturan Disiplin Pegawai" link:
                          // LaunchMode.externalApplication → Android intent resolution
                          // will prefer Google Drive app when installed.
                          final uri = Uri.tryParse(url);
                          if (uri == null) {
                            if (mounted) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(content: Text('URL foto tidak valid')),
                              );
                            }
                            return;
                          }
                          final ok = await launchUrl(
                            uri,
                            mode: LaunchMode.externalApplication,
                          );
                          if (!ok && mounted) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(content: Text('Gagal membuka tautan')),
                            );
                          }
                        },
                        child: Center(
                          child: Container(
                            padding: const EdgeInsets.all(3),
                            decoration: BoxDecoration(
                              color: c.withValues(alpha: 0.12),
                              borderRadius: BorderRadius.circular(4),
                            ),
                            child: Icon(
                              Icons.photo_camera_outlined,
                              size: 13,
                              color: c,
                            ),
                          ),
                        ),
                      )
                    : const SizedBox.shrink(),
              );
            }),
          ),
        ],
      ],
    );
  }

  /// Pengajuan row showing special request type + status badge.
  Widget _buildPengajuanRow(SpecialAttendanceRequest req) {
    final typeLabel = req.type == SpecialAttendanceType.izin
        ? 'Izin'
        : req.type == SpecialAttendanceType.sakit
            ? 'Sakit'
            : 'Cuti';

    final typeIcon = req.type == SpecialAttendanceType.izin
        ? Icons.assignment_outlined
        : req.type == SpecialAttendanceType.sakit
            ? Icons.local_hospital_outlined
            : Icons.beach_access_outlined;

    Color statusColor;
    String statusLabel;
    if (req.reviewStatus == SpecialAttendanceReviewStatus.approved) {
      statusColor = const Color(0xFF059669);
      statusLabel = 'Disetujui';
    } else if (req.reviewStatus == SpecialAttendanceReviewStatus.rejected) {
      statusColor = const Color(0xFFEF4444);
      statusLabel = 'Ditolak';
    } else {
      statusColor = const Color(0xFFF59E0B);
      statusLabel = 'Pending';
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: const Color(0xFFF9FAFB),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Row(
        children: [
          Icon(typeIcon, size: 14, color: const Color(0xFF6B7280)),
          const SizedBox(width: 6),
          Text(
            typeLabel,
            style: const TextStyle(
              fontWeight: FontWeight.w600,
              fontSize: 11,
              color: Color(0xFF374151),
            ),
          ),
          const Spacer(),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
            decoration: BoxDecoration(
              color: statusColor.withValues(alpha: 0.10),
              borderRadius: BorderRadius.circular(4),
            ),
            child: Text(
              statusLabel,
              style: TextStyle(
                color: statusColor,
                fontWeight: FontWeight.w700,
                fontSize: 9,
              ),
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Absen Monitoring')),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _loadHistory,
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  _buildSummaryCard(),
                  const SizedBox(height: 20),
                  Padding(
                    padding: const EdgeInsets.only(left: 4),
                    child: Text(
                      'RIWAYAT ABSENSI',
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                        color: const Color(0xFF6B7280),
                        letterSpacing: 0.5,
                      ),
                    ),
                  ),
                  const SizedBox(height: 10),
                  if (_history.isEmpty)
                    Container(
                      width: double.infinity,
                      padding: const EdgeInsets.all(32),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(color: const Color(0xFFE5E7EB), width: 0.5),
                      ),
                      child: Column(
                        children: [
                          Container(
                            width: 56,
                            height: 56,
                            decoration: BoxDecoration(
                              color: const Color(0xFFF3F4F6),
                              borderRadius: BorderRadius.circular(16),
                            ),
                            child: const Icon(Icons.history_outlined, size: 28, color: Color(0xFF9CA3AF)),
                          ),
                          const SizedBox(height: 12),
                          const Text(
                            'Belum ada data absensi',
                            style: TextStyle(
                              color: Color(0xFF6B7280),
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ],
                      ),
                    )
                  else
                    ..._buildDailyGroupedView(),
                ],
              ),
            ),
    );
  }
}
