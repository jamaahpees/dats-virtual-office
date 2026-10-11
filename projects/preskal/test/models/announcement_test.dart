import 'package:aplikasiabsensi/models/announcement.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('Announcement.fromJson isPopup', () {
    test('parses is_popup = true', () {
      final json = {
        'id': 'abc-123',
        'title': 'Libur Nasional',
        'content': 'Cuti bersama 17 Agustus',
        'is_active': true,
        'priority': 1,
        'is_popup': true,
        'created_by_username': 'admin',
        'created_at': '2026-08-06T01:00:00.000Z',
        'updated_at': '2026-08-06T01:00:00.000Z',
      };

      final a = Announcement.fromJson(json);

      expect(a.isPopup, isTrue);
      expect(a.title, 'Libur Nasional');
      expect(a.priority, 1);
    });

    test('parses is_popup = false', () {
      final json = {
        'id': 'def-456',
        'title': 'Info Biasa',
        'content': 'Pengumuman reguler',
        'is_active': true,
        'priority': 0,
        'is_popup': false,
        'created_by_username': 'admin',
        'created_at': '2026-08-06T01:00:00.000Z',
        'updated_at': null,
      };

      final a = Announcement.fromJson(json);

      expect(a.isPopup, isFalse);
      expect(a.updatedAt, isNull);
    });

    test('defaults to false when is_popup key missing (backwards compat)', () {
      final json = {
        'id': 'ghi-789',
        'title': 'Legacy',
        'content': 'Tanpa is_popup field',
        'is_active': true,
        'priority': 0,
        'created_by_username': 'admin',
        'created_at': '2026-08-06T01:00:00.000Z',
      };

      final a = Announcement.fromJson(json);

      expect(a.isPopup, isFalse);
    });

    test('toJson includes is_popup', () {
      final a = Announcement(
        id: 'xyz',
        title: 'Test',
        content: 'Body',
        isActive: true,
        priority: 1,
        isPopup: true,
        createdByUsername: 'admin',
        createdAt: DateTime.utc(2026, 8, 6),
      );

      final json = a.toJson();

      expect(json['is_popup'], isTrue);
    });

    test('default constructor sets isPopup = false', () {
      final a = Announcement(
        id: 'q',
        title: 't',
        content: 'c',
        isActive: true,
        priority: 0,
        createdAt: DateTime.utc(2026, 8, 6),
      );

      expect(a.isPopup, isFalse);
    });
  });
}
