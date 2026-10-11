import 'dart:io';

import 'package:image_picker/image_picker.dart';
import 'package:path_provider/path_provider.dart';

enum SpecialAttendanceAttachmentResolution {
  persisted,
  cancelled,
  noRecoveryData,
  failure,
}

class SpecialAttendanceAttachmentResult {
  const SpecialAttendanceAttachmentResult._({
    required this.resolution,
    this.durablePath,
    this.source,
    this.recovered = false,
    this.error,
    this.stackTrace,
  });

  const SpecialAttendanceAttachmentResult.persisted({
    required String durablePath,
    required ImageSource source,
    required bool recovered,
  }) : this._(
         resolution: SpecialAttendanceAttachmentResolution.persisted,
         durablePath: durablePath,
         source: source,
         recovered: recovered,
       );

  const SpecialAttendanceAttachmentResult.cancelled({
    required ImageSource source,
  }) : this._(
         resolution: SpecialAttendanceAttachmentResolution.cancelled,
         source: source,
       );

  const SpecialAttendanceAttachmentResult.noRecoveryData()
    : this._(
        resolution: SpecialAttendanceAttachmentResolution.noRecoveryData,
        recovered: true,
      );

  const SpecialAttendanceAttachmentResult.failure({
    ImageSource? source,
    required Object error,
    required StackTrace stackTrace,
    bool recovered = false,
  }) : this._(
         resolution: SpecialAttendanceAttachmentResolution.failure,
         source: source,
         error: error,
         stackTrace: stackTrace,
         recovered: recovered,
       );

  final SpecialAttendanceAttachmentResolution resolution;
  final String? durablePath;
  final ImageSource? source;
  final bool recovered;
  final Object? error;
  final StackTrace? stackTrace;

  bool get isPersisted =>
      resolution == SpecialAttendanceAttachmentResolution.persisted;
  bool get isCancelled =>
      resolution == SpecialAttendanceAttachmentResolution.cancelled;
  bool get hasNoRecoveryData =>
      resolution == SpecialAttendanceAttachmentResolution.noRecoveryData;
  bool get isFailure =>
      resolution == SpecialAttendanceAttachmentResolution.failure;
}

class SpecialAttendanceAttachmentPickerService {
  SpecialAttendanceAttachmentPickerService({
    ImagePicker? picker,
    Future<Directory> Function()? documentsDirectoryProvider,
    String Function()? fileNameSuffixBuilder,
  }) : _picker = picker ?? ImagePicker(),
       _documentsDirectoryProvider =
           documentsDirectoryProvider ?? getApplicationDocumentsDirectory,
       _fileNameSuffixBuilder =
           fileNameSuffixBuilder ?? _defaultFileNameSuffixBuilder;

  final ImagePicker _picker;
  final Future<Directory> Function() _documentsDirectoryProvider;
  final String Function() _fileNameSuffixBuilder;

  static String _defaultFileNameSuffixBuilder() {
    return DateTime.now().microsecondsSinceEpoch.toString();
  }

  Future<SpecialAttendanceAttachmentResult> pickAttachment({
    required ImageSource source,
  }) async {
    try {
      final pickedFile = await _picker.pickImage(source: source);
      if (pickedFile == null) {
        return SpecialAttendanceAttachmentResult.cancelled(source: source);
      }

      return _persistPickedFile(
        pickedFile: pickedFile,
        source: source,
        recovered: false,
      );
    } catch (error, stackTrace) {
      return SpecialAttendanceAttachmentResult.failure(
        source: source,
        error: error,
        stackTrace: stackTrace,
      );
    }
  }

  Future<SpecialAttendanceAttachmentResult> recoverLostAttachment({
    ImageSource sourceHint = ImageSource.camera,
  }) async {
    try {
      final response = await _picker.retrieveLostData();
      if (response.isEmpty) {
        return const SpecialAttendanceAttachmentResult.noRecoveryData();
      }

      final recoveredFile = response.file;
      if (recoveredFile != null) {
        return _persistPickedFile(
          pickedFile: recoveredFile,
          source: sourceHint,
          recovered: true,
        );
      }

      final recoveredFiles = response.files;
      if (recoveredFiles != null && recoveredFiles.isNotEmpty) {
        return _persistPickedFile(
          pickedFile: recoveredFiles.first,
          source: sourceHint,
          recovered: true,
        );
      }

      final exception = response.exception;
      if (exception != null) {
        return SpecialAttendanceAttachmentResult.failure(
          source: sourceHint,
          error: exception,
          stackTrace: StackTrace.current,
          recovered: true,
        );
      }

      return const SpecialAttendanceAttachmentResult.noRecoveryData();
    } catch (error, stackTrace) {
      return SpecialAttendanceAttachmentResult.failure(
        source: sourceHint,
        error: error,
        stackTrace: stackTrace,
        recovered: true,
      );
    }
  }

  Future<SpecialAttendanceAttachmentResult> _persistPickedFile({
    required XFile pickedFile,
    required ImageSource source,
    required bool recovered,
  }) async {
    final documentsDirectory = await _documentsDirectoryProvider();
    final attachmentDirectory = Directory(
      '${documentsDirectory.path}${Platform.pathSeparator}special_request_attachments',
    );
    if (!await attachmentDirectory.exists()) {
      await attachmentDirectory.create(recursive: true);
    }

    final extension = _fileExtensionForPath(pickedFile.path);
    final origin = source == ImageSource.camera ? 'camera' : 'gallery';
    final recoveryPrefix = recovered ? 'recovered_' : '';
    final durableFile = File(
      '${attachmentDirectory.path}${Platform.pathSeparator}${recoveryPrefix}special_request_${origin}_${_fileNameSuffixBuilder()}$extension',
    );

    await File(pickedFile.path).copy(durableFile.path);

    return SpecialAttendanceAttachmentResult.persisted(
      durablePath: durableFile.path,
      source: source,
      recovered: recovered,
    );
  }

  String _fileExtensionForPath(String path) {
    final forwardSlashIndex = path.lastIndexOf('/');
    final backwardSlashIndex = path.lastIndexOf('\\');
    final separatorIndex = forwardSlashIndex > backwardSlashIndex
        ? forwardSlashIndex
        : backwardSlashIndex;
    final fileName = separatorIndex >= 0
        ? path.substring(separatorIndex + 1)
        : path;
    final dotIndex = fileName.lastIndexOf('.');

    if (dotIndex <= 0) {
      return '.jpg';
    }

    return fileName.substring(dotIndex);
  }
}
