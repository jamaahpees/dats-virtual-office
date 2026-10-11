import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models/special_attendance_request.dart';
import '../services/special_attendance_request_service.dart';
import '../utils/constants.dart';

class SpecialAttendanceStatusScreen extends StatefulWidget {
  const SpecialAttendanceStatusScreen({
    super.key,
    SpecialAttendanceRequestService? service,
    Future<SharedPreferences> Function()? sharedPreferencesLoader,
    Future<bool> Function(Uri uri)? openAttachment,
  }) : _service = service,
       _sharedPreferencesLoader = sharedPreferencesLoader,
       _openAttachment = openAttachment;

  final SpecialAttendanceRequestService? _service;
  final Future<SharedPreferences> Function()? _sharedPreferencesLoader;
  final Future<bool> Function(Uri uri)? _openAttachment;

  @override
  State<SpecialAttendanceStatusScreen> createState() =>
      _SpecialAttendanceStatusScreenState();
}

class _SpecialAttendanceStatusScreenState
    extends State<SpecialAttendanceStatusScreen> {
  late final SpecialAttendanceRequestService _service;
  late final Future<SharedPreferences> Function() _sharedPreferencesLoader;
  late final Future<bool> Function(Uri uri) _openAttachmentLauncher;

  bool _isLoading = true;
  bool _isDeleting = false;
  List<SpecialAttendanceRequest> _requests = const <SpecialAttendanceRequest>[];

  @override
  void initState() {
    super.initState();
    _service = widget._service ?? SpecialAttendanceRequestService();
    _sharedPreferencesLoader =
        widget._sharedPreferencesLoader ?? SharedPreferences.getInstance;
    _openAttachmentLauncher =
        widget._openAttachment ??
        ((uri) => launchUrl(uri, mode: LaunchMode.externalApplication));
    _refreshRequests();
  }

  void _showSnackBar(String message) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  Uri? _resolveAttachmentUri(SpecialAttendanceRequest request) {
    final rawUrl = request.attachmentUrl?.trim();
    if (rawUrl != null && rawUrl.isNotEmpty) {
      final uri = Uri.tryParse(rawUrl);
      if (uri != null && uri.hasScheme) {
        return uri;
      }
    }

    final localPath = request.attachmentImagePath.trim();
    if (localPath.isNotEmpty) {
      return Uri.file(localPath);
    }

    return null;
  }

  Future<void> _handleOpenAttachment(SpecialAttendanceRequest request) async {
    final uri = _resolveAttachmentUri(request);
    if (uri == null) {
      _showSnackBar('Lampiran tidak tersedia untuk pengajuan ini.');
      return;
    }

    final didOpen = await _openAttachmentLauncher(uri);
    if (!mounted) return;
    if (!didOpen) {
      _showSnackBar('Gagal membuka lampiran.');
    }
  }

  Future<void> _refreshRequests() async {
    setState(() => _isLoading = true);
    try {
      final prefs = await _sharedPreferencesLoader();
      final requesterIdentity =
          prefs.getString(kPrefProfileIdentityNumber)?.trim() ??
          prefs.getString(kPrefUsername)?.trim();
      final requests = await _service.fetchUserRequests(
        requesterIdentity: requesterIdentity,
      );

      if (!mounted) return;
      setState(() => _requests = _sortRequests(requests));
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(
          SnackBar(content: Text('Gagal memuat status pengajuan: $error')),
        );
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  List<SpecialAttendanceRequest> _sortRequests(
    List<SpecialAttendanceRequest> requests,
  ) {
    final sorted = [...requests];
    sorted.sort((left, right) => right.createdAt.compareTo(left.createdAt));
    return sorted;
  }

  String _typeLabel(SpecialAttendanceType type) {
    switch (type) {
      case SpecialAttendanceType.izin:
        return 'Izin';
      case SpecialAttendanceType.sakit:
        return 'Sakit';
      case SpecialAttendanceType.cuti:
        return 'Cuti';
    }
  }

  String _statusLabel(SpecialAttendanceReviewStatus status) {
    switch (status) {
      case SpecialAttendanceReviewStatus.pending:
        return 'Pending';
      case SpecialAttendanceReviewStatus.approved:
        return 'Approved';
      case SpecialAttendanceReviewStatus.rejected:
        return 'Rejected';
    }
  }

  Color _statusColor(SpecialAttendanceReviewStatus status) {
    switch (status) {
      case SpecialAttendanceReviewStatus.pending:
        return Colors.amber.shade700;
      case SpecialAttendanceReviewStatus.approved:
        return Colors.green.shade700;
      case SpecialAttendanceReviewStatus.rejected:
        return Colors.red.shade700;
    }
  }

  IconData _typeIcon(SpecialAttendanceType type) {
    switch (type) {
      case SpecialAttendanceType.izin:
        return Icons.assignment_outlined;
      case SpecialAttendanceType.sakit:
        return Icons.local_hospital_outlined;
      case SpecialAttendanceType.cuti:
        return Icons.beach_access_outlined;
    }
  }

  Widget _buildSummaryCard() {
    final pendingCount = _requests
        .where(
          (request) =>
              request.reviewStatus == SpecialAttendanceReviewStatus.pending,
        )
        .length;
    final approvedCount = _requests
        .where(
          (request) =>
              request.reviewStatus == SpecialAttendanceReviewStatus.approved,
        )
        .length;
    final rejectedCount = _requests
        .where(
          (request) =>
              request.reviewStatus == SpecialAttendanceReviewStatus.rejected,
        )
        .length;

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(20),
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFF4F46E5), Color(0xFF6366F1), Color(0xFF7C3AED)],
        ),
        boxShadow: [
          BoxShadow(
            color: const Color(0xFF4F46E5).withValues(alpha: 0.30),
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
                child: const Icon(Icons.assignment_outlined, color: Colors.white, size: 22),
              ),
              const SizedBox(width: 12),
              const Expanded(
                child: Text(
                  'Status Pengajuan Khusus',
                  style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w800,
                    fontSize: 17,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            'Pantau izin, sakit, dan cuti Anda.',
            style: TextStyle(color: Colors.white.withValues(alpha: 0.75), fontSize: 13),
          ),
          const SizedBox(height: 16),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              _summaryChip('Total', _requests.length),
              _summaryChip('Pending', pendingCount),
              _summaryChip('Approved', approvedCount),
              _summaryChip('Rejected', rejectedCount),
            ],
          ),
        ],
      ),
    );
  }

  Widget _summaryChip(String label, int count) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: Colors.white.withValues(alpha: 0.18)),
      ),
      child: Text(
        '$label · $count',
        style: const TextStyle(
          color: Colors.white,
          fontWeight: FontWeight.w700,
          fontSize: 12,
        ),
      ),
    );
  }

  Widget _buildStatusChip(SpecialAttendanceReviewStatus status) {
    final color = _statusColor(status);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.10),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Text(
        _statusLabel(status),
        style: TextStyle(color: color, fontWeight: FontWeight.w700, fontSize: 11),
      ),
    );
  }

  Future<void> _deletePendingRequest(SpecialAttendanceRequest request) async {
    final confirmed =
        await showDialog<bool>(
          context: context,
          builder: (context) {
            return AlertDialog(
              title: const Text('Hapus pengajuan pending?'),
              content: const Text(
                'Pengajuan pending akan dihapus agar Anda bisa mengirim ulang lampiran yang sudah diperbaiki.',
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.of(context).pop(false),
                  child: const Text('Batal'),
                ),
                FilledButton(
                  onPressed: () => Navigator.of(context).pop(true),
                  child: const Text('Hapus'),
                ),
              ],
            );
          },
        ) ??
        false;

    if (!confirmed) {
      return;
    }

    setState(() => _isDeleting = true);
    try {
      final deletedRequest = await _service.deletePendingRequest(request);

      if (!mounted) return;
      setState(() {
        _requests = _sortRequests(
          _requests
              .where((item) => item.uniqueKey != deletedRequest.uniqueKey)
              .toList(),
        );
      });
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(
          const SnackBar(
            content: Text(
              'Pengajuan pending dihapus. Silakan ajukan ulang dengan lampiran yang sudah diperbaiki.',
            ),
          ),
        );
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(
          SnackBar(content: Text('Gagal menghapus pengajuan pending: $error')),
        );
    } finally {
      if (mounted) {
        setState(() => _isDeleting = false);
      }
    }
  }

  Widget _buildRequestCard(SpecialAttendanceRequest request) {
    final statusColor = _statusColor(request.reviewStatus);

    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: const Color(0xFFE5E7EB), width: 0.5),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: statusColor.withValues(alpha: 0.10),
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Icon(_typeIcon(request.type), color: statusColor, size: 22),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      _typeLabel(request.type),
                      style: const TextStyle(
                        fontWeight: FontWeight.w700,
                        fontSize: 15,
                        color: Color(0xFF111827),
                      ),
                    ),
                    const SizedBox(height: 4),
                    if (request.endDate != null)
                      Text(
                        '${DateFormat('dd MMM yyyy').format(request.selectedDate)} - ${DateFormat('dd MMM yyyy').format(request.endDate!)} (${request.dayCount} hari)',
                        style: const TextStyle(fontSize: 12, color: Color(0xFF6B7280)),
                      )
                    else
                      Text(
                        DateFormat('EEEE, dd MMMM yyyy').format(request.selectedDate),
                        style: const TextStyle(fontSize: 12, color: Color(0xFF6B7280)),
                      ),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              _buildStatusChip(request.reviewStatus),
            ],
          ),
          const SizedBox(height: 14),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: const Color(0xFFF9FAFB),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _buildDetailItem(Icons.schedule_outlined, 'Diajukan', DateFormat('dd MMM yyyy HH:mm').format(request.createdAt)),
                const SizedBox(height: 6),
                _buildDetailItem(
                  Icons.person_outline,
                  'Nama',
                  request.requesterName != null && request.requesterName!.isNotEmpty
                      ? request.requesterName!
                      : request.requesterIdentity,
                ),
                const SizedBox(height: 6),
                _buildDetailItem(Icons.access_time_outlined, 'Jam', request.attendanceTime),
                if (request.keterangan != null) ...[
                  const SizedBox(height: 6),
                  _buildDetailItem(Icons.notes_outlined, 'Keterangan', request.keterangan!),
                ],
              ],
            ),
          ),
          if (request.reviewStatus ==
                  SpecialAttendanceReviewStatus.rejected &&
              request.rejectReason != null) ...[
            const SizedBox(height: 12),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: const Color(0xFFFEE2E2),
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: const Color(0xFFFCA5A5), width: 0.5),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Alasan penolakan',
                    style: TextStyle(
                      color: Color(0xFFDC2626),
                      fontWeight: FontWeight.w700,
                      fontSize: 12,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    request.rejectReason!,
                    style: const TextStyle(color: Color(0xFFDC2626), fontSize: 13),
                  ),
                ],
              ),
            ),
          ],
          const SizedBox(height: 12),
          Align(
            alignment: Alignment.centerRight,
            child: Wrap(
              spacing: 8,
              children: [
                TextButton.icon(
                  onPressed: () => _handleOpenAttachment(request),
                  icon: const Icon(Icons.attach_file_outlined, size: 18),
                  label: const Text('Lihat lampiran'),
                ),
                if (request.reviewStatus == SpecialAttendanceReviewStatus.pending)
                  TextButton.icon(
                    onPressed: _isDeleting
                        ? null
                        : () => _deletePendingRequest(request),
                    icon: const Icon(Icons.delete_outline, size: 18),
                    label: const Text('Hapus & ajukan ulang'),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildDetailItem(IconData icon, String label, String value) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 14, color: const Color(0xFF9CA3AF)),
        const SizedBox(width: 6),
        Text(
          '$label: ',
          style: const TextStyle(fontSize: 12, color: Color(0xFF9CA3AF), fontWeight: FontWeight.w500),
        ),
        Expanded(
          child: Text(
            value,
            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Color(0xFF374151)),
          ),
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Status Pengajuan Khusus')),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _refreshRequests,
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  _buildSummaryCard(),
                  const SizedBox(height: 20),
                  Padding(
                    padding: const EdgeInsets.only(left: 4),
                    child: Text(
                      'RIWAYAT PENGAJUAN',
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                        color: const Color(0xFF6B7280),
                        letterSpacing: 0.5,
                      ),
                    ),
                  ),
                  const SizedBox(height: 10),
                  if (_requests.isEmpty)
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
                            child: const Icon(Icons.inbox_outlined, size: 28, color: Color(0xFF9CA3AF)),
                          ),
                          const SizedBox(height: 12),
                          const Text(
                            'Belum ada pengajuan',
                            style: TextStyle(
                              color: Color(0xFF6B7280),
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ],
                      ),
                    )
                  else
                    ..._requests.map(_buildRequestCard),
                ],
              ),
            ),
    );
  }
}
