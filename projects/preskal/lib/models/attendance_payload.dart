class AttendancePayload {
  static const String pendingPhotoSyncStatus = 'pending_photo_sync';

  final String username;
  final String attendanceType; // 'masuk' or 'pulang'
  final DateTime trustedTimestamp;
  final String attendanceDate;
  final String attendanceTime;
  final double latitude;
  final double longitude;
  final String address;
  final bool isMocked;
  final bool faceDetected;
  final bool ntpVerified;
  final String? imagePath;
  final String profileName;
  final String identityType;
  final String identityNumber;
  final String workLocation;
  final String snvt;
  final String syncStatus;

  AttendancePayload({
    required this.username,
    required this.attendanceType,
    required this.trustedTimestamp,
    String? attendanceDate,
    String? attendanceTime,
    required this.latitude,
    required this.longitude,
    required this.address,
    required this.isMocked,
    required this.faceDetected,
    required this.ntpVerified,
    this.imagePath,
    required this.profileName,
    required this.identityType,
    required this.identityNumber,
    required this.workLocation,
    required this.snvt,
    String? syncStatus,
  }) : attendanceDate =
           attendanceDate ?? _formatDate(trustedTimestamp.toLocal()),
       attendanceTime =
           attendanceTime ?? _formatTime(trustedTimestamp.toLocal()),
       syncStatus = syncStatus ?? pendingPhotoSyncStatus;

  static String _twoDigits(int value) => value.toString().padLeft(2, '0');

  static String _formatDate(DateTime dt) {
    return '${dt.year}-${_twoDigits(dt.month)}-${_twoDigits(dt.day)}';
  }

  static String _formatTime(DateTime dt) {
    return '${_twoDigits(dt.hour)}:${_twoDigits(dt.minute)}:${_twoDigits(dt.second)}';
  }

  Map<String, dynamic> toJson() {
    return {
      'username': username,
      'attendance_type': attendanceType,
      'type': attendanceType,
      'timestamp': trustedTimestamp.toIso8601String(),
      'attendance_date': attendanceDate,
      'attendance_time': attendanceTime,
      'latitude': latitude,
      'longitude': longitude,
      'address': address,
      'is_mocked': isMocked,
      'face_detected': faceDetected,
      'ntp_verified': ntpVerified,
      'image_path': imagePath,
      'profile_name': profileName,
      'identity_type': identityType,
      'identity_number': identityNumber,
      'work_location': workLocation,
      'snvt': snvt,
      'sync_status': syncStatus,
    };
  }

  factory AttendancePayload.fromJson(Map<String, dynamic> json) {
    final trustedTimestamp =
        DateTime.tryParse((json['timestamp'] ?? '').toString()) ??
        DateTime.now();
    final localTimestamp = trustedTimestamp.toLocal();

    return AttendancePayload(
      username: (json['username'] ?? '').toString(),
      attendanceType: (json['attendance_type'] ?? json['type'] ?? '')
          .toString(),
      trustedTimestamp: trustedTimestamp,
      attendanceDate: (json['attendance_date'] ?? _formatDate(localTimestamp))
          .toString(),
      attendanceTime: (json['attendance_time'] ?? _formatTime(localTimestamp))
          .toString(),
      latitude: (json['latitude'] as num?)?.toDouble() ?? 0,
      longitude: (json['longitude'] as num?)?.toDouble() ?? 0,
      address: (json['address'] ?? '').toString(),
      isMocked:
          json['is_mocked'] == true || json['is_mocked']?.toString() == 'true',
      faceDetected:
          json['face_detected'] == true ||
          json['face_detected']?.toString() == 'true',
      ntpVerified:
          json['ntp_verified'] == true ||
          json['ntp_verified']?.toString() == 'true',
      imagePath: json['image_path']?.toString(),
      profileName: (json['profile_name'] ?? '').toString(),
      identityType: (json['identity_type'] ?? '').toString(),
      identityNumber: (json['identity_number'] ?? '').toString(),
      workLocation: (json['work_location'] ?? '').toString(),
      snvt: (json['snvt'] ?? '').toString(),
      syncStatus: (json['sync_status'] ?? pendingPhotoSyncStatus).toString(),
    );
  }

  AttendancePayload copyWith({
    String? username,
    String? attendanceType,
    DateTime? trustedTimestamp,
    String? attendanceDate,
    String? attendanceTime,
    double? latitude,
    double? longitude,
    String? address,
    bool? isMocked,
    bool? faceDetected,
    bool? ntpVerified,
    String? imagePath,
    String? profileName,
    String? identityType,
    String? identityNumber,
    String? workLocation,
    String? snvt,
    String? syncStatus,
  }) {
    return AttendancePayload(
      username: username ?? this.username,
      attendanceType: attendanceType ?? this.attendanceType,
      trustedTimestamp: trustedTimestamp ?? this.trustedTimestamp,
      attendanceDate: attendanceDate ?? this.attendanceDate,
      attendanceTime: attendanceTime ?? this.attendanceTime,
      latitude: latitude ?? this.latitude,
      longitude: longitude ?? this.longitude,
      address: address ?? this.address,
      isMocked: isMocked ?? this.isMocked,
      faceDetected: faceDetected ?? this.faceDetected,
      ntpVerified: ntpVerified ?? this.ntpVerified,
      imagePath: imagePath ?? this.imagePath,
      profileName: profileName ?? this.profileName,
      identityType: identityType ?? this.identityType,
      identityNumber: identityNumber ?? this.identityNumber,
      workLocation: workLocation ?? this.workLocation,
      snvt: snvt ?? this.snvt,
      syncStatus: syncStatus ?? this.syncStatus,
    );
  }

  @override
  String toString() {
    return 'AttendancePayload(username: $username, type: $attendanceType, attendanceDate: $attendanceDate, attendanceTime: $attendanceTime, time: $trustedTimestamp, lat: $latitude, lon: $longitude, mocked: $isMocked, face: $faceDetected, ntp: $ntpVerified, profileName: $profileName, identityType: $identityType, workLocation: $workLocation, snvt: $snvt, syncStatus: $syncStatus)';
  }
}
