import 'package:aplikasiabsensi/models/special_attendance_request.dart';
import 'package:aplikasiabsensi/screens/special_attendance_request_screen.dart';
import 'package:aplikasiabsensi/services/special_attendance_attachment_picker_service.dart';
import 'package:aplikasiabsensi/services/special_attendance_request_service.dart';
import 'package:aplikasiabsensi/services/upload_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:image_picker/image_picker.dart';

void main() {
  testWidgets(
    'form validates required fields, submits real request, and clears UI on success',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(1200, 2000));
      addTearDown(() => tester.binding.setSurfaceSize(null));

      const imagePath = 'C:/temp/special-request-gallery.png';
      final submittedRequests = <SpecialAttendanceRequest>[];
      final persistedRequests = <SpecialAttendanceRequest>[];
      final requestService = _FakeSpecialAttendanceRequestService(
        onSubmit: (request) async {
          submittedRequests.add(request);
          return const UploadResult(
            success: true,
            message: 'ok',
            outcome: UploadOutcome.success,
          );
        },
        onPersist: (request) async {
          persistedRequests.add(request);
          return request.copyWith(requesterIdentity: 'EMP-001');
        },
      );
      final now = DateTime(2026, 4, 10, 8, 45, 12);

      await tester.pumpWidget(
        MaterialApp(
          home: SpecialAttendanceRequestScreen(
            requestService: requestService,
            nowProvider: () => now,
            initialActiveMonth: DateTime(2026, 4, 1),
            initialSelectedDate: DateTime(2026, 4, 10),
            initialSelectedType: SpecialAttendanceType.sakit,
            attachmentPreviewBuilder: _buildTestPreview,
            attachmentPickerService: _FakeAttachmentPickerService(
              onPick: (source) async =>
                  SpecialAttendanceAttachmentResult.persisted(
                    durablePath: imagePath,
                    source: source,
                    recovered: false,
                  ),
            ),
          ),
        ),
      );

      await tester.tap(
        find.byKey(const ValueKey('special-request-submit-button')),
      );
      await tester.pump();

      expect(find.text('Lampiran gambar wajib dipilih.'), findsOneWidget);
      expect(
        find.byKey(const ValueKey('special-request-type-field')),
        findsOneWidget,
      );

      await tester.tap(
        find.byKey(const ValueKey('special-request-month-next')),
      );
      await tester.pump();
      await tester.tap(
        find.byKey(const ValueKey('special-request-submit-button')),
      );
      await tester.pump();

      expect(
        find.text('Tanggal mulai harus berada dalam bulan Mei 2026.'),
        findsOneWidget,
      );

      await tester.tap(
        find.byKey(const ValueKey('special-request-attachment-gallery')),
      );
      await tester.pump();

      expect(find.text('special-request-gallery.png'), findsOneWidget);

      await tester.tap(
        find.byKey(const ValueKey('special-request-month-previous')),
      );
      await tester.pump();
      await tester.tap(
        find.byKey(const ValueKey('special-request-submit-button')),
      );
      await tester.pump();

      expect(submittedRequests, hasLength(1));
      expect(persistedRequests, hasLength(1));
      expect(submittedRequests.single.type, SpecialAttendanceType.sakit);
      expect(submittedRequests.single.selectedDate, DateTime(2026, 4, 10));
      expect(submittedRequests.single.attendanceTime, '08:45:12');
      expect(submittedRequests.single.attachmentImagePath, imagePath);
      expect(submittedRequests.single.keterangan, isNull);
      expect(submittedRequests.single.createdAt, now);
      expect(submittedRequests.single.updatedAt, now);
      expect(
        persistedRequests.single.toJson(),
        submittedRequests.single.toJson(),
      );
      expect(
        find.text('Pengajuan berhasil dikirim dan disimpan untuk review.'),
        findsOneWidget,
      );
      expect(find.text('Belum ada lampiran dipilih.'), findsOneWidget);
      expect(find.text('special-request-gallery.png'), findsNothing);
      expect(find.text('Sumber: galeri'), findsNothing);
      // Date is cleared after successful submission
      expect(submittedRequests.single.selectedDate, DateTime(2026, 4, 10));
      expect(
        find.text('Tanggal mulai harus berada dalam bulan Mei 2026.'),
        findsNothing,
      );
      expect(find.text('Lampiran gambar wajib dipilih.'), findsNothing);
    },
  );

  testWidgets('submit failure surfaces deterministic error message', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(1200, 2000));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    const imagePath = 'C:/temp/special-request-gallery.png';

    await tester.pumpWidget(
      MaterialApp(
        home: SpecialAttendanceRequestScreen(
          nowProvider: () => DateTime(2026, 4, 10, 8, 45, 12),
          initialActiveMonth: DateTime(2026, 4, 1),
          initialSelectedDate: DateTime(2026, 4, 10),
          initialSelectedType: SpecialAttendanceType.izin,
          attachmentPreviewBuilder: _buildTestPreview,
          requestService: _FakeSpecialAttendanceRequestService(
            onSubmit: (request) async {
              throw const SpecialAttendanceServiceException(
                code: 'submit-failed',
                message: 'Server review queue sedang tidak tersedia.',
              );
            },
          ),
          attachmentPickerService: _FakeAttachmentPickerService(
            onPick: (source) async =>
                SpecialAttendanceAttachmentResult.persisted(
                  durablePath: imagePath,
                  source: source,
                  recovered: false,
                ),
          ),
        ),
      ),
    );

    await tester.tap(
      find.byKey(const ValueKey('special-request-attachment-gallery')),
    );
    await tester.pump();

    await tester.tap(
      find.byKey(const ValueKey('special-request-submit-button')),
    );
    await tester.pump();

    expect(
      find.text(
        'Gagal mengirim pengajuan: Server review queue sedang tidak tersedia.',
      ),
      findsOneWidget,
    );
  });

  testWidgets('lost-data recovery hydrates attachment state on startup', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(1200, 2000));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    const recoveredPath = 'C:/temp/recovered-special-request.png';

    await tester.pumpWidget(
      MaterialApp(
        home: SpecialAttendanceRequestScreen(
          attachmentPreviewBuilder: _buildTestPreview,
          attachmentPickerService: _FakeAttachmentPickerService(
            onRecover: () async =>
                const SpecialAttendanceAttachmentResult.persisted(
                  durablePath: recoveredPath,
                  source: ImageSource.camera,
                  recovered: true,
                ),
          ),
        ),
      ),
    );
    await tester.pump();

    expect(find.text('recovered-special-request.png'), findsOneWidget);
    expect(find.text('Sumber: kamera'), findsOneWidget);
    expect(find.text('Belum ada lampiran dipilih.'), findsNothing);
  });

  testWidgets('attachment chooser updates preview state and remove clears it', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(1200, 2000));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    const imagePath = 'C:/temp/special-request-camera.png';
    final pickedSources = <ImageSource>[];

    await tester.pumpWidget(
      MaterialApp(
        home: SpecialAttendanceRequestScreen(
          initialActiveMonth: DateTime(2026, 4, 1),
          attachmentPreviewBuilder: _buildTestPreview,
          attachmentPickerService: _FakeAttachmentPickerService(
            onPick: (source) async {
              pickedSources.add(source);
              return SpecialAttendanceAttachmentResult.persisted(
                durablePath: imagePath,
                source: source,
                recovered: false,
              );
            },
          ),
        ),
      ),
    );

    expect(find.text('Belum ada lampiran dipilih.'), findsOneWidget);

    await tester.tap(
      find.byKey(const ValueKey('special-request-attachment-camera')),
    );
    await tester.pump();

    expect(pickedSources, [ImageSource.camera]);
    expect(find.text('special-request-camera.png'), findsOneWidget);
    expect(find.text('Sumber: kamera'), findsOneWidget);
    expect(
      find.byKey(const ValueKey('special-request-remove-attachment')),
      findsOneWidget,
    );

    await tester.tap(
      find.byKey(const ValueKey('special-request-remove-attachment')),
    );
    await tester.pump();

    expect(find.text('special-request-camera.png'), findsNothing);
    expect(find.text('Sumber: kamera'), findsNothing);
    expect(find.text('Belum ada lampiran dipilih.'), findsOneWidget);
  });

  testWidgets(
    'multi-day submission creates ONE request with endDate set',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(1200, 2000));
      addTearDown(() => tester.binding.setSurfaceSize(null));

      const imagePath = 'C:/temp/special-request-multiday.png';
      final submittedRequests = <SpecialAttendanceRequest>[];
      final persistedRequests = <SpecialAttendanceRequest>[];
      final requestService = _FakeSpecialAttendanceRequestService(
        onSubmit: (request) async {
          submittedRequests.add(request);
          return const UploadResult(
            success: true,
            message: 'ok',
            outcome: UploadOutcome.success,
          );
        },
        onPersist: (request) async {
          persistedRequests.add(request);
          return request.copyWith(requesterIdentity: 'EMP-002');
        },
      );
      final now = DateTime(2026, 4, 10, 9, 30, 0);

      await tester.pumpWidget(
        MaterialApp(
          home: SpecialAttendanceRequestScreen(
            requestService: requestService,
            nowProvider: () => now,
            initialActiveMonth: DateTime(2026, 4, 1),
            initialSelectedDate: DateTime(2026, 4, 10),
            initialIsMultiDay: true,
            initialEndDate: DateTime(2026, 4, 15),
            initialSelectedType: SpecialAttendanceType.cuti,
            attachmentPreviewBuilder: _buildTestPreview,
            attachmentPickerService: _FakeAttachmentPickerService(
              onPick: (source) async =>
                  SpecialAttendanceAttachmentResult.persisted(
                    durablePath: imagePath,
                    source: source,
                    recovered: false,
                  ),
            ),
          ),
        ),
      );

      await tester.tap(
        find.byKey(const ValueKey('special-request-attachment-gallery')),
      );
      await tester.pump();

      expect(find.text('special-request-multiday.png'), findsOneWidget);

      await tester.tap(
        find.byKey(const ValueKey('special-request-submit-button')),
      );
      await tester.pump();

      expect(submittedRequests, hasLength(1), reason: 'Should submit exactly once for multi-day range');
      expect(persistedRequests, hasLength(1), reason: 'Should persist exactly once for multi-day range');

      final submittedRequest = submittedRequests.single;
      expect(submittedRequest.selectedDate, DateTime(2026, 4, 10), reason: 'Start date should be April 10');
      expect(submittedRequest.endDate, isNotNull, reason: 'End date must be set for multi-day request');
      expect(submittedRequest.endDate, DateTime(2026, 4, 15), reason: 'End date should be April 15');
      expect(submittedRequest.type, SpecialAttendanceType.cuti);
      expect(submittedRequest.attendanceTime, '09:30:00');
      expect(submittedRequest.attachmentImagePath, imagePath);
      expect(submittedRequest.createdAt, now);
      expect(submittedRequest.updatedAt, now);

      expect(
        find.text('Pengajuan berhasil dikirim dan disimpan untuk review.'),
        findsOneWidget,
        reason: 'Success message should be shown for multi-day submission',
      );
    },
  );
}

Widget _buildTestPreview(String attachmentPath) {
  return ColoredBox(
    color: Colors.black12,
    child: Center(child: Text('Preview stub: $attachmentPath')),
  );
}

class _FakeAttachmentPickerService
    extends SpecialAttendanceAttachmentPickerService {
  _FakeAttachmentPickerService({
    Future<SpecialAttendanceAttachmentResult> Function(ImageSource source)?
    onPick,
    Future<SpecialAttendanceAttachmentResult> Function()? onRecover,
  }) : onPick =
           onPick ??
           ((source) async =>
               SpecialAttendanceAttachmentResult.cancelled(source: source)),
       onRecover =
           onRecover ??
           (() async =>
               const SpecialAttendanceAttachmentResult.noRecoveryData());

  final Future<SpecialAttendanceAttachmentResult> Function(ImageSource source)
  onPick;
  final Future<SpecialAttendanceAttachmentResult> Function() onRecover;

  @override
  Future<SpecialAttendanceAttachmentResult> pickAttachment({
    required ImageSource source,
  }) {
    return onPick(source);
  }

  @override
  Future<SpecialAttendanceAttachmentResult> recoverLostAttachment({
    ImageSource sourceHint = ImageSource.camera,
  }) {
    return onRecover();
  }
}

class _FakeSpecialAttendanceRequestService
    extends SpecialAttendanceRequestService {
  _FakeSpecialAttendanceRequestService({
    Future<UploadResult> Function(SpecialAttendanceRequest request)? onSubmit,
    Future<SpecialAttendanceRequest> Function(SpecialAttendanceRequest request)?
    onPersist,
  }) : _onSubmit = onSubmit,
       _onPersist = onPersist;

  final Future<UploadResult> Function(SpecialAttendanceRequest request)?
  _onSubmit;
  final Future<SpecialAttendanceRequest> Function(
    SpecialAttendanceRequest request,
  )?
  _onPersist;

  @override
  Future<UploadResult> submitRequest(SpecialAttendanceRequest request) async {
    final handler = _onSubmit;
    if (handler == null) {
      return const UploadResult(
        success: true,
        message: 'ok',
        outcome: UploadOutcome.success,
      );
    }

    return handler(request);
  }

  @override
  Future<SpecialAttendanceRequest> persistSubmittedRequest(
    SpecialAttendanceRequest request,
  ) async {
    final handler = _onPersist;
    if (handler == null) {
      return request;
    }

    return handler(request);
  }
}
