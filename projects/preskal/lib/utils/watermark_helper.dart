import 'dart:typed_data';
import 'package:image/image.dart' as img;

class WatermarkHelper {
  static const int _targetWidth = 800;
  static const int _targetHeight = 600;

  /// Adds a watermark text to the image bytes and returns the new image bytes.
  static Future<Uint8List> addWatermark({
    required Uint8List imageBytes,
    required String address,
    required DateTime timestamp,
    required String attendanceType,
    required String profileName,
    required String identityType,
    required String identityNumber,
    required String workLocation,
    required String snvt,
    required String jabatan,
    required String statusPegawai,
  }) async {
    img.Image? image = img.decodeImage(imageBytes);
    if (image == null) return imageBytes;
    image = _resizeWithoutCrop(image);

    final normalizedType = _normalizeType(attendanceType);
    final typeLabel = normalizedType == 'pulang'
        ? 'Pulang'
        : (normalizedType == 'monitoring' ? 'Monitoring' : 'Masuk');
    final accentColor = normalizedType == 'pulang'
        ? img.ColorRgba8(25, 118, 210, 255)
        : (normalizedType == 'monitoring'
              ? img.ColorRgba8(0, 137, 123, 255)
              : img.ColorRgba8(56, 142, 60, 255));

    final timeText =
        '${_twoDigits(timestamp.hour)}:${_twoDigits(timestamp.minute)}';
    final dateText =
        '${_weekdayName(timestamp.weekday)}, ${_twoDigits(timestamp.day)} ${_monthName(timestamp.month)} ${timestamp.year}';
    final profileLine = 'Nama: ${_safe(profileName)}';
    final identityLine =
        '${identityType.toUpperCase()}: ${_safe(identityNumber)} | SNVT: ${_safe(snvt)}';
    final jobLine = 'Jabatan: ${_safe(jabatan)}';
    final statusLine = 'Status Pegawai: ${_safe(statusPegawai)}';
    final workLine = 'Lokasi Kerja: ${_safe(workLocation)}';

    final isSmallImage = image.width < 900;
    final scale = (image.width / 1080).clamp(0.75, 1.7);

    final wrappedAddress = _splitAddress(
      address,
      maxChars: isSmallImage ? 30 : 40,
      maxLines: 3,
    );

    final titleFont = isSmallImage ? img.arial24 : img.arial48;
    final metaFont = isSmallImage ? img.arial14 : img.arial24;
    final margin = (image.width * 0.03).round().clamp(16, 40).toInt();
    final badgeHeight = (image.height * 0.06 * scale)
        .round()
        .clamp(isSmallImage ? 44 : 58, isSmallImage ? 64 : 86)
        .toInt();
    final labelWidth = (image.width * 0.16).round().clamp(108, 190).toInt();
    final timeWidth = (image.width * 0.22).round().clamp(132, 240).toInt();
    final panelWidth = (image.width * (isSmallImage ? 0.88 : 0.78))
        .round()
        .clamp((image.width * 0.62).round(), image.width - (margin * 2))
        .toInt();
    final panelX = margin;

    final lineHeight = (26 * scale).round().clamp(22, 36).toInt();
    final footerOffset = (26 * scale).round().clamp(20, 36).toInt();
    final panelTop =
        image.height -
        margin -
        footerOffset -
        ((wrappedAddress.length + 7) * lineHeight) -
        badgeHeight -
        8;
    final badgeY = panelTop;
    final panelY = panelTop + badgeHeight + 8;

    img.fillRect(
      image,
      x1: panelX,
      y1: badgeY,
      x2: panelX + labelWidth,
      y2: badgeY + badgeHeight,
      color: accentColor,
    );
    img.fillRect(
      image,
      x1: panelX + labelWidth,
      y1: badgeY,
      x2: panelX + labelWidth + timeWidth,
      y2: badgeY + badgeHeight,
      color: img.ColorRgba8(255, 255, 255, 255),
    );

    _drawTextShadow(
      image,
      typeLabel,
      font: titleFont,
      x: panelX + (10 * scale).round(),
      y: badgeY + (isSmallImage ? 10 : 8),
      color: img.ColorRgba8(255, 255, 255, 255),
    );
    _drawTextShadow(
      image,
      timeText,
      font: titleFont,
      x: panelX + labelWidth + (10 * scale).round(),
      y: badgeY + (isSmallImage ? 10 : 8),
      color: accentColor,
    );

    final panelHeight =
        ((wrappedAddress.length + 7) * lineHeight) + (20 * scale).round();
    img.fillRect(
      image,
      x1: panelX,
      y1: panelY,
      x2: panelX + panelWidth,
      y2: panelY + panelHeight,
      color: img.ColorRgba8(0, 0, 0, 150),
    );
    img.fillRect(
      image,
      x1: panelX,
      y1: panelY,
      x2: panelX + (6 * scale).round().clamp(5, 10),
      y2: panelY + panelHeight,
      color: accentColor,
    );

    var textY = panelY + (10 * scale).round();
    _drawTextShadow(
      image,
      dateText,
      font: titleFont,
      x: panelX + (12 * scale).round(),
      y: textY,
      color: img.ColorRgba8(255, 255, 255, 255),
    );

    textY += lineHeight + 2;
    for (final line in wrappedAddress) {
      _drawTextShadow(
        image,
        line,
        font: metaFont,
        x: panelX + (12 * scale).round(),
        y: textY,
        color: img.ColorRgba8(255, 255, 255, 255),
      );
      textY += lineHeight;
    }

    _drawTextShadow(
      image,
      profileLine,
      font: metaFont,
      x: panelX + (12 * scale).round(),
      y: textY,
      color: img.ColorRgba8(255, 255, 255, 255),
    );
    textY += lineHeight;

    _drawTextShadow(
      image,
      identityLine,
      font: metaFont,
      x: panelX + (12 * scale).round(),
      y: textY,
      color: img.ColorRgba8(255, 255, 255, 255),
    );
    textY += lineHeight;

    _drawTextShadow(
      image,
      jobLine,
      font: metaFont,
      x: panelX + (12 * scale).round(),
      y: textY,
      color: img.ColorRgba8(255, 255, 255, 255),
    );
    textY += lineHeight;

    _drawTextShadow(
      image,
      statusLine,
      font: metaFont,
      x: panelX + (12 * scale).round(),
      y: textY,
      color: img.ColorRgba8(255, 255, 255, 255),
    );
    textY += lineHeight;

    _drawTextShadow(
      image,
      workLine,
      font: metaFont,
      x: panelX + (12 * scale).round(),
      y: textY,
      color: img.ColorRgba8(255, 255, 255, 255),
    );
    textY += lineHeight;

    return Uint8List.fromList(img.encodeJpg(image, quality: 80));
  }

  static img.Image _resizeWithoutCrop(img.Image image) {
    // Resize maintaining aspect ratio based on target width
    return img.copyResize(
      image,
      width: _targetWidth,
      interpolation: img.Interpolation.average,
    );
  }

  static void _drawTextShadow(
    img.Image image,
    String text, {
    required img.BitmapFont font,
    required int x,
    required int y,
    required img.Color color,
  }) {
    img.drawString(
      image,
      text,
      font: font,
      x: x + 2,
      y: y + 2,
      color: img.ColorRgba8(0, 0, 0, 160),
    );
    img.drawString(image, text, font: font, x: x, y: y, color: color);
  }

  static String _normalizeType(String value) {
    final lower = value.toLowerCase();
    if (lower.contains('monitor')) return 'monitoring';
    if (lower.contains('pulang')) return 'pulang';
    return 'masuk';
  }

  static String _safe(String value) {
    final text = value.trim();
    return text.isEmpty ? '-' : text;
  }

  static String _twoDigits(int value) => value.toString().padLeft(2, '0');

  static String _weekdayName(int weekday) {
    const names = [
      'Senin',
      'Selasa',
      'Rabu',
      'Kamis',
      'Jumat',
      'Sabtu',
      'Minggu',
    ];
    return names[(weekday - 1).clamp(0, 6)];
  }

  static String _monthName(int month) {
    const names = [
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
    return names[(month - 1).clamp(0, 11)];
  }

  static List<String> _splitAddress(
    String value, {
    required int maxChars,
    required int maxLines,
  }) {
    final normalized = value.trim().replaceAll(RegExp(r'\s+'), ' ');
    if (normalized.isEmpty) {
      return const ['Lokasi tidak tersedia'];
    }

    final words = normalized.split(' ');
    final lines = <String>[];
    var current = '';

    for (final word in words) {
      final candidate = current.isEmpty ? word : '$current $word';
      if (candidate.length <= maxChars) {
        current = candidate;
      } else {
        if (current.isNotEmpty) {
          lines.add(current);
        }
        current = word;
      }

      if (lines.length >= maxLines) {
        break;
      }
    }

    if (current.isNotEmpty && lines.length < maxLines) {
      lines.add(current);
    }

    if (lines.isEmpty) {
      lines.add(normalized);
    }
    return lines.take(maxLines).toList();
  }
}
