import 'dart:convert';

import 'package:collection/collection.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart' show rootBundle;

import 'risk_features.dart';
import 'risk_interpreter.dart';

const kRiskModelAsset = 'assets/ml/risk_model.tflite';
const kRiskModelMetaAsset = 'assets/ml/risk_model_meta.json';

/// Metadata shipped next to the model (written by the ml/ pipeline).
class RiskModelMeta {
  const RiskModelMeta({
    required this.modelVersion,
    required this.threshold,
    required this.featureNames,
  });

  factory RiskModelMeta.fromJson(Map<String, dynamic> json) => RiskModelMeta(
        modelVersion: json['model_version'] as String? ?? 'unknown',
        threshold: (json['threshold'] as num?)?.toDouble() ?? 0.5,
        featureNames: (json['feature_names'] as List<dynamic>? ?? const [])
            .map((e) => e.toString())
            .toList(),
      );

  final String modelVersion;
  final double threshold;
  final List<String> featureNames;
}

/// Scores slip risk on the device. Loads the model lazily, once.
///
/// Fails safe: if the model or its metadata is missing or does not match the
/// feature list in Dart, [score] returns null and the app carries on without
/// nudges.
class RiskService {
  RiskService._();

  static final RiskService instance = RiskService._();

  Future<bool>? _loading;
  RiskInterpreter? _interpreter;
  RiskModelMeta? _meta;

  /// Decision threshold from the metadata, or null if the model is unavailable.
  Future<double?> get threshold async =>
      await _ensureLoaded() ? _meta!.threshold : null;

  Future<String?> get modelVersion async =>
      await _ensureLoaded() ? _meta!.modelVersion : null;

  Future<bool> _ensureLoaded() => _loading ??= _load();

  Future<bool> _load() async {
    try {
      final raw = await rootBundle.loadString(kRiskModelMetaAsset);
      final meta =
          RiskModelMeta.fromJson(jsonDecode(raw) as Map<String, dynamic>);
      final namesMatch =
          const ListEquality<String>().equals(meta.featureNames, kRiskFeatureNames);
      assert(
        namesMatch,
        'risk_model_meta.json feature_names ${meta.featureNames} do not match '
        'kRiskFeatureNames $kRiskFeatureNames',
      );
      if (!namesMatch) {
        debugPrint('RiskService: feature_names mismatch; risk scoring off.');
        return false;
      }
      _meta = meta;
    } catch (e) {
      debugPrint('RiskService: could not read $kRiskModelMetaAsset: $e');
      return false;
    }

    try {
      _interpreter = await loadRiskInterpreter(kRiskModelAsset);
    } catch (e) {
      debugPrint('RiskService: could not load $kRiskModelAsset: $e');
      _interpreter = null;
    }
    if (_interpreter == null) {
      debugPrint('RiskService: no on-device model; risk scoring off.');
      return false;
    }
    return true;
  }

  /// Probability (0–1) of a slip in the next 24 h for [features], or null.
  Future<double?> score(List<double> features) async {
    if (features.length != kRiskFeatureNames.length) {
      debugPrint('RiskService: expected ${kRiskFeatureNames.length} features, '
          'got ${features.length}.');
      return null;
    }
    if (!await _ensureLoaded()) {
      return null;
    }
    try {
      return _interpreter!.run(features);
    } catch (e) {
      debugPrint('RiskService: inference failed: $e');
      return null;
    }
  }

  /// Computes features for [event] from [history] and scores them.
  Future<double?> scoreEvent(RiskEvent event, RiskHistory history) =>
      score(computeRiskFeatures(event, history));
}
