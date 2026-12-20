// QuitBot, grounded in vetted public-domain U.S. federal sources.
//
// Pipeline for every message:
//   1. crisis check on-device (crisis.dart). If it fires, return the fixed
//      988 / 911 / 1-800-QUIT-NOW reply. The message is NOT sent to Gemini.
//   2. retrieve the top-4 knowledge-base chunks (retriever.dart).
//   3. ask gemini-3.5-flash with assets/quitbot/system_prompt.txt and the
//      numbered sources; the model cites them as [1], [2].
//   If retrieval fails (asset missing, offline, embed error) or nothing clears
//   the score threshold, answer with system_prompt_ungrounded.txt and set
//   showDisclaimer so the UI can say the answer wasn't checked against sources.
//
// ml/quitbot/bot.py mirrors this file for the eval; keep them in sync.
//
// Usage:
//   final reply = await askQuitBot(text, history: turns);
//   show reply.text; if (reply.sources.isNotEmpty) list title + url;
//   if (reply.showDisclaimer) show kUngroundedDisclaimer.

import 'package:flutter/foundation.dart' show debugPrint;
import 'package:flutter/services.dart' show rootBundle;
import 'package:google_generative_ai/google_generative_ai.dart';

import 'crisis.dart';
import 'retriever.dart';

const String kQuitBotModel = 'gemini-3.5-flash';

/// Used when [kQuitBotModel] is overloaded or failing.
const String kQuitBotFallbackModel = 'gemini-3.5-flash-lite';
const String kUngroundedDisclaimer =
    "I couldn't check my health sources for this answer, so please "
    'double-check medical details with a doctor, pharmacist or 1-800-QUIT-NOW.';

const _kGeminiApiKey = String.fromEnvironment('GEMINI_API_KEY');
const _kMaxHistoryTurns = 6;

class QuitBotTurn {
  const QuitBotTurn({required this.fromUser, required this.text});

  final bool fromUser;
  final String text;
}

class QuitBotSource {
  const QuitBotSource({required this.title, required this.url, this.number = 0});

  final String title;
  final String url;

  /// The [n] the answer used for this source (its position in the prompt).
  final int number;
}

class QuitBotReply {
  const QuitBotReply({
    required this.text,
    this.sources = const [],
    this.isCrisis = false,
    this.crisisCategory,
    this.isGrounded = false,
    this.showDisclaimer = false,
    this.isError = false,
  });

  final String text;

  /// Only sources the answer actually cites, in citation order, each keeping
  /// the number the answer used for it.
  final List<QuitBotSource> sources;

  /// True when the fixed crisis reply was returned (nothing sent to the LLM).
  final bool isCrisis;
  final CrisisCategory? crisisCategory;

  /// True when the answer was generated with retrieved sources.
  final bool isGrounded;

  /// True for the ungrounded fallback: show [kUngroundedDisclaimer].
  final bool showDisclaimer;

  /// True when Gemini could not be reached at all.
  final bool isError;
}

// Fallbacks if the prompt assets are missing; keep roughly in sync with the files.
const _fallbackGroundedPrompt =
    'You are QuitBot, a warm, encouraging quit-smoking coach. Use ONLY the '
    'numbered sources for health or medication facts and cite them as [1], [2]. '
    "If the sources don't cover it, say you don't know and suggest a doctor, "
    'pharmacist or 1-800-QUIT-NOW. Never give doses. Never say vaping is safe.';
const _fallbackUngroundedPrompt =
    'You are QuitBot, a warm, encouraging quit-smoking coach. Be careful with '
    "health facts; if unsure say so and suggest a doctor, pharmacist or "
    '1-800-QUIT-NOW. Never give doses. Never say vaping is safe.';

final Map<String, String> _promptCache = {};

Future<String> _loadPrompt(String asset, String fallback) async {
  final cached = _promptCache[asset];
  if (cached != null) return cached;
  String text;
  try {
    text = (await rootBundle.loadString(asset)).trim();
  } catch (_) {
    text = fallback;
  }
  _promptCache[asset] = text;
  return text;
}

/// Same layout as bot.py build_prompt(): sources, recent history, question.
String buildQuitBotPrompt(
    String message, List<RetrievedChunk> hits, List<QuitBotTurn> history) {
  final parts = <String>[];
  if (hits.isNotEmpty) {
    parts.add('Sources:');
    for (var i = 0; i < hits.length; i++) {
      final c = hits[i].chunk;
      parts.add('[${i + 1}] ${c.title} (${c.url})\n${c.text}');
    }
    parts.add('');
  }
  final recent = history.length > _kMaxHistoryTurns
      ? history.sublist(history.length - _kMaxHistoryTurns)
      : history;
  for (final t in recent) {
    parts.add('${t.fromUser ? 'User' : 'QuitBot'}: ${t.text}');
  }
  parts.add('User: $message');
  return parts.join('\n\n');
}

List<QuitBotSource> citedSources(String text, List<RetrievedChunk> hits) {
  final seen = <int>{};
  final out = <QuitBotSource>[];
  for (final m in RegExp(r'\[(\d+)\]').allMatches(text)) {
    final n = int.parse(m.group(1)!);
    if (n < 1 || n > hits.length || !seen.add(n)) continue;
    final c = hits[n - 1].chunk;
    out.add(QuitBotSource(title: c.title, url: c.url, number: n));
  }
  return out;
}

/// Try the main model briefly, then the lighter one (twice). On the free tier
/// the main model is sometimes overloaded (503s, or no reply for over a
/// minute), so a short timeout keeps the user from staring at a spinner.
Future<String> _generate(String systemPrompt, String userPrompt) async {
  Object? lastError;
  for (final (modelName, delay, timeout) in [
    (kQuitBotModel, Duration.zero, const Duration(seconds: 15)),
    (kQuitBotFallbackModel, Duration.zero, const Duration(seconds: 30)),
    (kQuitBotFallbackModel, const Duration(seconds: 2), const Duration(seconds: 30)),
  ]) {
    await Future<void>.delayed(delay);
    try {
      final model = GenerativeModel(
        model: modelName,
        apiKey: _kGeminiApiKey,
        systemInstruction: Content.system(systemPrompt),
        // No maxOutputTokens: Gemini thinking models count thinking tokens
        // against it, which can cut answers off mid-sentence.
        generationConfig: GenerationConfig(temperature: 0.3),
      );
      final resp = await model
          .generateContent([Content.text(userPrompt)])
          .timeout(timeout);
      final text = (resp.text ?? '').trim();
      if (text.isNotEmpty) return text;
      lastError = StateError('empty response from $modelName');
    } catch (e) {
      lastError = e;
      debugPrint('QuitBot: $modelName failed: $e');
    }
  }
  throw lastError ?? StateError('QuitBot generation failed');
}

/// Ask QuitBot. Never throws: network failures come back as isError replies.
Future<QuitBotReply> askQuitBot(
  String message, {
  List<QuitBotTurn> history = const [],
}) async {
  // 1. Crisis first, on-device. Never sent to the LLM.
  final crisis = await detectCrisis(message);
  if (crisis.isCrisis) {
    return QuitBotReply(
      text: crisis.response ?? '',
      isCrisis: true,
      crisisCategory: crisis.category,
    );
  }

  // 2. Retrieve; any failure means the ungrounded fallback.
  var hits = <RetrievedChunk>[];
  try {
    hits = await QuitBotRetriever.instance.retrieve(message);
  } catch (e) {
    debugPrint('QuitBot: retrieval failed, answering ungrounded: $e');
    hits = [];
  }

  // 3. Generate.
  try {
    if (hits.isNotEmpty) {
      final system = await _loadPrompt(
          'assets/quitbot/system_prompt.txt', _fallbackGroundedPrompt);
      final text =
          await _generate(system, buildQuitBotPrompt(message, hits, history));
      return QuitBotReply(
        text: text,
        sources: citedSources(text, hits),
        isGrounded: true,
      );
    }
    final system = await _loadPrompt('assets/quitbot/system_prompt_ungrounded.txt',
        _fallbackUngroundedPrompt);
    final text =
        await _generate(system, buildQuitBotPrompt(message, const [], history));
    return QuitBotReply(text: text, showDisclaimer: true);
  } catch (e) {
    debugPrint('QuitBot: giving up: $e');
    return const QuitBotReply(
      text: "Sorry, I can't connect right now. If you need to talk to someone "
          'about quitting, call 1-800-QUIT-NOW (1-800-784-8669). If you are in '
          'crisis, call or text 988.',
      isError: true,
    );
  }
}


/// Plain-text rendering of a reply for the single-message chat screen:
/// the answer, then numbered sources, then the disclaimer if ungrounded.
String formatQuitBotReply(QuitBotReply reply) {
  final b = StringBuffer(reply.text.trim());
  if (reply.sources.isNotEmpty) {
    b.write('\n\nSources:');
    for (final s in reply.sources) {
      b.write('\n[${s.number}] ${s.title} (${s.url})');
    }
  }
  if (reply.showDisclaimer) {
    b.write('\n\n$kUngroundedDisclaimer');
  }
  return b.toString();
}
