import 'dart:io';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../models/special_attendance_request.dart';
import '../services/special_attendance_attachment_picker_service.dart';
import '../services/special_attendance_offline_sync_service.dart';
import '../services/special_attendance_request_service.dart';
import '../services/upload_service.dart';
import '../utils/constants.dart';

class SpecialAttendanceRequestScreen extends StatefulWidget {
  const SpecialAttendanceRequestScreen({
    super.key,
    SpecialAttendanceAttachmentPickerService? attachmentPickerService,
    SpecialAttendanceRequestService? requestService,
    DateTime Function()? nowProvider,
    DateTime? initialActiveMonth,
    DateTime? initialSelectedDate,
    SpecialAttendanceType? initialSelectedType,
    bool? initialIsMultiDay,
    DateTime? initialEndDate,
    Widget Function(String attachmentPath)? attachmentPreviewBuilder,
  }) : _attachmentPickerService = attachmentPickerService,
       _requestService = requestService,
       _nowProvider = nowProvider,
       _initialActiveMonth = initialActiveMonth,
       _initialSelectedDate = initialSelectedDate,
       _initialSelectedType = initialSelectedType,
       _initialIsMultiDay = initialIsMultiDay,
       _initialEndDate = initialEndDate,
       _attachmentPreviewBuilder = attachmentPreviewBuilder;

  final SpecialAttendanceAttachmentPickerService? _attachmentPickerService;
  final SpecialAttendanceRequestService? _requestService;
  final DateTime Function()? _nowProvider;
  final DateTime? _initialActiveMonth;
  final DateTime? _initialSelectedDate;
  final SpecialAttendanceType? _initialSelectedType;
  final bool? _initialIsMultiDay;
  final DateTime? _initialEndDate;
  final Widget Function(String attachmentPath)? _attachmentPreviewBuilder;

  @override
  State<SpecialAttendanceRequestScreen> createState() =>
      _SpecialAttendanceRequestScreenState();
}

class _SpecialAttendanceRequestScreenState
    extends State<SpecialAttendanceRequestScreen> {
  static const List<String> _monthNames = <String>[
    'Januari',
    'Februari',
    'Maret',
    'April',
    'Mei',
    'Juni',
    'Juli',
    'Agustus',
    'September',
    'Oktober',
    'November',
    'Desember',
  ];

  static const List<String> _weekdayNames = <String>[
    'Senin',
    'Selasa',
    'Rabu',
    'Kamis',
    'Jumat',
    'Sabtu',
    'Minggu',
  ];

  final GlobalKey<FormState> _formKey = GlobalKey<FormState>();
  final TextEditingController _keteranganController = TextEditingController();
  late final SpecialAttendanceAttachmentPickerService _attachmentPickerService;
  late final SpecialAttendanceRequestService _requestService;
  late final SpecialAttendanceOfflineSyncService _offlineSyncService;
  late final DateTime Function() _nowProvider;

  late DateTime _activeMonth;
  DateTime? _selectedDate;
  bool _isMultiDay = false;
  DateTime? _endDate;
  SpecialAttendanceType? _selectedType;
  String? _attachmentPath;
  String? _attachmentSourceLabel;
  bool _showValidationErrors = false;
  bool _isPickingAttachment = false;
  bool _isSubmitting = false;
  int _typeFieldResetVersion = 0;
  List<SpecialAttendanceType> _allowedTypes = SpecialAttendanceType.values.toList();

  @override
  void initState() {
    super.initState();
    _attachmentPickerService =
        widget._attachmentPickerService ??
        SpecialAttendanceAttachmentPickerService();
    _requestService =
        widget._requestService ?? SpecialAttendanceRequestService();
    _offlineSyncService = SpecialAttendanceOfflineSyncService();
    _nowProvider = widget._nowProvider ?? DateTime.now;

    final seedMonth = widget._initialActiveMonth ?? _nowProvider();
    _activeMonth = DateTime(seedMonth.year, seedMonth.month, 1);
    _selectedType = widget._initialSelectedType;
    _selectedDate = widget._initialSelectedDate == null
        ? null
        : DateTime(
            widget._initialSelectedDate!.year,
            widget._initialSelectedDate!.month,
            widget._initialSelectedDate!.day,
          );
    _isMultiDay = widget._initialIsMultiDay ?? false;
    _endDate = widget._initialEndDate == null
        ? null
        : DateTime(
            widget._initialEndDate!.year,
            widget._initialEndDate!.month,
            widget._initialEndDate!.day,
          );

    _recoverLostAttachmentOnStartup();
    _loadAllowedTypes();
  }

  Future<void> _loadAllowedTypes() async {
    final prefs = await SharedPreferences.getInstance();
    final permIzin = prefs.getBool(kPrefSpecialPermIzin) ?? true;
    final permSakit = prefs.getBool(kPrefSpecialPermSakit) ?? true;
    final permCuti = prefs.getBool(kPrefSpecialPermCuti) ?? true;

    final types = <SpecialAttendanceType>[];
    if (permIzin) types.add(SpecialAttendanceType.izin);
    if (permSakit) types.add(SpecialAttendanceType.sakit);
    if (permCuti) types.add(SpecialAttendanceType.cuti);

    if (!mounted) return;
    setState(() {
      _allowedTypes = types.isEmpty ? SpecialAttendanceType.values.toList() : types;
      // Auto-select jika hanya 1 tipe yang diizinkan
      if (_allowedTypes.length == 1 && _selectedType == null) {
        _selectedType = _allowedTypes.first;
      }
      // Reset selected type jika tidak lagi diizinkan
      if (_selectedType != null && !_allowedTypes.contains(_selectedType)) {
        _selectedType = null;
      }
    });
  }

  @override
  void dispose() {
    _keteranganController.dispose();
    super.dispose();
  }

  String _monthLabel(DateTime value) =>
      '${_monthNames[value.month - 1]} ${value.year}';

  String _dateLabel(DateTime value) =>
      '${_weekdayNames[value.weekday - 1]}, ${value.day} ${_monthNames[value.month - 1]} ${value.year}';

  String? _dateErrorText() {
    if (_selectedDate == null) {
      return 'Pilih tanggal pengajuan.';
    }

    if (!SpecialAttendanceRules.isSelectedDateWithinMonth(
      selectedDate: _selectedDate!,
      activeMonth: _activeMonth,
    )) {
      return 'Tanggal mulai harus berada dalam bulan ${_monthLabel(_activeMonth)}.';
    }

    if (_isMultiDay) {
      if (_endDate == null) {
        return 'Pilih tanggal akhir (selesai).';
      }
      if (_endDate!.isBefore(_selectedDate!)) {
        return 'Tanggal akhir tidak boleh mendahului tanggal mulai.';
      }
      if (!SpecialAttendanceRules.isSelectedDateWithinMonth(
        selectedDate: _endDate!,
        activeMonth: _activeMonth,
      )) {
        return 'Tanggal akhir harus berada dalam bulan ${_monthLabel(_activeMonth)}.';
      }
    }

    return null;
  }

  String? _attachmentErrorText() {
    if (_attachmentPath == null || _attachmentPath!.trim().isEmpty) {
      return 'Lampiran gambar wajib dipilih.';
    }

    return null;
  }

  InputDecoration _inputDecoration({
    required String label,
    String? helperText,
    String? errorText,
  }) {
    return InputDecoration(
      labelText: label,
      helperText: helperText,
      errorText: errorText,
      border: const OutlineInputBorder(),
      alignLabelWithHint: true,
    );
  }

  String _formatAttendanceTime(DateTime value) {
    final localValue = value.toLocal();
    final hours = localValue.hour.toString().padLeft(2, '0');
    final minutes = localValue.minute.toString().padLeft(2, '0');
    final seconds = localValue.second.toString().padLeft(2, '0');
    return '$hours:$minutes:$seconds';
  }

  String _sourceLabel(ImageSource source) {
    return source == ImageSource.camera ? 'kamera' : 'galeri';
  }

  String _describeError(Object error) {
    if (error is SpecialAttendanceServiceException) {
      return error.message;
    }

    final message = error.toString().trim();
    if (message.startsWith('Exception: ')) {
      return message.substring('Exception: '.length).trim();
    }

    return message;
  }

  void _showSnackBarMessage(String message) {
    if (!mounted) return;

    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  Future<void> _recoverLostAttachmentOnStartup() async {
    final result = await _attachmentPickerService.recoverLostAttachment();
    if (!mounted) return;

    if (result.isPersisted &&
        result.durablePath != null &&
        result.source != null) {
      setState(() {
        _attachmentPath = result.durablePath;
        _attachmentSourceLabel = _sourceLabel(result.source!);
      });
      return;
    }

    if (result.isFailure) {
      _showSnackBarMessage(
        'Gagal memulihkan lampiran sebelumnya: ${_describeError(result.error ?? 'Unknown error')}',
      );
    }
  }

  void _shiftMonth(int delta) {
    setState(() {
      _activeMonth = DateTime(_activeMonth.year, _activeMonth.month + delta, 1);
    });
  }

  Future<void> _pickDate({bool isEndDate = false}) async {
    final firstDay = DateTime(_activeMonth.year, _activeMonth.month, 1);
    final lastDay = DateTime(_activeMonth.year, _activeMonth.month + 1, 0);
    final currentSelection = isEndDate ? _endDate : _selectedDate;
    final fallbackDate = isEndDate && _selectedDate != null ? _selectedDate! : firstDay;
    
    final initialDate =
        currentSelection != null &&
            SpecialAttendanceRules.isSelectedDateWithinMonth(
              selectedDate: currentSelection,
              activeMonth: _activeMonth,
            )
        ? currentSelection
        : fallbackDate;

    final picked = await showDatePicker(
      context: context,
      initialDate: initialDate,
      firstDate: firstDay,
      lastDate: lastDay,
      selectableDayPredicate: (candidate) =>
          SpecialAttendanceRules.isSelectedDateWithinMonth(
            selectedDate: candidate,
            activeMonth: _activeMonth,
          ),
      helpText: isEndDate ? 'Pilih Tanggal Akhir' : 'Pilih Tanggal Mulai',
    );

    if (!mounted || picked == null) return;

    setState(() {
      if (isEndDate) {
        _endDate = DateTime(picked.year, picked.month, picked.day);
      } else {
        _selectedDate = DateTime(picked.year, picked.month, picked.day);
      }
    });
  }

  Future<void> _handleAttachmentPick(ImageSource source) async {
    setState(() {
      _isPickingAttachment = true;
    });

    late final SpecialAttendanceAttachmentResult result;
    try {
      result = await _attachmentPickerService.pickAttachment(source: source);
    } finally {
      if (mounted) {
        setState(() => _isPickingAttachment = false);
      }
    }

    if (!mounted) return;

    if (result.isPersisted && result.durablePath != null) {
      setState(() {
        _attachmentPath = result.durablePath;
        _attachmentSourceLabel = _sourceLabel(source);
      });
      return;
    }

    if (result.isCancelled || result.hasNoRecoveryData) {
      return;
    }

    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(content: Text('Gagal memilih lampiran: ${result.error}')),
      );
  }

  void _removeAttachment() {
    setState(() {
      _attachmentPath = null;
      _attachmentSourceLabel = null;
    });
  }

  Future<void> _submit() async {
    setState(() {
      _showValidationErrors = true;
    });

    final isTypeValid = _formKey.currentState?.validate() ?? false;
    final isDateValid = _dateErrorText() == null;
    final isAttachmentValid = _attachmentErrorText() == null;
    if (!isTypeValid || !isDateValid || !isAttachmentValid) {
      return;
    }

    final selectedType = _selectedType;
    final selectedDate = _selectedDate;
    final attachmentPath = _attachmentPath;
    if (selectedType == null ||
        selectedDate == null ||
        attachmentPath == null) {
      return;
    }

    setState(() => _isSubmitting = true);

    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (context) => const AlertDialog(
        content: Row(
          children: [
            CircularProgressIndicator(),
            SizedBox(width: 24),
            Expanded(child: Text('Dalam proses, silakan menunggu...')),
          ],
        ),
      ),
    );

    final timestamp = _nowProvider();
    final normalizedStartDate = DateTime(selectedDate.year, selectedDate.month, selectedDate.day);
    final normalizedEndDate = _isMultiDay && _endDate != null
        ? DateTime(_endDate!.year, _endDate!.month, _endDate!.day)
        : null;

    final request = SpecialAttendanceRequest(
      requesterIdentity: '',
      type: selectedType,
      selectedDate: normalizedStartDate,
      endDate: normalizedEndDate,
      attendanceTime: _formatAttendanceTime(timestamp),
      attachmentImagePath: attachmentPath,
      keterangan: _keteranganController.text,
      createdAt: timestamp,
      updatedAt: timestamp,
    );

    bool success = false;
    bool isDuplicate = false;
    bool isOffline = false;
    String? errorDetail;

    try {
      final uploadResult = await _requestService.submitRequest(request);
      if (!uploadResult.success) {
        if (uploadResult.outcome == UploadOutcome.retryableNetworkFailure) {
          await _offlineSyncService.enqueue(request);
          isOffline = true;
        }
      } else {
        try {
          await _requestService.persistSubmittedRequest(
            request.copyWith(attachmentUrl: uploadResult.attachmentUrl),
          );
          success = true;
        } catch (error) {
          if (error is SpecialAttendanceServiceException && error.code == 'duplicate-request') {
            isDuplicate = true;
          } else {
            // Network error during persistence but webhook succeeded.
            await _offlineSyncService.enqueue(
              request.copyWith(attachmentUrl: uploadResult.attachmentUrl),
            );
            isOffline = true;
          }
        }
      }
    } catch (error) {
      if (error is SpecialAttendanceServiceException) {
        errorDetail = error.message;
      }
    }

    if (mounted) Navigator.pop(context);
    if (!mounted) return;

    _clearForm();

    String message = '';
    if (success) {
      message = 'Pengajuan berhasil dikirim dan disimpan untuk review.';
    } else if (isDuplicate) {
      message = 'Pengajuan ditolak! Tanggal sudah terdaftar.';
    } else if (isOffline) {
      message = 'Server tidak terhubung. Pengajuan diletakkan di antrean sinkron offline.';
    } else {
      message = errorDetail != null
          ? 'Gagal mengirim pengajuan: $errorDetail'
          : 'Gagal mengirim pengajuan.';
    }

    _showSnackBarMessage(message);

    if (mounted) {
      setState(() => _isSubmitting = false);
    }
  }

  void _clearForm() {
    setState(() {
      _selectedType = null;
      _selectedDate = null;
      _isMultiDay = false;
      _endDate = null;
      _attachmentPath = null;
      _attachmentSourceLabel = null;
      _showValidationErrors = false;
      _typeFieldResetVersion += 1;
    });
    _keteranganController.clear();
  }

  Widget _buildMonthSelector(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(16),
        color: Colors.white,
        border: Border.all(color: const Color(0xFFE5E7EB), width: 0.5),
      ),
      child: Row(
        children: [
          IconButton(
            key: const ValueKey('special-request-month-previous'),
            tooltip: 'Bulan sebelumnya',
            onPressed: () => _shiftMonth(-1),
            icon: const Icon(Icons.chevron_left),
          ),
          Expanded(
            child: Column(
              children: [
                Text(
                  'Bulan Pengajuan',
                  style: Theme.of(context).textTheme.labelLarge,
                ),
                const SizedBox(height: 4),
                Text(
                  _monthLabel(_activeMonth),
                  key: const ValueKey('special-request-active-month'),
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ],
            ),
          ),
          IconButton(
            key: const ValueKey('special-request-month-next'),
            tooltip: 'Bulan berikutnya',
            onPressed: () => _shiftMonth(1),
            icon: const Icon(Icons.chevron_right),
          ),
        ],
      ),
    );
  }

  Widget _buildAttachmentPreview(BuildContext context) {
    final path = _attachmentPath;
    if (path == null) {
      return Container(
        width: double.infinity,
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(12),
          color: Theme.of(context).colorScheme.surfaceContainerHigh,
        ),
        child: const Text('Belum ada lampiran dipilih.'),
      );
    }

    final fileName = path.split(RegExp(r'[\\/]')).last;
    final previewWidget =
        widget._attachmentPreviewBuilder?.call(path) ??
        Image.file(
          File(path),
          fit: BoxFit.cover,
          errorBuilder: (context, error, stackTrace) {
            return Container(
              color: Theme.of(context).colorScheme.surfaceContainerHigh,
              alignment: Alignment.center,
              child: const Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(Icons.image_outlined, size: 42),
                  SizedBox(height: 8),
                  Text('Preview lampiran tidak tersedia'),
                ],
              ),
            );
          },
        );

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: Theme.of(context).colorScheme.outlineVariant),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ClipRRect(
            borderRadius: BorderRadius.circular(10),
            child: SizedBox(
              height: 180,
              width: double.infinity,
              child: previewWidget,
            ),
          ),
          const SizedBox(height: 12),
          Text(
            fileName,
            key: const ValueKey('special-request-attachment-name'),
            style: Theme.of(
              context,
            ).textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700),
          ),
          if (_attachmentSourceLabel != null) ...[
            const SizedBox(height: 4),
            Text('Sumber: $_attachmentSourceLabel'),
          ],
          const SizedBox(height: 12),
          OutlinedButton.icon(
            key: const ValueKey('special-request-remove-attachment'),
            onPressed: _removeAttachment,
            icon: const Icon(Icons.delete_outline),
            label: const Text('Hapus Lampiran'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final dateErrorText = _showValidationErrors ? _dateErrorText() : null;
    final attachmentErrorText = _showValidationErrors
        ? _attachmentErrorText()
        : null;

    return Scaffold(
      key: const ValueKey('special-request-screen'),
      appBar: AppBar(title: const Text('Pengajuan Izin / Sakit / Cuti')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Isi form pengajuan khusus tanpa mengubah alur absensi kamera reguler.',
              style: TextStyle(
                fontSize: 13,
                color: const Color(0xFF9CA3AF),
              ),
            ),
            const SizedBox(height: 16),
            Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  KeyedSubtree(
                    key: ValueKey(
                      'special-request-type-field-reset-$_typeFieldResetVersion',
                    ),
                    child: DropdownButtonFormField<SpecialAttendanceType>(
                      key: const ValueKey('special-request-type-field'),
                      initialValue: _selectedType,
                      decoration: _inputDecoration(
                        label: 'Tipe Pengajuan',
                        helperText: 'Pilih izin, sakit, atau cuti.',
                      ),
                      items: _allowedTypes.map((type) {
                        final label = switch (type) {
                          SpecialAttendanceType.izin => 'Izin',
                          SpecialAttendanceType.sakit => 'Sakit',
                          SpecialAttendanceType.cuti => 'Cuti',
                        };
                        return DropdownMenuItem(
                          value: type,
                          child: Text(label),
                        );
                      }).toList(),
                      validator: (value) {
                        if (value == null) {
                          return 'Pilih tipe pengajuan terlebih dahulu.';
                        }
                        return null;
                      },
                      onChanged: (value) {
                        setState(() {
                          _selectedType = value;
                        });
                      },
                    ),
                  ),
                  const SizedBox(height: 16),
                  _buildMonthSelector(context),
                  const SizedBox(height: 16),
                  InputDecorator(
                    decoration: _inputDecoration(
                      label: 'Tanggal Pengajuan',
                      helperText:
                          'Pilih tanggal di dalam bulan ${_monthLabel(_activeMonth)}.',
                      errorText: dateErrorText,
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        SwitchListTile(
                          contentPadding: EdgeInsets.zero,
                          title: const Text('Lebih dari 1 hari?'),
                          subtitle: const Text('Pilih ini untuk pengajuan multi-hari'),
                          value: _isMultiDay,
                          onChanged: (value) {
                            setState(() {
                              _isMultiDay = value;
                              if (!value) _endDate = null;
                            });
                          },
                        ),
                        const Divider(),
                        const SizedBox(height: 8),
                        
                        // Pick Start Date
                        Text(
                          _selectedDate == null
                              ? 'Tanggal Mulai: Belum dipilih'
                              : 'Tanggal Mulai: ${_dateLabel(_selectedDate!)}',
                          style: Theme.of(context).textTheme.titleSmall,
                        ),
                        const SizedBox(height: 8),
                        OutlinedButton.icon(
                          key: const ValueKey('special-request-date-picker'),
                          onPressed: () => _pickDate(isEndDate: false),
                          icon: const Icon(Icons.calendar_month_outlined),
                          label: const Text('Pilih Tanggal Mulai'),
                        ),
                        
                        // Pick End Date (Conditional)
                        if (_isMultiDay) ...[
                          const SizedBox(height: 16),
                          Text(
                            _endDate == null
                                ? 'Tanggal Akhir: Belum dipilih'
                                : 'Tanggal Akhir: ${_dateLabel(_endDate!)}',
                            style: Theme.of(context).textTheme.titleSmall,
                          ),
                          const SizedBox(height: 8),
                          OutlinedButton.icon(
                            key: const ValueKey('special-request-end-date-picker'),
                            onPressed: () => _pickDate(isEndDate: true),
                            icon: const Icon(Icons.calendar_month_outlined),
                            label: const Text('Pilih Tanggal Akhir'),
                          ),
                        ],

                        // Days Calculation Badge
                        if (_isMultiDay && _selectedDate != null && _endDate != null && !_endDate!.isBefore(_selectedDate!)) ...[
                          const SizedBox(height: 16),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                            decoration: BoxDecoration(
                              color: Theme.of(context).colorScheme.primaryContainer,
                              borderRadius: BorderRadius.circular(8),
                            ),
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(Icons.date_range, size: 18, color: Theme.of(context).colorScheme.onPrimaryContainer),
                                const SizedBox(width: 8),
                                Text(
                                  'Berlaku untuk ${_endDate!.difference(_selectedDate!).inDays + 1} hari',
                                  style: TextStyle(
                                    color: Theme.of(context).colorScheme.onPrimaryContainer,
                                    fontWeight: FontWeight.bold,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                  const SizedBox(height: 16),
                  TextFormField(
                    key: const ValueKey('special-request-keterangan-field'),
                    controller: _keteranganController,
                    minLines: 3,
                    maxLines: 4,
                    decoration: _inputDecoration(
                      label: 'Keterangan (opsional)',
                      helperText:
                          'Tambahkan catatan bila perlu. Boleh dikosongkan.',
                    ),
                  ),
                  const SizedBox(height: 16),
                  InputDecorator(
                    decoration: _inputDecoration(
                      label: 'Lampiran Gambar',
                      helperText:
                          'Pilih sumber lampiran dari kamera atau galeri.',
                      errorText: attachmentErrorText,
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Wrap(
                          spacing: 12,
                          runSpacing: 12,
                          children: [
                            OutlinedButton.icon(
                              key: const ValueKey(
                                'special-request-attachment-camera',
                              ),
                              onPressed: _isPickingAttachment
                                  ? null
                                  : () => _handleAttachmentPick(
                                      ImageSource.camera,
                                    ),
                              icon: const Icon(Icons.photo_camera_outlined),
                              label: const Text('Kamera'),
                            ),
                            OutlinedButton.icon(
                              key: const ValueKey(
                                'special-request-attachment-gallery',
                              ),
                              onPressed: _isPickingAttachment
                                  ? null
                                  : () => _handleAttachmentPick(
                                      ImageSource.gallery,
                                    ),
                              icon: const Icon(Icons.photo_library_outlined),
                              label: const Text('Galeri'),
                            ),
                            if (_isPickingAttachment)
                              const Padding(
                                padding: EdgeInsets.only(top: 10),
                                child: SizedBox(
                                  width: 20,
                                  height: 20,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                  ),
                                ),
                              ),
                          ],
                        ),
                        const SizedBox(height: 16),
                        _buildAttachmentPreview(context),
                      ],
                    ),
                  ),
                  const SizedBox(height: 16),
                  SizedBox(
                    width: double.infinity,
                    child: Container(
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(14),
                        gradient: const LinearGradient(
                          colors: [Color(0xFF2563EB), Color(0xFF1D4ED8)],
                        ),
                        boxShadow: [
                          BoxShadow(
                            color: const Color(0xFF2563EB).withValues(alpha: 0.30),
                            blurRadius: 12,
                            offset: const Offset(0, 4),
                          ),
                        ],
                      ),
                      child: FilledButton.icon(
                        key: const ValueKey('special-request-submit-button'),
                        onPressed: _isSubmitting ? null : _submit,
                        icon: const Icon(Icons.send_outlined, color: Colors.white),
                        label: Padding(
                          padding: const EdgeInsets.symmetric(vertical: 14),
                          child: Text(
                            _isSubmitting
                                ? 'Mengirim Pengajuan...'
                                : 'Kirim Pengajuan',
                            style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700),
                          ),
                        ),
                        style: FilledButton.styleFrom(
                          backgroundColor: Colors.transparent,
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
