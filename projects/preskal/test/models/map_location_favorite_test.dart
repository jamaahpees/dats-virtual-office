import 'package:aplikasiabsensi/models/map_location_favorite.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('MapLocationFavorite', () {
    test('creates and serializes reusable payload contract', () {
      final favorite = MapLocationFavorite.create(
        name: '  Kantor Pusat  ',
        latitude: 3.3254742475410577,
        longitude: 117.58197895898047,
        radiusMeters: 200,
      );

      expect(favorite.name, 'Kantor Pusat');
      expect(favorite.toJson(), {
        'name': 'Kantor Pusat',
        'latitude': 3.3254742475410577,
        'longitude': 117.58197895898047,
        'radiusMeters': 200,
      });
    });

    test('deserializes current contract and legacy persisted radius key', () {
      final favorite = MapLocationFavorite.fromJson({
        'name': 'Gudang',
        'latitude': 3.4,
        'longitude': 117.6,
        'radius_meters': 125,
      });

      expect(favorite.name, 'Gudang');
      expect(favorite.latitude, 3.4);
      expect(favorite.longitude, 117.6);
      expect(favorite.radiusMeters, 125);
    });

    test('rejects empty favorite names', () {
      expect(
        () => MapLocationFavorite.create(
          name: '   ',
          latitude: 3.3,
          longitude: 117.5,
          radiusMeters: 200,
        ),
        throwsA(
          isA<FormatException>().having(
            (error) => error.message,
            'message',
            MapLocationFavorite.emptyNameError,
          ),
        ),
      );
      expect(
        MapLocationFavorite.validateName('   '),
        MapLocationFavorite.emptyNameError,
      );
    });

    test('allows specific radius above 5 km and caps oversized values', () {
      final favorite = MapLocationFavorite.create(
        name: 'Area Luas',
        latitude: 3.3,
        longitude: 117.5,
        radiusMeters: 8000,
      );

      expect(favorite.radiusMeters, 8000);

      final oversized = MapLocationFavorite.create(
        name: 'Oversized',
        latitude: 3.3,
        longitude: 117.5,
        radiusMeters: kMaxWorkRadiusMeters + 5000,
      );

      expect(oversized.radiusMeters, kMaxWorkRadiusMeters);
    });
  });
}
