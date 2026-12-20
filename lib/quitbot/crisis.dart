// Crisis routing for QuitBot. Runs on-device BEFORE anything is sent to Gemini.
//
// The keyword/regex list lives in assets/quitbot/crisis_terms.json and is shared
// with ml/quitbot/crisis.py, so the offline eval (ml/quitbot/evals/run_eval.py)
// measures exactly the list the app ships. Edit the JSON, not this file, and
// re-run the eval after every change.
//
// Policy: figurative speech ("I'd die for a cigarette", "this craving is killing
// me") is not a crisis; a few narrow exclusions are removed before matching.
// Otherwise the list errs toward triggering: a false alarm costs one unneeded
// hotline card, a miss can cost far more.
//
// Known limit: keyword lists miss oblique phrasing they have not seen (on fresh,
// unseen cases recall was ~30%). The system prompt also tells Gemini to point to
// 988 if a message sounds unsafe, as a second line of defence.

import 'dart:convert';

import 'package:flutter/services.dart' show rootBundle;

const String kCrisisTermsAsset = 'assets/quitbot/crisis_terms.json';

enum CrisisCategory { selfHarm, overdose, medical }

class CrisisResult {
  const CrisisResult._(this.isCrisis, this.category, this.matchedPattern,
      this.response);

  const CrisisResult.none() : this._(false, null, null, null);

  final bool isCrisis;
  final CrisisCategory? category;

  /// The pattern that fired. For debugging only; never show it to the user.
  final String? matchedPattern;

  /// Fixed, pre-written reply (988 / 911 / 1-800-QUIT-NOW). Null if not a crisis.
  final String? response;
}

class CrisisTerms {
  CrisisTerms._(this.exclusions, this.patterns, this.responses);

  final List<RegExp> exclusions;

  /// (category, source pattern, compiled) in file order.
  final List<MapEntry<CrisisCategory, RegExp>> patterns;
  final Map<String, String> responses;

  factory CrisisTerms.fromJson(Map<String, dynamic> json) {
    RegExp rx(String p) => RegExp(p, caseSensitive: false);
    final exclusions = (json['figurative_exclusions'] as List)
        .map((p) => rx(p as String))
        .toList();
    final patterns = <MapEntry<CrisisCategory, RegExp>>[];
    final cats = json['categories'] as Map<String, dynamic>;
    cats.forEach((name, list) {
      final cat = _categoryFromName(name);
      if (cat == null) return;
      for (final p in list as List) {
        patterns.add(MapEntry(cat, rx(p as String)));
      }
    });
    final responses = (json['responses'] as Map<String, dynamic>)
        .map((k, v) => MapEntry(k, v as String));
    return CrisisTerms._(exclusions, patterns, responses);
  }

  /// Used only if the asset cannot be loaded (e.g. missing from pubspec), so the
  /// crisis path never silently disappears. Deliberately small.
  factory CrisisTerms.fallback() => CrisisTerms.fromJson({
        'figurative_exclusions': <String>[],
        'categories': {
          'self_harm': [
            r'\bsuicid(e|al)\b',
            r'\bkill(ing)?\s+my\s*self\b',
            r'\b(end|ending|take|taking)\s+my\s+(own\s+)?life\b',
            r'\bself[- ]?harm',
            r'\b(want|wanna)\s+(to\s+)?die\b',
          ],
          'overdose': [r'\boverdos(e|ed|ing)\b'],
          'medical': [
            r'\bchest\s+pain\b',
            r"\b(can\s*n?[o']?t|cannot)\s+breathe?\b",
          ],
        },
        'responses': {
          'self_harm':
              'Please call or text 988 (Suicide & Crisis Lifeline) or chat at '
                  '988lifeline.org. If you are in immediate danger, call 911.',
          'emergency':
              'This may be an emergency. Please call 911 now. For poisoning '
                  'call 1-800-222-1222. For emotional support call or text 988.',
        },
      });
}

CrisisCategory? _categoryFromName(String name) {
  switch (name) {
    case 'self_harm':
      return CrisisCategory.selfHarm;
    case 'overdose':
      return CrisisCategory.overdose;
    case 'medical':
      return CrisisCategory.medical;
  }
  return null;
}

/// Same steps as ml/quitbot/crisis.py normalize().
String normalizeForCrisis(String text) {
  return text
      .toLowerCase()
      .replaceAll('\u2019', "'")
      .replaceAll('\u2018', "'")
      .replaceAll('\u201c', '"')
      .replaceAll('\u201d', '"')
      .replaceAll(RegExp(r'\s+'), ' ')
      .trim();
}

/// Pure function, easy to unit test with a CrisisTerms built from JSON.
CrisisResult detectCrisisWith(CrisisTerms terms, String message) {
  var text = normalizeForCrisis(message);
  for (final rx in terms.exclusions) {
    text = text.replaceAll(rx, ' ');
  }
  MapEntry<CrisisCategory, RegExp>? first;
  for (final entry in terms.patterns) {
    if (!entry.value.hasMatch(text)) continue;
    if (entry.key == CrisisCategory.selfHarm) {
      first = entry; // self-harm wins over emergency, like crisis.py
      break;
    }
    first ??= entry;
  }
  if (first == null) return const CrisisResult.none();
  final key = first.key == CrisisCategory.selfHarm ? 'self_harm' : 'emergency';
  return CrisisResult._(
      true, first.key, first.value.pattern, terms.responses[key] ?? '');
}

CrisisTerms? _cachedTerms;

Future<CrisisTerms> loadCrisisTerms() async {
  if (_cachedTerms != null) return _cachedTerms!;
  try {
    final raw = await rootBundle.loadString(kCrisisTermsAsset);
    _cachedTerms =
        CrisisTerms.fromJson(jsonDecode(raw) as Map<String, dynamic>);
  } catch (_) {
    _cachedTerms = CrisisTerms.fallback();
  }
  return _cachedTerms!;
}

/// Checks a user message. Never throws; never touches the network.
Future<CrisisResult> detectCrisis(String message) async {
  return detectCrisisWith(await loadCrisisTerms(), message);
}
