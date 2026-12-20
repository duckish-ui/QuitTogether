import 'package:flutter/foundation.dart';
import 'package:google_generative_ai/google_generative_ai.dart';

import '/backend/backend.dart';
import 'risk_features.dart' show kTriggerLabels;

// Same key as lib/backend/gemini/gemini.dart:
// flutter run --dart-define=GEMINI_API_KEY=your_key
const _kGeminiApiKey = String.fromEnvironment('GEMINI_API_KEY');
const _kTriggerModel = 'gemini-3.5-flash-lite';

/// Keep identical to ml/trigger_classifier/prompt.txt (the note is appended).
const kTriggerClassifierPrompt = '''
You label what triggered a craving or slip for someone quitting smoking or vaping.
Read their note and pick the one label that fits best:

stress: work, money, conflict, anxiety, feeling overwhelmed or upset.
social: being with friends, family or others who smoke or vape, parties, peer pressure.
alcohol: drinking or being at a bar, pub or event where they were drinking.
boredom: nothing to do, waiting, feeling restless or idle.
after_meals: right after eating a meal, snack or coffee with food.
other: anything else, or the note does not say.

Answer with only the label, in lowercase, and nothing else.

Note:
''';

/// Maps a raw model reply to one of [kTriggerLabels], falling back to 'other'.
String parseTriggerLabel(String? reply) {
  final cleaned = (reply ?? '')
      .trim()
      .toLowerCase()
      .replaceAll(RegExp(r'[^a-z_ ]'), '')
      .trim()
      .replaceAll(' ', '_');
  return kTriggerLabels.contains(cleaned) ? cleaned : 'other';
}

/// If the user typed a note, did not pick a trigger chip, and has opted in
/// (ml_consent), asks Gemini for one trigger label and writes it to the
/// check-in as `trigger` with `trigger_source: 'gemini'`.
///
/// Returns the label written, or null if nothing was done. Never throws.
Future<String?> classifyCheckInTrigger({
  required DocumentReference checkIn,
  required String note,
  required String pickedTrigger,
  required bool mlConsent,
}) async {
  final trimmed = note.trim();
  if (trimmed.isEmpty || pickedTrigger.isNotEmpty || !mlConsent) {
    return null;
  }
  if (_kGeminiApiKey.isEmpty) {
    debugPrint('classifyCheckInTrigger: GEMINI_API_KEY not set; skipping.');
    return null;
  }

  try {
    final model = GenerativeModel(
      model: _kTriggerModel,
      apiKey: _kGeminiApiKey,
      // No maxOutputTokens: Gemini thinking models count thinking tokens against it.
      generationConfig: GenerationConfig(temperature: 0),
    );
    final response = await model
        .generateContent([Content.text('$kTriggerClassifierPrompt$trimmed')]);
    final label = parseTriggerLabel(response.text);
    await checkIn.update(createCheckInsRecordData(
      trigger: label,
      triggerSource: 'gemini',
    ));
    return label;
  } catch (e) {
    debugPrint('classifyCheckInTrigger: $e');
    return null;
  }
}
