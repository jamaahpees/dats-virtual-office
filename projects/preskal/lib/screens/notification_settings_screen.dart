import 'package:flutter/material.dart';
import '../services/notification_center_service.dart';

class NotificationSettingsScreen extends StatefulWidget {
  const NotificationSettingsScreen({super.key});

  @override
  State<NotificationSettingsScreen> createState() => _NotificationSettingsScreenState();
}

class _NotificationSettingsScreenState extends State<NotificationSettingsScreen> {
  final _service = NotificationCenterService();
  bool _monitoringEnabled = true;
  bool _dailyEnabled = false;
  bool _approvalEnabled = true;
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _loadSettings();
  }

  Future<void> _loadSettings() async {
    final monitoring = await _service.isMonitoringReminderEnabled();
    final daily = await _service.isDailyReminderEnabled();
    final approval = await _service.isApprovalNotificationEnabled();
    
    if (!mounted) return;
    setState(() {
      _monitoringEnabled = monitoring;
      _dailyEnabled = daily;
      _approvalEnabled = approval;
      _isLoading = false;
    });
  }

  Future<void> _toggleMonitoring(bool value) async {
    setState(() => _monitoringEnabled = value);
    await _service.setMonitoringReminderEnabled(value);
  }

  Future<void> _toggleDaily(bool value) async {
    setState(() => _dailyEnabled = value);
    await _service.setDailyReminderEnabled(value);
  }

  Future<void> _toggleApproval(bool value) async {
    setState(() => _approvalEnabled = value);
    await _service.setApprovalNotificationEnabled(value);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Pengaturan Notifikasi'),
      ),
      body: _isLoading 
        ? const Center(child: CircularProgressIndicator())
        : ListView(
            padding: const EdgeInsets.all(16.0),
            children: [
              // Section: Absensi
              _buildSectionLabel('Absensi'),
              const SizedBox(height: 10),
              Container(
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: const Color(0xFFE5E7EB), width: 0.5),
                ),
                child: Column(
                  children: [
                    _buildSwitchTile(
                      icon: Icons.timer_outlined,
                      iconColor: const Color(0xFF2563EB),
                      title: 'Pengingat Monitoring (2 Jam)',
                      subtitle: 'Mengingatkan Anda untuk update status tiap 2 jam setelah absen masuk.',
                      value: _monitoringEnabled,
                      onChanged: _toggleMonitoring,
                    ),
                    const Divider(height: 1, indent: 16, endIndent: 16),
                    _buildSwitchTile(
                      icon: Icons.schedule_outlined,
                      iconColor: const Color(0xFF059669),
                      title: 'Pengingat Jadwal Absen',
                      subtitle: 'Mengirimkan pengingat di pagi dan sore hari.',
                      value: _dailyEnabled,
                      onChanged: _toggleDaily,
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 20),
              // Section: Persetujuan
              _buildSectionLabel('Persetujuan Dokumen'),
              const SizedBox(height: 10),
              Container(
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: const Color(0xFFE5E7EB), width: 0.5),
                ),
                child: _buildSwitchTile(
                  icon: Icons.fact_check_outlined,
                  iconColor: const Color(0xFFF59E0B),
                  title: 'Notifikasi Izin / Cuti',
                  subtitle: 'Beritahu saya saat pengajuan disetujui atau ditolak oleh Admin.',
                  value: _approvalEnabled,
                  onChanged: _toggleApproval,
                ),
              ),
            ],
          ),
    );
  }

  Widget _buildSectionLabel(String title) {
    return Padding(
      padding: const EdgeInsets.only(left: 4),
      child: Text(
        title,
        style: const TextStyle(
          fontSize: 13,
          fontWeight: FontWeight.w700,
          color: Color(0xFF6B7280),
          letterSpacing: 0.5,
        ),
      ),
    );
  }

  Widget _buildSwitchTile({
    required IconData icon,
    required Color iconColor,
    required String title,
    required String subtitle,
    required bool value,
    required ValueChanged<bool> onChanged,
  }) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 40,
            height: 40,
            decoration: BoxDecoration(
              color: iconColor.withValues(alpha: 0.10),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Icon(icon, color: iconColor, size: 20),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                    color: Color(0xFF111827),
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  subtitle,
                  style: const TextStyle(
                    fontSize: 12,
                    color: Color(0xFF9CA3AF),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          Switch(
            value: value,
            onChanged: onChanged,
            activeTrackColor: const Color(0xFF2563EB),
            activeThumbColor: Colors.white,
            inactiveTrackColor: const Color(0xFFE5E7EB),
            inactiveThumbColor: Colors.white,
          ),
        ],
      ),
    );
  }
}
