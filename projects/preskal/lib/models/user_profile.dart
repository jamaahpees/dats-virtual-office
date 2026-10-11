class UserProfile {
  final String name;
  final String employeeType; // ASN or NON_ASN
  final String identityType; // NIP/NIK (combined)
  final String identityNumber;
  final String workLocation;
  final String snvt; // OPSDA/PJPA/PJSA/Satker Kalimantan V
  final String jabatan;
  final String statusPegawai;

  const UserProfile({
    required this.name,
    required this.employeeType,
    required this.identityType,
    required this.identityNumber,
    required this.workLocation,
    required this.snvt,
    required this.jabatan,
    required this.statusPegawai,
  });

  bool get isComplete =>
      name.trim().isNotEmpty &&
      employeeType.trim().isNotEmpty &&
      identityType.trim().isNotEmpty &&
      identityNumber.trim().isNotEmpty &&
      workLocation.trim().isNotEmpty &&
      snvt.trim().isNotEmpty;

  Map<String, dynamic> toJson() {
    return {
      'name': name.trim(),
      'employee_type': employeeType.trim(),
      'identity_type': identityType.trim(),
      'identity_number': identityNumber.trim(),
      'work_location': workLocation.trim(),
      'snvt': snvt.trim(),
      'jabatan': jabatan.trim(),
      'status_pegawai': statusPegawai.trim(),
    };
  }

  factory UserProfile.fromJson(Map<String, dynamic> json) {
    return UserProfile(
      name: (json['name'] ?? json['profile_name'] ?? '').toString(),
      employeeType: (json['employee_type'] ?? 'ASN').toString(),
      identityType: (json['identity_type'] ?? 'NIP/NIK').toString(),
      identityNumber: (json['identity_number'] ?? '').toString(),
      workLocation: (json['work_location'] ?? '').toString(),
      snvt: (json['snvt'] ?? '').toString(),
      jabatan: (json['jabatan'] ?? '').toString(),
      statusPegawai: (json['status_pegawai'] ?? '').toString(),
    );
  }

  UserProfile copyWith({
    String? name,
    String? employeeType,
    String? identityType,
    String? identityNumber,
    String? workLocation,
    String? snvt,
    String? jabatan,
    String? statusPegawai,
  }) {
    return UserProfile(
      name: name ?? this.name,
      employeeType: employeeType ?? this.employeeType,
      identityType: identityType ?? this.identityType,
      identityNumber: identityNumber ?? this.identityNumber,
      workLocation: workLocation ?? this.workLocation,
      snvt: snvt ?? this.snvt,
      jabatan: jabatan ?? this.jabatan,
      statusPegawai: statusPegawai ?? this.statusPegawai,
    );
  }
}
