// On-device retrieval over the QuitBot knowledge base.
//
// Why not Firestore vector search: the project is on the free Spark plan and the
// corpus is ~35 public-domain pages (~190 chunks). The chunks and their
// embeddings ship as assets/quitbot/kb_index.json (built offline by
// ml/quitbot/build_index.py); brute-force cosine over a few hundred 256-dim
// vectors takes well under a millisecond. Only the user's question is embedded
// at runtime (one embedContent call).
//
// Keep kTopK / kMinScore in sync with ml/quitbot/bot.py so the eval measures this.

import 'dart:convert';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:flutter/foundation.dart' show compute;
import 'package:flutter/services.dart' show rootBundle;
import 'package:google_generative_ai/google_generative_ai.dart';

const String kKbIndexAsset = 'assets/quitbot/kb_index.json';
const String kEmbeddingModel = 'gemini-embedding-001';
const int kTopK = 4;

/// Chunks scoring below this are dropped; if none survive, QuitBot answers
/// ungrounded with a disclaimer. Tune with ml/quitbot/evals/run_eval.py.
const double kMinScore = 0.55;

const _kGeminiApiKey = String.fromEnvironment('GEMINI_API_KEY');

class KbChunk {
  KbChunk(this.id, this.url, this.title, this.text, this.embedding);

  final String id;
  final String url;
  final String title;
  final String text;
  final Float32List embedding; // unit length (normalised at build time)
}

class RetrievedChunk {
  RetrievedChunk(this.chunk, this.score);

  final KbChunk chunk;
  final double score;
}

class KbIndex {
  KbIndex(this.model, this.dim, this.chunks);

  final String model;
  final int dim;
  final List<KbChunk> chunks;
}

// Top-level so it can run in a background isolate via compute().
KbIndex _parseIndex(String raw) {
  final json = jsonDecode(raw) as Map<String, dynamic>;
  final dim = json['dim'] as int;
  final chunks = <KbChunk>[];
  for (final c in json['chunks'] as List) {
    final m = c as Map<String, dynamic>;
    final emb = Float32List.fromList((m['embedding'] as List)
        .map((v) => (v as num).toDouble())
        .toList());
    chunks.add(KbChunk(m['id'] as String, m['url'] as String,
        m['title'] as String, m['text'] as String, emb));
  }
  return KbIndex(json['model'] as String, dim, chunks);
}

/// L2-normalise the first [dim] values. gemini-embedding-001 is a Matryoshka
/// model: its leading dimensions are a valid smaller embedding once
/// re-normalised, which is what output_dimensionality does server-side. Doing it
/// here avoids depending on SDK support for that parameter.
Float32List truncateAndNormalize(List<double> v, int dim) {
  final n = math.min(dim, v.length);
  var sum = 0.0;
  for (var i = 0; i < n; i++) {
    sum += v[i] * v[i];
  }
  final norm = sum > 0 ? math.sqrt(sum) : 1.0;
  final out = Float32List(n);
  for (var i = 0; i < n; i++) {
    out[i] = v[i] / norm;
  }
  return out;
}

/// Cosine similarity for unit vectors is just the dot product.
double dot(Float32List a, Float32List b) {
  final n = math.min(a.length, b.length);
  var s = 0.0;
  for (var i = 0; i < n; i++) {
    s += a[i] * b[i];
  }
  return s;
}

List<RetrievedChunk> topK(Float32List query, List<KbChunk> chunks,
    {int k = kTopK, double minScore = kMinScore}) {
  final scored = [
    for (final c in chunks) RetrievedChunk(c, dot(query, c.embedding))
  ]..sort((a, b) => b.score.compareTo(a.score));
  return scored.take(k).where((r) => r.score >= minScore).toList();
}

class QuitBotRetriever {
  QuitBotRetriever._();

  static final QuitBotRetriever instance = QuitBotRetriever._();

  Future<KbIndex>? _index;
  GenerativeModel? _embedder;

  /// Loads and parses the asset once, on first use. Throws if the asset is
  /// missing (e.g. not built yet or not listed in pubspec.yaml).
  Future<KbIndex> get index => _index ??= rootBundle
          .loadString(kKbIndexAsset)
          .then((raw) => compute(_parseIndex, raw))
          .catchError((Object e) {
        _index = null; // allow a retry next time
        throw e;
      });

  Future<Float32List> embedQuery(String text, int dim) async {
    _embedder ??=
        GenerativeModel(model: kEmbeddingModel, apiKey: _kGeminiApiKey);
    final resp = await _embedder!.embedContent(
      Content.text(text),
      taskType: TaskType.retrievalQuery,
    );
    return truncateAndNormalize(resp.embedding.values, dim);
  }

  /// Top-k chunks for [question]. Throws on missing asset / network errors;
  /// the caller decides how to fall back.
  Future<List<RetrievedChunk>> retrieve(String question,
      {int k = kTopK, double minScore = kMinScore}) async {
    final idx = await index;
    final q = await embedQuery(question, idx.dim);
    return topK(q, idx.chunks, k: k, minScore: minScore);
  }
}
