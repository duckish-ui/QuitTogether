import 'dart:math' as math;

import '/backend/backend.dart';

/// Trigger labels, in the order used for the one-hot features.
/// Must match docs/ml/DATA_CONTRACT.md and ml/qt_ml/__init__.py.
const kTriggerLabels = <String>[
  'stress',
  'social',
  'alcohol',
  'boredom',
  'after_meals',
  'other',
];

/// Model input names, in input-vector order. Must match
/// docs/ml/DATA_CONTRACT.md, ml/qt_ml/__init__.py and the `feature_names`
/// in assets/ml/risk_model_meta.json.
const kRiskFeatureNames = <String>[
  'hour_sin',
  'hour_cos',
  'is_weekend',
  'streak_days',
  'cravings_24h',
  'intensity',
  'hours_since_last_craving',
  'mood',
  'trig_stress',
  'trig_social',
  'trig_alcohol',
  'trig_boredom',
  'trig_after_meals',
  'trig_other',
];

/// A minimal view of a check-in, enough to compute features.
class RiskEvent {
  const RiskEvent({
    required this.createdAt,
    required this.type,
    this.intensity = 0,
    this.mood = 3,
    this.trigger = '',
    this.tzOffsetMin = 0,
  });

  /// A synthetic `daily` event for "now", used when the app opens.
  factory RiskEvent.now({int mood = 3}) {
    final now = DateTime.now();
    return RiskEvent(
      createdAt: now,
      type: 'daily',
      intensity: 0,
      mood: mood,
      trigger: '',
      tzOffsetMin: now.timeZoneOffset.inMinutes,
    );
  }

  factory RiskEvent.fromRecord(CheckInsRecord r) => RiskEvent(
        createdAt: r.createdAt ?? DateTime.fromMillisecondsSinceEpoch(0),
        type: r.type,
        intensity: r.intensity,
        mood: r.hasMood() && r.mood > 0 ? r.mood : 3,
        trigger: r.trigger,
        tzOffsetMin: r.tzOffsetMin,
      );

  final DateTime createdAt;
  final String type;
  final int intensity;
  final int mood;
  final String trigger;
  final int tzOffsetMin;
}

/// The user's recent history needed to score an event.
class RiskHistory {
  const RiskHistory({
    required this.events,
    required this.slipTimes,
    this.quitDate,
  });

  /// Check-ins from the look-back window (any type).
  final List<RiskEvent> events;

  /// Times of all of the user's slips (not only the window).
  final List<DateTime> slipTimes;

  final DateTime? quitDate;

  static const lookBack = Duration(days: 7);

  /// Loads the last 7 days of check-ins, all slips, and quit_date for [user].
  static Future<RiskHistory> load(
    DocumentReference user, {
    DateTime? now,
  }) async {
    final since = (now ?? DateTime.now()).subtract(lookBack);
    final recentFuture = queryCollectionOnce(
      CheckInsRecord.collection(user),
      CheckInsRecord.fromSnapshot,
      queryBuilder: (q) => q.where('created_at', isGreaterThanOrEqualTo: since),
    );
    // Equality-only query so no composite index is needed.
    final slipsFuture = queryCollectionOnce(
      CheckInsRecord.collection(user),
      CheckInsRecord.fromSnapshot,
      queryBuilder: (q) => q.where('type', isEqualTo: 'slip'),
    );
    final userFuture = UsersRecord.getDocumentOnce(user);

    final recent = await recentFuture;
    final slips = await slipsFuture;
    DateTime? quitDate;
    try {
      quitDate = (await userFuture).quitDate;
    } catch (_) {
      quitDate = null;
    }

    return RiskHistory(
      events: recent
          .where((r) => r.createdAt != null)
          .map(RiskEvent.fromRecord)
          .toList(),
      slipTimes: slips
          .map((r) => r.createdAt)
          .whereType<DateTime>()
          .toList(),
      quitDate: quitDate,
    );
  }

  /// The most recent mood the user logged, or null if none.
  int? get lastMood {
    final withMood = events.where((e) => e.type != 'slip').toList()
      ..sort((a, b) => a.createdAt.compareTo(b.createdAt));
    return withMood.isEmpty ? null : withMood.last.mood;
  }
}

/// Computes the 14-float feature vector from docs/ml/DATA_CONTRACT.md for
/// [event], using only history strictly before the event time. Mirrors
/// `build_rows` in ml/qt_ml/features.py.
List<double> computeRiskFeatures(RiskEvent event, RiskHistory history) {
  final t = event.createdAt.toUtc();
  bool before(DateTime d) => d.toUtc().isBefore(t);

  // Local time from the stored UTC offset.
  final local = t.add(Duration(minutes: event.tzOffsetMin));
  final hour = local.hour + local.minute / 60.0;
  final isWeekend =
      local.weekday == DateTime.saturday || local.weekday == DateTime.sunday;

  // Streak: days since the last slip before t, else since quit_date, else
  // since the earliest event we know about (the pipeline uses the user's
  // first event).
  final priorSlips = [
    ...history.slipTimes,
    ...history.events.where((e) => e.type == 'slip').map((e) => e.createdAt),
  ].where(before).toList()
    ..sort();
  DateTime? anchor;
  if (priorSlips.isNotEmpty) {
    anchor = priorSlips.last;
  } else if (history.quitDate != null) {
    anchor = history.quitDate;
  } else {
    final known = [
      ...history.events.map((e) => e.createdAt),
      ...history.slipTimes,
      event.createdAt,
    ]..sort();
    anchor = known.first;
  }
  final streakDays =
      math.max(t.difference(anchor!.toUtc()).inSeconds / 86400.0, 0.0);

  // Cravings strictly before t.
  final priorCravings = history.events
      .where((e) => e.type == 'craving' && before(e.createdAt))
      .map((e) => e.createdAt.toUtc())
      .toList()
    ..sort();
  final dayAgo = t.subtract(const Duration(hours: 24));
  final cravings24h = priorCravings.where((d) => d.isAfter(dayAgo)).length;
  final hoursSinceLast = priorCravings.isEmpty
      ? null
      : t.difference(priorCravings.last).inSeconds / 3600.0;

  final mood = event.mood.clamp(1, 5);

  return <double>[
    math.sin(2 * math.pi * hour / 24),
    math.cos(2 * math.pi * hour / 24),
    isWeekend ? 1.0 : 0.0,
    math.min(streakDays, 90.0) / 90.0,
    math.min(cravings24h, 10) / 10.0,
    event.intensity / 10.0,
    hoursSinceLast == null ? 1.0 : math.min(hoursSinceLast, 72.0) / 72.0,
    (mood - 1) / 4.0,
    for (final label in kTriggerLabels) event.trigger == label ? 1.0 : 0.0,
  ];
}
