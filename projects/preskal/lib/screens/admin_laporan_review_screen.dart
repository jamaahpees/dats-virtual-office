import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../utils/constants.dart';

class AdminLaporanReviewScreen extends StatefulWidget {
  const AdminLaporanReviewScreen({
    super.key,
    dynamic client,
  }) : _client = client;

  final dynamic _client;

  @override
  State<AdminLaporanReviewScreen> createState() =>
      _AdminLaporanReviewScreenState();
}

class _AdminLaporanReviewScreenState extends State<AdminLaporanReviewScreen> {
  late final dynamic _supabaseClient;
  bool _isLoading = true;
  bool _isBusy = false;
  List<Map<String, dynamic>> _laporanList = [];
  String _selectedStatusFilter = 'Semua';

  final List<String> _statusOptions = [
    'Semua',
    'pending',
    'in_progress',
    'resolved',
    'closed',
  ];

  @override
  void initState() {
    super.initState();
    _supabaseClient = widget._client ?? Supabase.instance.client;
    _checkAdminAccess();
  }

  Future<void> _checkAdminAccess() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final role = (prefs.getString(kPrefUserRole) ?? '').toLowerCase();

      if (role != 'admin') {
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Akses ditolak. Hanya admin yang dapat mengakses halaman ini.'),
          ),
        );
        if (Navigator.of(context).canPop()) {
          Navigator.of(context).pop();
        }
        return;
      }

      await _refreshLaporanList();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Error memeriksa akses: $e')),
      );
      if (Navigator.of(context).canPop()) {
        Navigator.of(context).pop();
      }
    }
  }

  Future<String> _getAdminSessionToken() async {
    final prefs = await SharedPreferences.getInstance();
    final adminSessionToken =
        prefs.getString(kPrefAdminSessionToken)?.trim() ?? '';
    final role = (prefs.getString(kPrefUserRole) ?? '').toLowerCase();

    if (role != 'admin' || adminSessionToken.isEmpty) {
      throw Exception(
        'Sesi admin tidak valid. Silakan login ulang sebagai admin.',
      );
    }

    if (adminSessionToken == kTesterAdminSessionToken) {
      throw Exception(
        'Mode tester bypass tidak menyediakan sesi admin server. Gunakan login admin biasa untuk RPC admin.',
      );
    }

    return adminSessionToken;
  }

  Future<void> _refreshLaporanList() async {
    setState(() => _isLoading = true);
    try {
      final adminSessionToken = await _getAdminSessionToken();
      final statusParam =
          _selectedStatusFilter == 'Semua' ? null : _selectedStatusFilter;

      final response = await _supabaseClient.rpc(
        'pn_list_laporan_admin',
        params: {
          'p_admin_session_token': adminSessionToken,
          'p_status': statusParam,
        },
      );

      if (!mounted) return;

      final rows = (response as List<dynamic>?) ?? [];
      setState(() {
        _laporanList = rows
            .whereType<Map>()
            .map((item) => item.cast<String, dynamic>())
            .toList(growable: false);
      });
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Gagal memuat laporan: $e')),
      );
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  String _formatDateTime(dynamic timestamp) {
    if (timestamp == null) return '-';
    try {
      final dt = timestamp is DateTime
          ? timestamp
          : DateTime.parse(timestamp.toString());
      return '${dt.day.toString().padLeft(2, '0')}/${dt.month.toString().padLeft(2, '0')}/${dt.year} ${dt.hour.toString().padLeft(2, '0')}:${dt.minute.toString().padLeft(2, '0')}';
    } catch (_) {
      return '-';
    }
  }

  Color _getStatusColor(String status) {
    switch (status) {
      case 'pending':
        return Colors.orange;
      case 'in_progress':
        return Colors.blue;
      case 'resolved':
        return Colors.green;
      case 'closed':
        return Colors.grey;
      default:
        return Colors.grey;
    }
  }

  String _getStatusLabel(String status) {
    switch (status) {
      case 'pending':
        return 'Pending';
      case 'in_progress':
        return 'In Progress';
      case 'resolved':
        return 'Resolved';
      case 'closed':
        return 'Closed';
      default:
        return status;
    }
  }

  Future<void> _showDetailDialog(Map<String, dynamic> laporan) async {
    await showDialog(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text('Detail Laporan ${laporan['laporan_id'] ?? '-'}'),
        content: ConstrainedBox(
          constraints: BoxConstraints(
            maxHeight: MediaQuery.of(context).size.height * 0.7,
          ),
          child: SingleChildScrollView(
            child: SizedBox(
              width: double.maxFinite,
              child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _buildDetailRow('Laporan ID', laporan['laporan_id'] ?? '-'),
                const SizedBox(height: 8),
                _buildDetailRow('Nama Pengirim', laporan['sender_name'] ?? '-'),
                const SizedBox(height: 8),
                _buildDetailRow('WhatsApp', laporan['wa_number'] ?? '-'),
                const SizedBox(height: 8),
                _buildDetailRow('Kontak Info', laporan['contact_info'] ?? '-'),
                const SizedBox(height: 8),
                _buildDetailRow('Kategori', laporan['kategori'] ?? '-'),
                const SizedBox(height: 8),
                _buildDetailRow('Status', _getStatusLabel(laporan['status'] ?? '')),
                const SizedBox(height: 8),
                const Divider(),
                const SizedBox(height: 8),
                const Text(
                  'Uraian:',
                  style: TextStyle(fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 4),
                Text(laporan['uraian'] ?? '-'),
                const SizedBox(height: 12),
                if (laporan['media_url'] != null &&
                    (laporan['media_url'] as String).isNotEmpty) ...[
                  const Text(
                    'Media URL:',
                    style: TextStyle(fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 4),
                  SelectableText(
                    laporan['media_url'] ?? '-',
                    style: const TextStyle(color: Colors.blue),
                  ),
                  const SizedBox(height: 12),
                ],
                const Text(
                  'Catatan Admin:',
                  style: TextStyle(fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 4),
                Text(laporan['admin_notes']?.toString().isEmpty ?? true
                    ? '(Belum ada catatan)'
                    : laporan['admin_notes'] ?? '-'),
                const SizedBox(height: 12),
                _buildDetailRow(
                    'Dibuat', _formatDateTime(laporan['created_at'])),
                const SizedBox(height: 4),
                _buildDetailRow(
                    'Diperbarui', _formatDateTime(laporan['updated_at'])),
                const SizedBox(height: 4),
                _buildDetailRow(
                    'Diselesaikan', _formatDateTime(laporan['resolved_at'])),
              ],
            ),
          ),
        ),
      ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(),
            child: const Text('Tutup'),
          ),
          FilledButton.icon(
            onPressed: () {
              Navigator.of(dialogContext).pop();
              _showUpdateStatusDialog(laporan);
            },
            icon: const Icon(Icons.edit, size: 16),
            label: const Text('Update Status'),
          ),
        ],
      ),
    );
  }

  Widget _buildDetailRow(String label, String value) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: 120,
          child: Text(
            '$label:',
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
        ),
        Expanded(
          child: Text(value),
        ),
      ],
    );
  }

  Future<void> _showUpdateStatusDialog(Map<String, dynamic> laporan) async {
    final currentStatus = laporan['status'] ?? 'pending';
    String selectedStatus = currentStatus;
    final notesController = TextEditingController(
      text: laporan['admin_notes']?.toString() ?? '',
    );

    await showDialog(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setModalState) => AlertDialog(
          title: Text('Update Status: ${laporan['laporan_id']}'),
          content: ConstrainedBox(
            constraints: BoxConstraints(
              maxHeight: MediaQuery.of(context).size.height * 0.7,
            ),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
              const Text('Pilih Status:'),
              const SizedBox(height: 8),
              DropdownButtonFormField<String>(
                initialValue: selectedStatus,
                decoration: const InputDecoration(
                  border: OutlineInputBorder(),
                  contentPadding:
                      EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                ),
                items: ['pending', 'in_progress', 'resolved', 'closed']
                    .map((status) => DropdownMenuItem(
                          value: status,
                          child: Text(_getStatusLabel(status)),
                        ))
                    .toList(),
                onChanged: (value) {
                  if (value != null) {
                    setModalState(() => selectedStatus = value);
                  }
                },
              ),
              const SizedBox(height: 16),
              const Text('Catatan Admin (opsional):'),
              const SizedBox(height: 8),
              TextField(
                controller: notesController,
                maxLines: 4,
                decoration: const InputDecoration(
                  border: OutlineInputBorder(),
                  hintText: 'Tambahkan catatan untuk laporan ini...',
                ),
              ),
            ],
          ),
        ),
      ),
          actions: [
            TextButton(
              onPressed: _isBusy
                  ? null
                  : () => Navigator.of(dialogContext).pop(),
              child: const Text('Batal'),
            ),
            FilledButton(
              onPressed: _isBusy
                  ? null
                  : () async {
                      await _updateLaporanStatus(
                        laporanId: laporan['laporan_id'] ?? '',
                        newStatus: selectedStatus,
                        adminNotes: notesController.text.trim(),
                      );
                      if (!dialogContext.mounted) return;
                      Navigator.of(dialogContext).pop();
                    },
              child: _isBusy
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Text('Simpan'),
            ),
          ],
        ),
      ),
    );

    notesController.dispose();
  }

  Future<void> _updateLaporanStatus({
    required String laporanId,
    required String newStatus,
    required String adminNotes,
  }) async {
    setState(() => _isBusy = true);
    try {
      final adminSessionToken = await _getAdminSessionToken();

      await _supabaseClient.rpc(
        'pn_update_laporan_status',
        params: {
          'p_admin_session_token': adminSessionToken,
          'p_laporan_id': laporanId,
          'p_status': newStatus,
          'p_admin_notes': adminNotes,
        },
      );

      if (!mounted) return;

      await _refreshLaporanList();

      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Status laporan $laporanId berhasil diperbarui.'),
        ),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Gagal memperbarui status: $e')),
      );
    } finally {
      if (mounted) {
        setState(() => _isBusy = false);
      }
    }
  }

  Widget _buildLaporanCard(Map<String, dynamic> laporan) {
    final status = laporan['status'] ?? '';
    final statusColor = _getStatusColor(status);

    return Card(
      margin: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
      child: InkWell(
        onTap: () => _showDetailDialog(laporan),
        borderRadius: BorderRadius.circular(12),
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      laporan['laporan_id'] ?? '-',
                      style: const TextStyle(
                        fontWeight: FontWeight.bold,
                        fontSize: 15,
                      ),
                    ),
                  ),
                  Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                    decoration: BoxDecoration(
                      color: statusColor.withValues(alpha: 0.15),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(
                        color: statusColor.withValues(alpha: 0.4),
                      ),
                    ),
                    child: Text(
                      _getStatusLabel(status),
                      style: TextStyle(
                        color: statusColor,
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  const Icon(Icons.person_outline, size: 16),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      laporan['sender_name']?.toString().isEmpty ?? true
                          ? '(Tanpa nama)'
                          : laporan['sender_name'] ?? '-',
                      style: const TextStyle(fontSize: 13),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 4),
              Row(
                children: [
                  const Icon(Icons.category_outlined, size: 16),
                  const SizedBox(width: 6),
                  Text(
                    laporan['kategori'] ?? '-',
                    style: const TextStyle(fontSize: 13),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Text(
                laporan['uraian'] ?? '-',
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 13,
                  color: Theme.of(context).textTheme.bodySmall?.color,
                ),
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  Icon(
                    Icons.access_time,
                    size: 14,
                    color: Theme.of(context).textTheme.bodySmall?.color,
                  ),
                  const SizedBox(width: 4),
                  Text(
                    _formatDateTime(laporan['created_at']),
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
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
        title: const Text('Review Laporan Kendala'),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            onPressed: _isLoading ? null : _refreshLaporanList,
            tooltip: 'Refresh',
          ),
        ],
      ),
      body: Column(
        children: [
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: _statusOptions.map((status) {
                  final isSelected = _selectedStatusFilter == status;
                  return Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: FilterChip(
                      label: Text(status == 'Semua' ? status : _getStatusLabel(status)),
                      selected: isSelected,
                      onSelected: (_) {
                        setState(() => _selectedStatusFilter = status);
                        _refreshLaporanList();
                      },
                    ),
                  );
                }).toList(),
              ),
            ),
          ),
          Expanded(
            child: _isLoading
                ? const Center(child: CircularProgressIndicator())
                : _laporanList.isEmpty
                    ? Center(
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Icon(
                              Icons.inbox_outlined,
                              size: 64,
                              color: Theme.of(context)
                                  .textTheme
                                  .bodySmall
                                  ?.color,
                            ),
                            const SizedBox(height: 16),
                            Text(
                              'Tidak ada laporan',
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                            const SizedBox(height: 4),
                            Text(
                              _selectedStatusFilter == 'Semua'
                                  ? 'Belum ada laporan kendala yang masuk'
                                  : 'Tidak ada laporan dengan status $_selectedStatusFilter',
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                          ],
                        ),
                      )
                    : ListView.builder(
                        itemCount: _laporanList.length,
                        padding: const EdgeInsets.symmetric(vertical: 8),
                        itemBuilder: (context, index) {
                          return _buildLaporanCard(_laporanList[index]);
                        },
                      ),
          ),
        ],
      ),
    );
  }
}
