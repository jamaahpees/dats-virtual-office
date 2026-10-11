import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';
import 'dart:convert';
import 'package:http/http.dart' as http;

import '../models/special_attendance_request.dart';
import '../services/special_attendance_request_service.dart';
import '../utils/constants.dart';

enum _AdminReviewFilter { pending, approved, rejected, all }

class AdminSpecialAttendanceReviewScreen extends StatefulWidget {
  const AdminSpecialAttendanceReviewScreen({
    super.key,
    SpecialAttendanceRequestService? service,
    Future<SharedPreferences> Function()? sharedPreferencesLoader,
    Future<bool> Function(Uri uri)? openAttachmentUrl,
  }) : _service = service,
       _sharedPreferencesLoader = sharedPreferencesLoader,
       _openAttachmentUrl = openAttachmentUrl;

  final SpecialAttendanceRequestService? _service;
  final Future<SharedPreferences> Function()? _sharedPreferencesLoader;
  final Future<bool> Function(Uri uri)? _openAttachmentUrl;

  @override
  State<AdminSpecialAttendanceReviewScreen> createState() =>
      _AdminSpecialAttendanceReviewScreenState();
}

class _AdminSpecialAttendanceReviewScreenState
    extends State<AdminSpecialAttendanceReviewScreen> {
  late final SpecialAttendanceRequestService _service;
  late final Future<SharedPreferences> Function() _sharedPreferencesLoader;
  late final Future<bool> Function(Uri uri) _openAttachmentUrl;

  bool _isLoading = true;
  bool _isBusy = false;
  bool _hasAdminAccess = true;
  List<SpecialAttendanceRequest> _requests = const <SpecialAttendanceRequest>[];
  _AdminReviewFilter _activeFilter = _AdminReviewFilter.pending;
  final TextEditingController _searchController = TextEditingController();
  String _searchQuery = '';

  @override
  void initState() {
    super.initState();
    _service = widget._service ?? SpecialAttendanceRequestService();
    _sharedPreferencesLoader =
        widget._sharedPreferencesLoader ?? SharedPreferences.getInstance;
    _openAttachmentUrl =
        widget._openAttachmentUrl ??
        ((uri) => launchUrl(uri, mode: LaunchMode.externalApplication));
    _searchController.addListener(_onSearchChanged);
    _bootstrap();
  }

  @override
  void dispose() {
    _searchController.removeListener(_onSearchChanged);
    _searchController.dispose();
    super.dispose();
  }

  void _onSearchChanged() {
    final query = _searchController.text.trim().toLowerCase();
    if (query != _searchQuery) {
      setState(() => _searchQuery = query);
    }
  }

  Widget _buildSearchBar() {
    return Container(
      margin: const EdgeInsets.only(bottom: 14),
      child: TextField(
        controller: _searchController,
        decoration: InputDecoration(
          hintText: 'Cari nama pemohon, NIK...',
          prefixIcon: const Icon(Icons.search),
          suffixIcon: _searchQuery.isNotEmpty
              ? IconButton(
                  icon: const Icon(Icons.clear),
                  onPressed: () => _searchController.clear(),
                )
              : null,
          filled: true,
          fillColor: Theme.of(context).colorScheme.surfaceContainerHighest.withValues(alpha: 0.5),
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(14),
            borderSide: BorderSide.none,
          ),
          contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        ),
      ),
    );
  }

  Future<void> _bootstrap() async {
    final prefs = await _sharedPreferencesLoader();
    final role = (prefs.getString(kPrefUserRole) ?? '').trim().toLowerCase();
    if (!mounted) return;

    if (role != 'admin') {
      setState(() {
        _hasAdminAccess = false;
        _isLoading = false;
      });
      return;
    }

    await _refreshRequests();
  }

  Future<void> _refreshRequests() async {
    setState(() => _isLoading = true);
    try {
      final requests = await _service.fetchAdminRequests();
      if (!mounted) return;
      setState(() => _requests = _sortRequests(requests));
    } catch (error) {
      if (!mounted) return;
      _showSnackBar('Gagal memuat review admin: $error');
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
    sorted.sort((left, right) {
      final statusDiff = _statusRank(
        left.reviewStatus,
      ).compareTo(_statusRank(right.reviewStatus));
      if (statusDiff != 0) {
        return statusDiff;
      }

      return right.updatedAt.compareTo(left.updatedAt);
    });
    return sorted;
  }

  int _statusRank(SpecialAttendanceReviewStatus status) {
    switch (status) {
      case SpecialAttendanceReviewStatus.pending:
        return 0;
      case SpecialAttendanceReviewStatus.approved:
        return 1;
      case SpecialAttendanceReviewStatus.rejected:
        return 2;
    }
  }

  void _showSnackBar(String message) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  List<SpecialAttendanceRequest> get _filteredRequests {
    return _requests
        .where((request) {
          // Status filter
          switch (_activeFilter) {
            case _AdminReviewFilter.pending:
              if (request.reviewStatus != SpecialAttendanceReviewStatus.pending) return false;
              break;
            case _AdminReviewFilter.approved:
              if (request.reviewStatus != SpecialAttendanceReviewStatus.approved) return false;
              break;
            case _AdminReviewFilter.rejected:
              if (request.reviewStatus != SpecialAttendanceReviewStatus.rejected) return false;
              break;
            case _AdminReviewFilter.all:
              break;
          }
          // Search filter
          if (_searchQuery.isNotEmpty) {
            final name = (request.requesterName ?? '').toLowerCase();
            final identity = request.requesterIdentity.toLowerCase();
            final keterangan = (request.keterangan ?? '').toLowerCase();
            if (!name.contains(_searchQuery) &&
                !identity.contains(_searchQuery) &&
                !keterangan.contains(_searchQuery)) {
              return false;
            }
          }
          return true;
        })
        .toList(growable: false);
  }

  int _countByStatus(SpecialAttendanceReviewStatus status) {
    return _requests.where((request) => request.reviewStatus == status).length;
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

  Color _statusColor(
    BuildContext context,
    SpecialAttendanceReviewStatus status,
  ) {
    switch (status) {
      case SpecialAttendanceReviewStatus.pending:
        return Colors.amber.shade700;
      case SpecialAttendanceReviewStatus.approved:
        return Colors.green.shade700;
      case SpecialAttendanceReviewStatus.rejected:
        return Theme.of(context).colorScheme.error;
    }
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

  String _formatDate(DateTime value) => DateFormat('dd MMM yyyy').format(value);

  String _formatDateTime(DateTime value) =>
      DateFormat('dd MMM yyyy HH:mm').format(value);

  Future<void> _handleOpenAttachmentUrl(
    SpecialAttendanceRequest request,
  ) async {
    final rawUrl = request.attachmentUrl?.trim();
    if (rawUrl == null || rawUrl.isEmpty) {
      _showSnackBar('URL lampiran belum tersedia.');
      return;
    }

    final uri = Uri.tryParse(rawUrl);
    if (uri == null || !uri.hasScheme) {
      _showSnackBar('URL lampiran tidak valid.');
      return;
    }

    final didOpen = await _openAttachmentUrl(uri);
    if (!mounted) return;
    if (!didOpen) {
      _showSnackBar('Gagal membuka URL lampiran.');
    }
  }

  Future<void> _showApproveDialog(SpecialAttendanceRequest request) async {
    final approved = await showDialog<bool>(
      context: context,
      builder: (dialogContext) {
        return AlertDialog(
          title: const Text('Approve pengajuan?'),
          content: Text(
            'Setujui ${_typeLabel(request.type)} untuk ${request.requesterName ?? request.requesterIdentity} pada ${_formatDate(request.selectedDate)}?',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(dialogContext).pop(false),
              child: const Text('Batal'),
            ),
            FilledButton(
              key: ValueKey('approve-confirm-${request.uniqueKey}'),
              onPressed: () => Navigator.of(dialogContext).pop(true),
              child: const Text('Approve'),
            ),
          ],
        );
      },
    );

    if (approved == true) {
      await _submitReview(
        request,
        status: SpecialAttendanceReviewStatus.approved,
      );
    }
  }

  Future<void> _showRejectDialog(SpecialAttendanceRequest request) async {
    final rejectReason = await showDialog<String>(
      context: context,
      builder: (dialogContext) => _RejectReasonDialog(
        request: request,
        requesterLabel: request.requesterName ?? request.requesterIdentity,
      ),
    );
    if (rejectReason == null) return;

    await _submitReview(
      request,
      status: SpecialAttendanceReviewStatus.rejected,
      rejectReason: rejectReason,
    );
  }

  Future<void> _submitReview(
    SpecialAttendanceRequest request, {
    required SpecialAttendanceReviewStatus status,
    String? rejectReason,
  }) async {
    if (_isBusy) return;

    setState(() => _isBusy = true);
    try {
      final updated = await _service.updateAdminReview(
        SpecialAttendanceReviewUpdate(
          requesterIdentity: request.requesterIdentity,
          type: request.type,
          selectedDate: request.selectedDate,
          status: status,
          rejectReason: rejectReason,
        ),
      );
      if (!mounted) return;

      final nextRequests = _requests
          .map((item) => item.uniqueKey == updated.uniqueKey ? updated : item)
          .toList(growable: false);

      setState(() => _requests = _sortRequests(nextRequests));
      _showSnackBar(
        status == SpecialAttendanceReviewStatus.approved
            ? 'Pengajuan berhasil di-approve.'
            : 'Pengajuan berhasil ditolak.',
      );

      // Trigger file move dari Pending ke folder akhir (fire-and-forget)
      if (request.attachmentUrl != null &&
          request.attachmentUrl!.trim().isNotEmpty) {
        final action = status == SpecialAttendanceReviewStatus.approved
            ? 'approve'
            : 'reject';
        _triggerFileMoveAfterReview(request, action: action);
      }
    } catch (error) {
      if (!mounted) return;
      final message = error is SpecialAttendanceServiceException
          ? error.message
          : error.toString();
      _showSnackBar('Gagal menyimpan review: $message');
    } finally {
      if (mounted) {
        setState(() => _isBusy = false);
      }
    }
  }

  Future<void> _triggerFileMoveAfterReview(
    SpecialAttendanceRequest request, {
    required String action,
  }) async {
    try {
      final basicAuth = base64Encode(
        utf8.encode('preskal_app:SecurePreskal2026'),
      );
      await http.post(
        Uri.parse('https://n8n.hanzserver.web.id/webhook/preskalv-move-approved'),
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Basic $basicAuth',
        },
        body: jsonEncode({
          'attachment_url': request.attachmentUrl,
          'requester_identity': request.requesterIdentity,
          'requester_name': request.requesterName ?? '',
          'type': request.type.value,
          'selected_date': SpecialAttendanceRequest.formatAttendanceDate(
            request.selectedDate,
          ),
          'end_date': request.endDate != null
              ? SpecialAttendanceRequest.formatAttendanceDate(request.endDate!)
              : null,
          'action': action,
        }),
      ).timeout(const Duration(seconds: 15));
    } catch (_) {
      // Fire-and-forget: jangan ganggu UX admin jika gagal
    }
  }

  Widget _buildHeroCard(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(24),
        gradient: const LinearGradient(
          colors: <Color>[
            Color(0xFF0F172A),
            Color(0xFF312E81),
            Color(0xFF0F766E),
          ],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        boxShadow: [
          BoxShadow(
            color: const Color(0xFF0F172A).withValues(alpha: 0.24),
            blurRadius: 24,
            offset: const Offset(0, 14),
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
                  color: Colors.white.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(16),
                ),
                child: const Icon(
                  Icons.fact_check_outlined,
                  color: Colors.white,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  'Review Pengajuan Khusus',
                  style: Theme.of(context).textTheme.titleLarge?.copyWith(
                    color: Colors.white,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Text(
            'Pantau izin, sakit, dan cuti dari satu layar. Pending tetap actionable, sedangkan approved/rejected otomatis terkunci read-only.',
            style: Theme.of(context).textTheme.bodyMedium?.copyWith(
              color: Colors.white.withValues(alpha: 0.86),
            ),
          ),
          const SizedBox(height: 18),
          Wrap(
            spacing: 10,
            runSpacing: 10,
            children: [
              _buildMetricChip(
                label: 'Pending',
                value: _countByStatus(SpecialAttendanceReviewStatus.pending),
                color: Colors.amber.shade300,
              ),
              _buildMetricChip(
                label: 'Approved',
                value: _countByStatus(SpecialAttendanceReviewStatus.approved),
                color: Colors.greenAccent.shade100,
              ),
              _buildMetricChip(
                label: 'Rejected',
                value: _countByStatus(SpecialAttendanceReviewStatus.rejected),
                color: Colors.redAccent.shade100,
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildMetricChip({
    required String label,
    required int value,
    required Color color,
  }) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(18),
        color: Colors.white.withValues(alpha: 0.12),
        border: Border.all(color: Colors.white.withValues(alpha: 0.18)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 10,
            height: 10,
            decoration: BoxDecoration(color: color, shape: BoxShape.circle),
          ),
          const SizedBox(width: 8),
          Text(
            '$label · $value',
            style: const TextStyle(
              color: Colors.white,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildFilterBar() {
    final filters = <({_AdminReviewFilter value, String label, int count})>[
      (
        value: _AdminReviewFilter.pending,
        label: 'Pending',
        count: _countByStatus(SpecialAttendanceReviewStatus.pending),
      ),
      (
        value: _AdminReviewFilter.approved,
        label: 'Approved',
        count: _countByStatus(SpecialAttendanceReviewStatus.approved),
      ),
      (
        value: _AdminReviewFilter.rejected,
        label: 'Rejected',
        count: _countByStatus(SpecialAttendanceReviewStatus.rejected),
      ),
      (value: _AdminReviewFilter.all, label: 'Semua', count: _requests.length),
    ];

    return Wrap(
      spacing: 10,
      runSpacing: 10,
      children: filters
          .map((filter) {
            return ChoiceChip(
              key: ValueKey('admin-review-filter-${filter.value.name}'),
              label: Text('${filter.label} (${filter.count})'),
              selected: _activeFilter == filter.value,
              onSelected: (_) => setState(() => _activeFilter = filter.value),
            );
          })
          .toList(growable: false),
    );
  }

  Widget _buildEmptyState(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(24),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(18),
        color: Theme.of(context).colorScheme.surfaceContainerLow,
      ),
      child: Column(
        children: [
          Icon(
            Icons.inbox_outlined,
            size: 42,
            color: Theme.of(context).colorScheme.outline,
          ),
          const SizedBox(height: 10),
          Text(
            'Tidak ada data untuk filter ${_activeFilter.name}.',
            key: const ValueKey('admin-review-empty-state'),
            textAlign: TextAlign.center,
            style: Theme.of(
              context,
            ).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
          ),
        ],
      ),
    );
  }

  Widget _buildRequestCard(
    BuildContext context,
    SpecialAttendanceRequest request,
  ) {
    final statusColor = _statusColor(context, request.reviewStatus);
    final requesterName = request.requesterName;

    return Container(
      key: ValueKey('admin-review-card-${request.uniqueKey}'),
      margin: const EdgeInsets.only(bottom: 16),
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(22),
        color: Theme.of(context).colorScheme.surface,
        border: Border.all(
          color: statusColor.withValues(alpha: 0.26),
          width: 1.2,
        ),
        boxShadow: [
          BoxShadow(
            color: statusColor.withValues(alpha: 0.08),
            blurRadius: 18,
            offset: const Offset(0, 8),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 12,
                        vertical: 8,
                      ),
                      decoration: BoxDecoration(
                        color: statusColor.withValues(alpha: 0.12),
                        borderRadius: BorderRadius.circular(999),
                      ),
                      child: Text(
                        _statusLabel(request.reviewStatus),
                        key: ValueKey('review-status-${request.uniqueKey}'),
                        style: TextStyle(
                          color: statusColor,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 12,
                        vertical: 8,
                      ),
                      decoration: BoxDecoration(
                        color: Theme.of(
                          context,
                        ).colorScheme.surfaceContainerHighest,
                        borderRadius: BorderRadius.circular(999),
                      ),
                      child: Text(
                        _typeLabel(request.type),
                        style: const TextStyle(fontWeight: FontWeight.w700),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 12),
              Text(
                request.attendanceTime,
                style: Theme.of(
                  context,
                ).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800),
              ),
            ],
          ),
          const SizedBox(height: 16),
          _buildDetailRow(
            context,
            label: 'Pemohon',
            value: requesterName == null || requesterName.isEmpty
                ? request.requesterIdentity
                : '$requesterName (${request.requesterIdentity})',
          ),
          if (request.endDate != null)
            _buildDetailRow(
              context,
              label: 'Tanggal dipilih',
              value: '${_formatDate(request.selectedDate)} - ${_formatDate(request.endDate!)} (${request.dayCount} hari)',
            )
          else
            _buildDetailRow(
              context,
              label: 'Tanggal dipilih',
              value: _formatDate(request.selectedDate),
            ),
          _buildDetailRow(
            context,
            label: 'Diajukan',
            value: _formatDateTime(request.createdAt),
          ),
          _buildDetailRow(
            context,
            label: 'Diperbarui',
            value: _formatDateTime(request.updatedAt),
            valueKey: ValueKey('review-updated-at-${request.uniqueKey}'),
          ),
          if (request.keterangan != null)
            _buildDetailRow(
              context,
              label: 'Keterangan',
              value: request.keterangan!,
            ),
          if (request.attachmentUrl != null) ...[
            const SizedBox(height: 12),
            Align(
              alignment: Alignment.centerRight,
              child: OutlinedButton.icon(
                key: ValueKey('review-open-attachment-${request.uniqueKey}'),
                onPressed: () => _handleOpenAttachmentUrl(request),
                icon: const Icon(Icons.attach_file_outlined, size: 18),
                label: const Text('Lihat lampiran'),
              ),
            ),
          ],
          if (request.rejectReason != null) ...[
            const SizedBox(height: 12),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(18),
                color: Theme.of(context).colorScheme.errorContainer,
              ),
              child: Text(
                'Alasan reject: ${request.rejectReason}',
                key: ValueKey('review-reject-reason-${request.uniqueKey}'),
                style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                  color: Theme.of(context).colorScheme.onErrorContainer,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          ],
          const SizedBox(height: 16),
          if (request.reviewStatus == SpecialAttendanceReviewStatus.pending)
            Wrap(
              spacing: 12,
              runSpacing: 12,
              children: [
                FilledButton(
                  key: ValueKey('review-approve-${request.uniqueKey}'),
                  onPressed: _isBusy ? null : () => _showApproveDialog(request),
                  child: const Text('Approve'),
                ),
                OutlinedButton(
                  key: ValueKey('review-reject-${request.uniqueKey}'),
                  onPressed: _isBusy ? null : () => _showRejectDialog(request),
                  child: const Text('Reject'),
                ),
              ],
            )
          else
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(18),
                color: Theme.of(context).colorScheme.surfaceContainerHighest,
              ),
              child: const Text(
                'Request ini sudah direview dan sekarang read-only.',
                style: TextStyle(fontWeight: FontWeight.w700),
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildDetailRow(
    BuildContext context, {
    required String label,
    required String value,
    Key? valueKey,
  }) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: Theme.of(context).textTheme.labelLarge?.copyWith(
              color: Theme.of(context).colorScheme.primary,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 3),
          Text(
            value,
            key: valueKey,
            style: Theme.of(
              context,
            ).textTheme.bodyLarge?.copyWith(fontWeight: FontWeight.w600),
          ),
        ],
      ),
    );
  }

  Widget _buildAccessDenied(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Container(
          width: 420,
          padding: const EdgeInsets.all(24),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(22),
            color: Theme.of(context).colorScheme.errorContainer,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(
                Icons.lock_outline,
                size: 42,
                color: Theme.of(context).colorScheme.onErrorContainer,
              ),
              const SizedBox(height: 12),
              Text(
                'Akses review admin hanya tersedia untuk admin.',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.titleMedium?.copyWith(
                  color: Theme.of(context).colorScheme.onErrorContainer,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Admin Review Pengajuan'),
        actions: [
          IconButton(
            tooltip: 'Refresh review',
            onPressed: _isLoading || !_hasAdminAccess ? null : _refreshRequests,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : !_hasAdminAccess
          ? _buildAccessDenied(context)
          : RefreshIndicator(
              onRefresh: _refreshRequests,
              child: ListView(
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.all(24),
                children: [
                  _buildHeroCard(context),
                  const SizedBox(height: 18),
                  _buildSearchBar(),
                  _buildFilterBar(),
                  if (_searchQuery.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(top: 10),
                      child: Row(
                        children: [
                          Icon(Icons.filter_list, size: 16, color: Theme.of(context).colorScheme.primary),
                          const SizedBox(width: 6),
                          Text(
                            '${_filteredRequests.length} pengajuan ditemukan',
                            style: TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w600,
                              color: Theme.of(context).colorScheme.primary,
                            ),
                          ),
                        ],
                      ),
                    ),
                  const SizedBox(height: 18),
                  if (_filteredRequests.isEmpty)
                    _buildEmptyState(context)
                  else
                    ..._filteredRequests.map(
                      (request) => _buildRequestCard(context, request),
                    ),
                  if (_isBusy) ...[
                    const SizedBox(height: 12),
                    const Center(child: CircularProgressIndicator()),
                  ],
                ],
              ),
            ),
    );
  }
}

class _RejectReasonDialog extends StatefulWidget {
  const _RejectReasonDialog({
    required this.request,
    required this.requesterLabel,
  });

  final SpecialAttendanceRequest request;
  final String requesterLabel;

  @override
  State<_RejectReasonDialog> createState() => _RejectReasonDialogState();
}

class _RejectReasonDialogState extends State<_RejectReasonDialog> {
  late final TextEditingController _controller;
  String? _errorText;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _submit() {
    final normalized = _controller.text.trim();
    if (normalized.isEmpty) {
      setState(() => _errorText = 'Alasan penolakan wajib diisi.');
      return;
    }
    Navigator.of(context).pop(normalized);
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Tolak pengajuan'),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Isi alasan penolakan untuk ${widget.requesterLabel}.'),
            const SizedBox(height: 12),
            TextField(
              key: ValueKey('reject-reason-field-${widget.request.uniqueKey}'),
              controller: _controller,
              maxLines: 3,
              onChanged: (_) {
                if (_errorText != null) {
                  setState(() => _errorText = null);
                }
              },
              decoration: InputDecoration(
                labelText: 'Alasan penolakan',
                errorText: _errorText,
                border: const OutlineInputBorder(),
                alignLabelWithHint: true,
              ),
            ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Batal'),
        ),
        FilledButton.tonal(
          key: ValueKey('reject-submit-${widget.request.uniqueKey}'),
          onPressed: _submit,
          child: const Text('Kirim Penolakan'),
        ),
      ],
    );
  }
}
