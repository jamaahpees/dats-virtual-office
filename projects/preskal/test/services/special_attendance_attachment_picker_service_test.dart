import 'dart:io';

import 'package:aplikasiabsensi/services/special_attendance_attachment_picker_service.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:image_picker_platform_interface/image_picker_platform_interface.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late ImagePickerPlatform originalPlatform;
  late _FakeImagePickerPlatform fakePlatform;
  late Directory tempRootDirectory;
  late Directory appDocumentsDirectory;

  setUp(() async {
    originalPlatform = ImagePickerPlatform.instance;
    fakePlatform = _FakeImagePickerPlatform();
    ImagePickerPlatform.instance = fakePlatform;
    tempRootDirectory = await Directory.systemTemp.createTemp(
      'special_attachment_picker_test',
    );
    appDocumentsDirectory = Directory(
      '${tempRootDirectory.path}${Platform.pathSeparator}app_docs',
    );
    await appDocumentsDirectory.create(recursive: true);
  });

  tearDown(() async {
    ImagePickerPlatform.instance = originalPlatform;
    if (await tempRootDirectory.exists()) {
      await tempRootDirectory.delete(recursive: true);
    }
  });

  group('SpecialAttendanceAttachmentPickerService', () {
    test('persists camera picks into durable app-managed storage', () async {
      final transientFile = await _createSourceFile(
        tempRootDirectory,
        fileName: 'camera-cache.jpg',
        bytes: <int>[1, 2, 3, 4],
      );
      fakePlatform.pickImageResult = XFile(transientFile.path);
      final service = _buildService(
        appDocumentsDirectory: appDocumentsDirectory,
        fileNameSuffixBuilder: () => 'camera_test',
      );

      final result = await service.pickAttachment(source: ImageSource.camera);

      expect(result.isPersisted, isTrue);
      expect(result.recovered, isFalse);
      expect(result.source, ImageSource.camera);
      expect(result.durablePath, isNotNull);
      expect(result.durablePath, isNot(transientFile.path));
      expect(result.durablePath, contains('special_request_attachments'));
      expect(
        result.durablePath,
        endsWith('special_request_camera_camera_test.jpg'),
      );
      final durableFile = File(result.durablePath!);
      expect(await durableFile.exists(), isTrue);
      expect(await durableFile.readAsBytes(), <int>[1, 2, 3, 4]);
    });

    test('persists gallery picks into durable app-managed storage', () async {
      final transientFile = await _createSourceFile(
        tempRootDirectory,
        fileName: 'gallery-cache.png',
        bytes: <int>[9, 8, 7],
      );
      fakePlatform.pickImageResult = XFile(transientFile.path);
      final service = _buildService(
        appDocumentsDirectory: appDocumentsDirectory,
        fileNameSuffixBuilder: () => 'gallery_test',
      );

      final result = await service.pickAttachment(source: ImageSource.gallery);

      expect(result.isPersisted, isTrue);
      expect(result.source, ImageSource.gallery);
      expect(result.durablePath, contains('special_request_attachments'));
      expect(
        result.durablePath,
        endsWith('special_request_gallery_gallery_test.png'),
      );
      expect(await File(result.durablePath!).readAsBytes(), <int>[9, 8, 7]);
    });

    test('returns cancelled when picker returns null', () async {
      fakePlatform.pickImageResult = null;
      final service = _buildService(
        appDocumentsDirectory: appDocumentsDirectory,
      );

      final result = await service.pickAttachment(source: ImageSource.gallery);

      expect(result.isCancelled, isTrue);
      expect(result.isPersisted, isFalse);
      expect(result.durablePath, isNull);
      expect(result.source, ImageSource.gallery);
    });

    test('returns failure when picker throws exception', () async {
      fakePlatform.pickImageError = PlatformException(
        code: 'picker_error',
        message: 'boom',
      );
      final service = _buildService(
        appDocumentsDirectory: appDocumentsDirectory,
      );

      final result = await service.pickAttachment(source: ImageSource.camera);

      expect(result.isFailure, isTrue);
      expect(result.isPersisted, isFalse);
      expect(result.durablePath, isNull);
      expect(result.source, ImageSource.camera);
      expect(result.error, isA<PlatformException>());
    });

    test('recovers lost Android picker data into durable storage', () async {
      final transientFile = await _createSourceFile(
        tempRootDirectory,
        fileName: 'lost-cache.jpg',
        bytes: <int>[4, 5, 6],
      );
      fakePlatform.lostDataResponse = LostDataResponse(
        file: XFile(transientFile.path),
      );
      final service = _buildService(
        appDocumentsDirectory: appDocumentsDirectory,
        fileNameSuffixBuilder: () => 'recovery_test',
      );

      final result = await service.recoverLostAttachment();

      expect(result.isPersisted, isTrue);
      expect(result.recovered, isTrue);
      expect(result.source, ImageSource.camera);
      expect(
        result.durablePath,
        endsWith('recovered_special_request_camera_recovery_test.jpg'),
      );
      expect(await File(result.durablePath!).readAsBytes(), <int>[4, 5, 6]);
    });

    test(
      'returns noRecoveryData when Android lost-data cache is empty',
      () async {
        fakePlatform.lostDataResponse = LostDataResponse.empty();
        final service = _buildService(
          appDocumentsDirectory: appDocumentsDirectory,
        );

        final result = await service.recoverLostAttachment();

        expect(result.hasNoRecoveryData, isTrue);
        expect(result.isPersisted, isFalse);
        expect(result.durablePath, isNull);
        expect(result.recovered, isTrue);
      },
    );
  });
}

SpecialAttendanceAttachmentPickerService _buildService({
  required Directory appDocumentsDirectory,
  String Function()? fileNameSuffixBuilder,
}) {
  return SpecialAttendanceAttachmentPickerService(
    documentsDirectoryProvider: () async => appDocumentsDirectory,
    fileNameSuffixBuilder: fileNameSuffixBuilder,
  );
}

Future<File> _createSourceFile(
  Directory rootDirectory, {
  required String fileName,
  required List<int> bytes,
}) async {
  final sourceFile = File(
    '${rootDirectory.path}${Platform.pathSeparator}$fileName',
  );
  await sourceFile.writeAsBytes(bytes);
  return sourceFile;
}

class _FakeImagePickerPlatform extends ImagePickerPlatform {
  XFile? pickImageResult;
  Object? pickImageError;
  LostDataResponse lostDataResponse = LostDataResponse.empty();
  Object? lostDataError;

  @override
  Future<XFile?> getImageFromSource({
    required ImageSource source,
    ImagePickerOptions options = const ImagePickerOptions(),
  }) async {
    final error = pickImageError;
    if (error != null) {
      throw error;
    }

    return pickImageResult;
  }

  @override
  Future<LostDataResponse> getLostData() async {
    final error = lostDataError;
    if (error != null) {
      throw error;
    }

    return lostDataResponse;
  }
}
