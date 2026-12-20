import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:finalcongappproj/quitbot/grounded_quitbot.dart';
import 'package:finalcongappproj/quitbot/retriever.dart';

RetrievedChunk hit(String id, String url) =>
    RetrievedChunk(KbChunk(id, url, 'Title $id', 'text', Float32List(1)), 0.9);

void main() {
  final hits = [
    hit('a', 'https://smokefree.gov/a'),
    hit('b', 'https://smokefree.gov/b'),
    hit('c', 'https://www.cancer.gov/c'),
  ];

  test('sources keep the number the answer used', () {
    final s = citedSources('Try a walk [3]. Also [1] and again [3].', hits);
    expect(s.map((x) => x.number), [3, 1]);
    expect(s.first.url, 'https://www.cancer.gov/c');
  });

  test('out-of-range citations are ignored', () {
    expect(citedSources('See [0] and [9].', hits), isEmpty);
  });

  test('formatted reply lists sources by their cited number', () {
    final text = formatQuitBotReply(QuitBotReply(
      text: 'Cravings pass [3].',
      sources: citedSources('Cravings pass [3].', hits),
      isGrounded: true,
    ));
    expect(text, contains('[3] Title c (https://www.cancer.gov/c)'));
    expect(text, isNot(contains('[1]')));
  });

  test('ungrounded replies carry the disclaimer', () {
    final text = formatQuitBotReply(
        const QuitBotReply(text: 'Hi', showDisclaimer: true));
    expect(text, contains(kUngroundedDisclaimer));
  });
}
