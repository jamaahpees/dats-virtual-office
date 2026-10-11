class SpecialAttendanceContract {
  const SpecialAttendanceContract._();

  static const String tableName = 'special_attendance_requests';

  /// Special-request review state is read from Supabase-backed request records.
  ///
  /// Legacy webhook fields are submit-time compatibility fields only and must
  /// stay additive so they do not replace the current normal attendance upload
  /// contract.
  static const String reviewSourceOfTruth =
      'supabase_special_attendance_requests';

  /// Locked route names for downstream UI tasks.
  static const String userSubmissionRoute = '/special-attendance-request';
  static const String userStatusRoute = '/special-attendance-status';
  static const String adminReviewRoute = '/admin-special-attendance-review';

  /// Locked RPC names for downstream Supabase service tasks.
  static const String createRpc = 'pn_create_special_attendance_request';
  static const String userListRpc = 'pn_list_special_attendance_requests';
  static const String userDeleteRpc = 'pn_delete_special_attendance_request';
  static const String adminListRpc = 'pn_admin_list_special_attendance_requests';
  static const String adminListBySessionRpc =
      'pn_admin_list_special_attendance_requests';
  static const String adminReviewRpc =
      'pn_admin_review_special_attendance_request';
  static const String adminReviewBySessionRpc =
      'pn_admin_review_special_attendance_request';

  static const String uniqueConstraintName =
      'special_attendance_requests_requester_identity_type_selected_date_key';

  static const String duplicateConflictMessage =
      'Pengajuan untuk tipe dan tanggal tersebut sudah ada.';

  static const String rejectReasonRequiredMessage =
      'Alasan penolakan wajib diisi saat menolak pengajuan.';

  static const String invalidReviewTransitionMessage =
      'Review hanya bisa diubah dari status pending.';

  static const String deletePendingOnlyMessage =
      'Hanya pengajuan pending milik Anda yang bisa dihapus.';

  /// Contract-level uniqueness: one request per requester, type, and selected
  /// date. [selectedDate] maps to [attendance_date] in serialized payloads.
  static const String uniqueKeyDefinition =
      '(requester_identity, type, selected_date)';
}

class SpecialAttendanceRules {
  const SpecialAttendanceRules._();

  static String? normalizeOptionalText(String? value) {
    final normalized = value?.trim();
    if (normalized == null || normalized.isEmpty) {
      return null;
    }
    return normalized;
  }

  static String? normalizeRejectReason({
    required SpecialAttendanceReviewStatus status,
    String? rejectReason,
  }) {
    final normalized = normalizeOptionalText(rejectReason);
    if (status == SpecialAttendanceReviewStatus.rejected) {
      if (normalized == null) {
        throw ArgumentError(
          'Reject reason is required when review status is rejected.',
        );
      }
      return normalized;
    }

    return null;
  }

  static bool isSelectedDateWithinMonth({
    required DateTime selectedDate,
    required DateTime activeMonth,
  }) {
    final normalizedSelectedDate = DateTime(
      selectedDate.year,
      selectedDate.month,
      selectedDate.day,
    );
    final firstDay = DateTime(activeMonth.year, activeMonth.month, 1);
    final lastDay = DateTime(activeMonth.year, activeMonth.month + 1, 0);

    return !normalizedSelectedDate.isBefore(firstDay) &&
        !normalizedSelectedDate.isAfter(lastDay);
  }
}

class SpecialAttendanceDuplicateKey {
  const SpecialAttendanceDuplicateKey._();

  static String build({
    required String requesterIdentity,
    required SpecialAttendanceType type,
    required DateTime selectedDate,
  }) {
    return '${requesterIdentity.trim()}:${type.value}:${SpecialAttendanceRequest.formatAttendanceDate(selectedDate)}';
  }
}

enum SpecialAttendanceType { izin, sakit, cuti }

extension SpecialAttendanceTypeX on SpecialAttendanceType {
  String get value => name;

  static SpecialAttendanceType fromValue(String value) {
    return SpecialAttendanceType.values.firstWhere(
      (type) => type.value == value.trim().toLowerCase(),
      orElse: () => throw ArgumentError.value(
        value,
        'value',
        'Unknown special attendance type.',
      ),
    );
  }
}

enum SpecialAttendanceReviewStatus { pending, approved, rejected }

extension SpecialAttendanceReviewStatusX on SpecialAttendanceReviewStatus {
  String get value => name;

  static SpecialAttendanceReviewStatus fromValue(String value) {
    return SpecialAttendanceReviewStatus.values.firstWhere(
      (status) => status.value == value.trim().toLowerCase(),
      orElse: () => throw ArgumentError.value(
        value,
        'value',
        'Unknown special attendance review status.',
      ),
    );
  }
}

/// Separate request/review domain for `izin` / `sakit` / `cuti`.
///
/// This contract is intentionally separate from [AttendancePayload] so special
/// requests never fabricate normal attendance-only fields such as geofence,
/// coordinates, or face-detection flags.
class SpecialAttendanceRequest {
  SpecialAttendanceRequest({
    required this.requesterIdentity,
    this.requesterName,
    required this.type,
    required this.selectedDate,
    this.endDate,
    required this.attendanceTime,
    required this.attachmentImagePath,
    String? attachmentUrl,
    String? keterangan,
    this.reviewStatus = SpecialAttendanceReviewStatus.pending,
    String? rejectReason,
    required this.createdAt,
    required this.updatedAt,
  }) : attachmentUrl = SpecialAttendanceRules.normalizeOptionalText(
         attachmentUrl,
       ),
       keterangan = SpecialAttendanceRules.normalizeOptionalText(keterangan),
       rejectReason = SpecialAttendanceRules.normalizeRejectReason(
         status: reviewStatus,
         rejectReason: rejectReason,
       );

  final String requesterIdentity;
  final String? requesterName;
  final SpecialAttendanceType type;
  final DateTime selectedDate;
  final DateTime? endDate;
  final String attendanceTime;
  final String? keterangan;
  final String attachmentImagePath;
  final String? attachmentUrl;
  final SpecialAttendanceReviewStatus reviewStatus;
  final String? rejectReason;
  final DateTime createdAt;
  final DateTime updatedAt;

  /// Jumlah hari pengajuan (1 jika single-day)
  int get dayCount {
    if (endDate == null) return 1;
    return endDate!.difference(selectedDate).inDays + 1;
  }

  static String _twoDigits(int value) => value.toString().padLeft(2, '0');

  static String formatAttendanceDate(DateTime value) {
    final localValue = value.toLocal();
    return '${localValue.year}-${_twoDigits(localValue.month)}-${_twoDigits(localValue.day)}';
  }

  String get attendanceDate => formatAttendanceDate(selectedDate);

  String get uniqueKey => SpecialAttendanceDuplicateKey.build(
    requesterIdentity: requesterIdentity,
    type: type,
    selectedDate: selectedDate,
  );

  Map<String, dynamic> toJson() {
    return {
      'requester_identity': requesterIdentity,
      'requester_name': requesterName,
      'type': type.value,
      'selected_date': selectedDate.toIso8601String(),
      'end_date': endDate?.toIso8601String(),
      'attendance_date': attendanceDate,
      'attendance_time': attendanceTime,
      'keterangan': keterangan,
      'attachment_image_path': attachmentImagePath,
      'attachment_url': attachmentUrl,
      'review_status': reviewStatus.value,
      'reject_reason': rejectReason,
      'created_at': createdAt.toIso8601String(),
      'updated_at': updatedAt.toIso8601String(),
    };
  }

  factory SpecialAttendanceRequest.fromJson(Map<String, dynamic> json) {
    final selectedDateRaw =
        json['selected_date'] ?? json['attendance_date'] ?? json['created_at'];
    final endDateRaw = json['end_date'];

    return SpecialAttendanceRequest(
      requesterIdentity: (json['requester_identity'] ?? '').toString(),
      requesterName: SpecialAttendanceRules.normalizeOptionalText(
        json['requester_name']?.toString() ??
            json['requester_full_name']?.toString() ??
            json['full_name']?.toString(),
      ),
      type: SpecialAttendanceTypeX.fromValue((json['type'] ?? '').toString()),
      selectedDate: DateTime.parse(selectedDateRaw.toString()),
      endDate: endDateRaw != null && endDateRaw.toString().isNotEmpty
          ? DateTime.tryParse(endDateRaw.toString())
          : null,
      attendanceTime: (json['attendance_time'] ?? '').toString(),
      keterangan: json['keterangan']?.toString(),
      attachmentImagePath: (json['attachment_image_path'] ?? '').toString(),
      attachmentUrl:
          json['attachment_url']?.toString() ??
          json['attachmentUrl']?.toString() ??
          json['webViewLink']?.toString() ??
          json['web_view_link']?.toString(),
      reviewStatus: SpecialAttendanceReviewStatusX.fromValue(
        (json['review_status'] ?? SpecialAttendanceReviewStatus.pending.value)
            .toString(),
      ),
      rejectReason: json['reject_reason']?.toString(),
      createdAt: DateTime.parse((json['created_at'] ?? '').toString()),
      updatedAt: DateTime.parse((json['updated_at'] ?? '').toString()),
    );
  }

  SpecialAttendanceRequest copyWith({
    String? requesterIdentity,
    Object? requesterName = _sentinel,
    SpecialAttendanceType? type,
    DateTime? selectedDate,
    Object? endDate = _sentinel,
    String? attendanceTime,
    Object? keterangan = _sentinel,
    String? attachmentImagePath,
    Object? attachmentUrl = _sentinel,
    SpecialAttendanceReviewStatus? reviewStatus,
    Object? rejectReason = _sentinel,
    DateTime? createdAt,
    DateTime? updatedAt,
  }) {
    final nextReviewStatus = reviewStatus ?? this.reviewStatus;
    final nextRejectReason = identical(rejectReason, _sentinel)
        ? this.rejectReason
        : rejectReason as String?;

    return SpecialAttendanceRequest(
      requesterIdentity: requesterIdentity ?? this.requesterIdentity,
      requesterName: identical(requesterName, _sentinel)
          ? this.requesterName
          : requesterName as String?,
      type: type ?? this.type,
      selectedDate: selectedDate ?? this.selectedDate,
      endDate: identical(endDate, _sentinel)
          ? this.endDate
          : endDate as DateTime?,
      attendanceTime: attendanceTime ?? this.attendanceTime,
      keterangan: identical(keterangan, _sentinel)
          ? this.keterangan
          : keterangan as String?,
      attachmentImagePath: attachmentImagePath ?? this.attachmentImagePath,
      attachmentUrl: identical(attachmentUrl, _sentinel)
          ? this.attachmentUrl
          : attachmentUrl as String?,
      reviewStatus: nextReviewStatus,
      rejectReason: nextRejectReason,
      createdAt: createdAt ?? this.createdAt,
      updatedAt: updatedAt ?? this.updatedAt,
    );
  }
}

const Object _sentinel = Object();
