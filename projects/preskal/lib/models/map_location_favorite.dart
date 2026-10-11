import 'dart:convert';

import 'package:aplikasiabsensi/utils/constants.dart';

class MapLocationFavorite {
  const MapLocationFavorite({
    required this.name,
    required this.latitude,
    required this.longitude,
    required this.radiusMeters,
  });

  final String name;
  final double latitude;
  final double longitude;
  final int radiusMeters;

  static const String emptyNameError = 'Nama favorite wajib diisi.';

  static String? validateName(String rawName) {
    return rawName.trim().isEmpty ? emptyNameError : null;
  }

  factory MapLocationFavorite.create({
    required String name,
    required double latitude,
    required double longitude,
    required int radiusMeters,
  }) {
    final normalizedName = name.trim();
    final nameError = validateName(normalizedName);
    if (nameError != null) {
      throw FormatException(nameError);
    }

    return MapLocationFavorite(
      name: normalizedName,
      latitude: _validatedLatitude(latitude),
      longitude: _validatedLongitude(longitude),
      radiusMeters: _validatedRadius(radiusMeters),
    );
  }

  factory MapLocationFavorite.fromJson(Map<String, dynamic> json) {
    return MapLocationFavorite(
      name: (json['name'] ?? 'Favorit').toString(),
      latitude: _validatedLatitude(
        (json['latitude'] as num?)?.toDouble() ?? kDefaultMapLatTarakan,
      ),
      longitude: _validatedLongitude(
        (json['longitude'] as num?)?.toDouble() ?? kDefaultMapLngTarakan,
      ),
      radiusMeters: _validatedRadius(
        (json['radiusMeters'] as num?)?.toInt() ??
            (json['radius_meters'] as num?)?.toInt() ??
            200,
      ),
    );
  }

  static List<MapLocationFavorite> listFromStorage(String? raw) {
    if (raw == null || raw.isEmpty) {
      return const [];
    }

    try {
      final decoded = jsonDecode(raw) as List<dynamic>;
      return decoded
          .whereType<Map<dynamic, dynamic>>()
          .map(
            (entry) =>
                MapLocationFavorite.fromJson(entry.cast<String, dynamic>()),
          )
          .toList(growable: false);
    } catch (_) {
      return const [];
    }
  }

  static String listToStorage(Iterable<MapLocationFavorite> favorites) {
    final payload = favorites
        .map((item) => item.toJson())
        .toList(growable: false);
    return jsonEncode(payload);
  }

  Map<String, dynamic> toJson() => {
    'name': name,
    'latitude': latitude,
    'longitude': longitude,
    'radiusMeters': radiusMeters,
  };

  static double _validatedLatitude(double latitude) {
    if (latitude < -90 || latitude > 90) return kDefaultMapLatTarakan;
    return latitude;
  }

  static double _validatedLongitude(double longitude) {
    if (longitude < -180 || longitude > 180) return kDefaultMapLngTarakan;
    return longitude;
  }

  static int _validatedRadius(int radius) {
    if (radius < kMinWorkRadiusMeters) return kMinWorkRadiusMeters;
    if (radius > kMaxWorkRadiusMeters) return kMaxWorkRadiusMeters;
    return radius;
  }
}
