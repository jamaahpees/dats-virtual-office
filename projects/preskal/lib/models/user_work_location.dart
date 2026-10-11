class UserWorkLocation {
  const UserWorkLocation({
    required this.locationName,
    required this.workLocation,
    required this.latitude,
    required this.longitude,
    required this.radiusMeters,
    required this.isActive,
    required this.updatedAt,
    this.username,
  });

  final String? username;
  final String locationName;
  final String workLocation;
  final double latitude;
  final double longitude;
  final int radiusMeters;
  final bool isActive;
  final DateTime? updatedAt;

  factory UserWorkLocation.fromJson(Map<String, dynamic> json) {
    return UserWorkLocation(
      username: (json['username'] ?? '').toString().trim().isEmpty
          ? null
          : (json['username'] ?? '').toString().trim(),
      locationName: (json['location_name'] ?? json['locationName'] ?? 'Lokasi')
          .toString()
          .trim(),
      workLocation: (json['work_location'] ?? json['workLocation'] ?? '')
          .toString()
          .trim(),
      latitude: (json['work_lat'] as num?)?.toDouble() ?? 0,
      longitude: (json['work_lng'] as num?)?.toDouble() ?? 0,
      radiusMeters: (json['work_radius_meters'] as num?)?.toInt() ?? 100,
      isActive: json['is_active'] == true,
      updatedAt: DateTime.tryParse((json['updated_at'] ?? '').toString()),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'username': username,
      'location_name': locationName,
      'work_location': workLocation,
      'work_lat': latitude,
      'work_lng': longitude,
      'work_radius_meters': radiusMeters,
      'is_active': isActive,
      'updated_at': updatedAt?.toIso8601String(),
    };
  }

  String get effectiveWorkLabel {
    if (workLocation.trim().isNotEmpty) {
      return workLocation.trim();
    }
    return locationName.trim().isNotEmpty ? locationName.trim() : 'Lokasi kerja';
  }
}
