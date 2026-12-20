import 'package:flutter_test/flutter_test.dart';
import 'package:finalcongappproj/account/delete_account.dart';

void main() {
  final now = DateTime(2026, 12, 19, 12, 0);

  test('a sign-in a minute ago is recent', () {
    expect(signedInRecently(now.subtract(Duration(minutes: 1)), now: now),
        isTrue);
  });

  test('a sign-in older than the window is not recent', () {
    expect(signedInRecently(now.subtract(Duration(minutes: 6)), now: now),
        isFalse);
  });

  test('an unknown sign-in time is not recent', () {
    expect(signedInRecently(null, now: now), isFalse);
  });
}
