// Pins lib/ml/risk_features.dart to ml/qt_ml/features.py.
// Regenerate the fixture with: cd ml && python -m qt_ml.parity_fixture
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:finalcongappproj/ml/risk_features.dart';

void main() {
  final fixture = jsonDecode(
    File('test/ml/fixtures/risk_features_parity.json').readAsStringSync(),
  ) as Map<String, dynamic>;

  test('feature names match the Python pipeline', () {
    expect(kRiskFeatureNames, List<String>.from(fixture['feature_names']));
  });

  for (final c in (fixture['cases'] as List).cast<Map<String, dynamic>>()) {
    test('features match Python for ${c['user_id']}', () {
      final all = (c['events'] as List).cast<Map<String, dynamic>>().map((e) {
        return RiskEvent(
          createdAt: DateTime.parse(e['created_at_utc'] as String),
          type: e['type'] as String,
          intensity: e['intensity'] as int,
          mood: e['mood'] as int,
          trigger: e['trigger'] as String,
          tzOffsetMin: e['tz_offset_min'] as int,
        );
      }).toList();
      // The phone has the whole history here (the app loads 7 days, which is
      // enough because every time window in the contract is capped at 72 h).
      final history = RiskHistory(
        events: all,
        slipTimes: [
          for (final e in all)
            if (e.type == 'slip') e.createdAt,
        ],
        quitDate: DateTime.parse(c['quit_date_utc'] as String),
      );
      final scored = all.where((e) => e.type != 'slip').toList();
      final expected = (c['expected'] as List).cast<Map<String, dynamic>>();
      expect(scored.length, expected.length);
      for (var i = 0; i < scored.length; i++) {
        final got = computeRiskFeatures(scored[i], history);
        final want = (expected[i]['features'] as List).cast<num>();
        for (var j = 0; j < want.length; j++) {
          expect(got[j], closeTo(want[j].toDouble(), 1e-6),
              reason: '${kRiskFeatureNames[j]} at ${expected[i]['t_utc']}');
        }
      }
    });
  }
}
