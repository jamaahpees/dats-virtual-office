import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../services/admin_monitoring_service.dart';
import '../utils/constants.dart';

const kAdminEmployeeMonitoringRoute = '/admin-lihat-pegawai';

class AdminEmployeeMonitoringScreen extends StatefulWidget {
  const AdminEmployeeMonitoringScreen({
    super.key,
    AdminMonitoringService? service,
    Future<SharedPreferences> Function()? sharedPreferencesLoader,
  }) : _service = service,
       _sharedPreferencesLoader = sharedPreferencesLoader;

  final AdminMonitoringService? _service;
  final Future<SharedPreferences> Function()? _sharedPreferencesLoader;

  @override
  State<AdminEmployeeMonitoringScreen> createState() =>
      _AdminEmployeeMonitoringScreenState();
}

class _AdminEmployeeMonitoringScreenState
    extends State<AdminEmployeeMonitoringScreen> {
  late final AdminMonitoringService _service;
  late final Future<SharedPreferences> Function() _sharedPreferencesLoader;

  bool _isLoading = true;
  bool _hasAdminAccess = true;
  String? _errorMessage;
  List<EmployeeAttendanceStatus> _rows = const <EmployeeAttendanceStatus>[];
  final TextEditingController _searchController = TextEditingController();
  String _searchQuery = '';

  @override
  void initState() {
    super.initState();
    _service = widget._service ?? AdminMonitoringService();
    _sharedPreferencesLoader =
        widget._sharedPreferencesLoader ?? SharedPreferences.getInstance;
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

  List<EmployeeAttendanceStatus> get _filteredRows {
    if (_searchQuery.isEmpty) return _rows;
    return _rows.where((row) {
      final nama = row.nama.toLowerCase();
      final nik = row.nik.toLowerCase();
      final jabatan = row.jabatan.toLowerCase();
      final lokasi = row.workLocation.toLowerCase();
      return nama.contains(_searchQuery) ||
          nik.contains(_searchQuery) ||
          jabatan.contains(_searchQuery) ||
          lokasi.contains(_searchQuery);
    }).toList(growable: false);
  }

  Widget _buildSearchBar() {
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      child: TextField(
        controller: _searchController,
        decoration: InputDecoration(
          hintText: 'Cari nama, NIK, jabatan, lokasi...',
          prefixIcon: const Icon(Icons.search),
          suffixIcon: _searchQuery.isNotEmpty
              ? IconButton(
                  icon: const Icon(Icons.clear),
                  onPressed: () => _searchController.clear(),
                )
              : null,
          filled: true,
          fillColor: const Color(0xFFF3F4F6),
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

    await _refreshRows();
  }

  Future<void> _refreshRows() async {
    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    try {
      final rows = await _service.fetchEmployeeAttendanceStatus();
      if (!mounted) return;

      final sorted = [...rows]
        ..sort((left, right) => left.nama.compareTo(right.nama));

      setState(() {
        _rows = sorted;
      });
    } on AdminMonitoringServiceException catch (error) {
      if (!mounted) return;
      setState(() {
        _errorMessage = error.message;
        if (error.code == 'admin-monitoring-unauthorized') {
          _hasAdminAccess = false;
        }
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _errorMessage = 'Gagal memuat data pegawai: $error';
      });
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  String _labelOrDash(String value) {
    final normalized = value.trim();
    return normalized.isEmpty ? '-' : normalized;
  }

  String _timeOrDash(String? value) {
    final normalized = value?.trim() ?? '';
    return normalized.isEmpty ? '-' : normalized;
  }

  String _dateOrDash(DateTime? value) {
    if (value == null) {
      return '-';
    }
    return DateFormat('dd MMM yyyy').format(value);
  }

  Color _statusColor(String status) {
    final s = status.trim().toLowerCase();
    if (s.contains('hadir') || s == 'masuk') return const Color(0xFF059669);
    if (s.contains('pulang')) return const Color(0xFF2563EB);
    if (s.contains('izin') || s.contains('cuti')) return const Color(0xFFF59E0B);
    if (s.contains('sakit')) return const Color(0xFFEF4444);
    return const Color(0xFF6B7280);
  }

  IconData _statusIcon(String status) {
    final s = status.trim().toLowerCase();
    if (s.contains('hadir') || s == 'masuk') return Icons.check_circle_outline;
    if (s.contains('pulang')) return Icons.logout_rounded;
    if (s.contains('izin') || s.contains('cuti')) return Icons.assignment_outlined;
    if (s.contains('sakit')) return Icons.local_hospital_outlined;
    return Icons.help_outline;
  }

  Widget _buildAccessDenied(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Container(
          width: 420,
          padding: const EdgeInsets.all(28),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(20),
            color: Colors.white,
            border: Border.all(color: const Color(0xFFE5E7EB), width: 0.5),
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: 64,
                height: 64,
                decoration: BoxDecoration(
                  color: const Color(0xFFFEE2E2),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: const Icon(
                  Icons.lock_outline,
                  size: 32,
                  color: Color(0xFFDC2626),
                ),
              ),
              const SizedBox(height: 16),
              const Text(
                'Akses Ditolak',
                style: TextStyle(
                  fontWeight: FontWeight.w800,
                  fontSize: 18,
                  color: Color(0xFF111827),
                ),
              ),
              const SizedBox(height: 8),
              const Text(
                'Layar Lihat Pegawai hanya tersedia untuk admin.',
                textAlign: TextAlign.center,
                style: TextStyle(color: Color(0xFF6B7280)),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildEmployeeCard(EmployeeAttendanceStatus row) {
    final statusKehadiran = _labelOrDash(row.statusKehadiran);
    final color = _statusColor(statusKehadiran);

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
                width: 46,
                height: 46,
                decoration: BoxDecoration(
                  color: color.withValues(alpha: 0.10),
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Icon(_statusIcon(statusKehadiran), color: color, size: 22),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      _labelOrDash(row.nama),
                      style: const TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w700,
                        color: Color(0xFF111827),
                      ),
                    ),
                    const SizedBox(height: 3),
                    Text(
                      'NIK: ${_labelOrDash(row.nik)}',
                      style: const TextStyle(fontSize: 12, color: Color(0xFF9CA3AF)),
                    ),
                  ],
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(
                  color: color.withValues(alpha: 0.10),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(
                  statusKehadiran,
                  style: TextStyle(
                    color: color,
                    fontWeight: FontWeight.w700,
                    fontSize: 11,
                  ),
                ),
              ),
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
              children: [
                _buildInfoRow(
                  icon: Icons.business_center_outlined,
                  label: 'Jabatan',
                  value: _labelOrDash(row.jabatan),
                ),
                const SizedBox(height: 8),
                _buildInfoRow(
                  icon: Icons.location_on_outlined,
                  label: 'Lokasi',
                  value: _labelOrDash(row.workLocation),
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: _buildInfoRow(
                        icon: Icons.login_rounded,
                        label: 'Masuk',
                        value: _timeOrDash(row.jamMasuk),
                      ),
                    ),
                    Expanded(
                      child: _buildInfoRow(
                        icon: Icons.logout_rounded,
                        label: 'Pulang',
                        value: _timeOrDash(row.jamPulang),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                _buildInfoRow(
                  icon: Icons.calendar_today_outlined,
                  label: 'Tanggal',
                  value: _dateOrDash(row.tanggalData),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildInfoRow({
    required IconData icon,
    required String label,
    required String value,
  }) {
    return Row(
      children: [
        Icon(icon, size: 14, color: const Color(0xFF9CA3AF)),
        const SizedBox(width: 6),
        Text(
          '$label: ',
          style: const TextStyle(
            fontSize: 12,
            color: Color(0xFF9CA3AF),
            fontWeight: FontWeight.w500,
          ),
        ),
        Expanded(
          child: Text(
            value,
            style: const TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w600,
              color: Color(0xFF374151),
            ),
          ),
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Lihat Pegawai'),
        actions: [
          IconButton(
            tooltip: 'Refresh data pegawai',
            onPressed: _isLoading || !_hasAdminAccess ? null : _refreshRows,
            icon: const Icon(Icons.refresh_outlined),
          ),
        ],
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : !_hasAdminAccess
          ? _buildAccessDenied(context)
          : RefreshIndicator(
              onRefresh: _refreshRows,
              child: ListView(
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.all(16),
                children: [
                  if (_errorMessage != null) ...[
                    Container(
                      padding: const EdgeInsets.all(14),
                      decoration: BoxDecoration(
                        color: const Color(0xFFFEE2E2),
                        borderRadius: BorderRadius.circular(14),
                        border: Border.all(color: const Color(0xFFFCA5A5), width: 0.5),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.error_outline, color: Color(0xFFDC2626), size: 20),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              _errorMessage!,
                              style: const TextStyle(
                                color: Color(0xFFDC2626),
                                fontWeight: FontWeight.w600,
                                fontSize: 13,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 12),
                  ],
                  // Search bar
                  if (_rows.isNotEmpty)
                    _buildSearchBar(),
                  // Count badge
                  if (_rows.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(left: 4, bottom: 12),
                      child: Row(
                        children: [
                          Text(
                            'DAFTAR PEGAWAI',
                            style: TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                              color: const Color(0xFF6B7280),
                              letterSpacing: 0.5,
                            ),
                          ),
                          const SizedBox(width: 8),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                            decoration: BoxDecoration(
                              color: const Color(0xFF2563EB).withValues(alpha: 0.10),
                              borderRadius: BorderRadius.circular(8),
                            ),
                            child: Text(
                              _searchQuery.isEmpty
                                  ? '${_rows.length}'
                                  : '${_filteredRows.length} / ${_rows.length}',
                              style: const TextStyle(
                                color: Color(0xFF2563EB),
                                fontWeight: FontWeight.w700,
                                fontSize: 12,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  if (_rows.isEmpty)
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
                            child: const Icon(Icons.people_outline, size: 28, color: Color(0xFF9CA3AF)),
                          ),
                          const SizedBox(height: 12),
                          const Text(
                            'Belum ada data pegawai',
                            style: TextStyle(
                              color: Color(0xFF6B7280),
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ],
                      ),
                    )
                  else if (_filteredRows.isEmpty && _searchQuery.isNotEmpty)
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
                          const Icon(Icons.search_off, size: 36, color: Color(0xFF9CA3AF)),
                          const SizedBox(height: 12),
                          Text(
                            'Tidak ditemukan pegawai untuk "$_searchQuery"',
                            textAlign: TextAlign.center,
                            style: const TextStyle(
                              color: Color(0xFF6B7280),
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ],
                      ),
                    )
                  else
                    ..._filteredRows.map(_buildEmployeeCard),
                ],
              ),
            ),
    );
  }
}
