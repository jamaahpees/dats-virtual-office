class AppUser {
  const AppUser({
    required this.id,
    required this.username,
    required this.fullName,
    required this.role,
    required this.nikNip,
    required this.isActive,
    required this.workLat,
    required this.workLng,
    required this.workRadiusMeters,
    required this.workLocation,
    required this.jabatan,
    required this.statusPegawai,
  });

  final String id;
  final String username;
  final String fullName;
  final String role;
  final String nikNip;
  final bool isActive;
  final double? workLat;
  final double? workLng;
  final int workRadiusMeters;
  final String workLocation;
  final String jabatan;
  final String statusPegawai;

  static String normalizeRole(String? value) {
    final normalized = value?.trim().toLowerCase();
    switch (normalized) {
      case 'admin':
        return 'admin';
      case 'pegawai':
      case 'user':
      default:
        return 'user';
    }
  }

  bool get isAdmin => role.toLowerCase() == 'admin';

  factory AppUser.fromJson(Map<String, dynamic> json) {
    return AppUser(
      id: (json['id'] ?? '').toString(),
      username: (json['username'] ?? '').toString(),
      fullName: (json['full_name'] ?? '').toString(),
      role: normalizeRole(json['role']?.toString()),
      nikNip: (json['nik_nip'] ?? '').toString(),
      isActive: json['is_active'] == true,
      workLat: (json['work_lat'] as num?)?.toDouble(),
      workLng: (json['work_lng'] as num?)?.toDouble(),
      workRadiusMeters: (json['work_radius_meters'] as num?)?.toInt() ?? 100,
      workLocation: (json['work_location'] ?? json['workLocation'] ?? '')
          .toString()
          .trim(),
      jabatan: (json['jabatan'] ?? '').toString().trim(),
      statusPegawai: (json['status_pegawai'] ?? '').toString().trim(),
    );
  }
}
