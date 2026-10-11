import 'package:shared_preferences/shared_preferences.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../utils/constants.dart';

class FaceValidationSettingsService {
  FaceValidationSettingsService({SupabaseClient? client}) : _client = client;

  final SupabaseClient? _client;

  SupabaseClient get _supabaseClient => _client ?? Supabase.instance.client;

  Future<int> loadCachedMinimumQualityScore() async {
    final prefs = await SharedPreferences.getInstance();
    return normalizeFaceMinimumQualityScore(
      prefs.getInt(kPrefFaceMinimumQualityScore),
    );
  }

  Future<void> cacheMinimumQualityScore(int value) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setInt(
      kPrefFaceMinimumQualityScore,
      normalizeFaceMinimumQualityScore(value),
    );
  }

  Future<int> fetchMinimumQualityScore() async {
    final response = await _supabaseClient.rpc('pn_get_face_validation_settings');
    final data = response as Map<String, dynamic>? ?? <String, dynamic>{};
    final rawValue = data['minimum_quality_score_percent'];

    return normalizeFaceMinimumQualityScore(
      rawValue is num ? rawValue.round() : null,
    );
  }

  Future<int> refreshCachedMinimumQualityScore() async {
    final minimumQualityScore = await fetchMinimumQualityScore();
    await cacheMinimumQualityScore(minimumQualityScore);
    return minimumQualityScore;
  }

  Future<int> loadResolvedMinimumQualityScore() async {
    try {
      return await refreshCachedMinimumQualityScore();
    } catch (_) {
      return loadCachedMinimumQualityScore();
    }
  }
}
