import '/auth/firebase_auth/auth_util.dart';
import '/backend/backend.dart';
import '/flutter_flow/flutter_flow_util.dart';

/// Plain-words explanation shown wherever the user is asked about consent.
const kMlConsentExplanation =
    'Your check-ins stay in your own account. If you opt in, de-identified '
    'check-ins (no name, email or notes) help us improve the craving-risk '
    'feature. You can change this any time in Settings.';

/// Writes `ml_consent` and `ml_consent_at` on the signed-in user's document.
Future<void> setMlConsent(bool consent) async {
  final ref = currentUserReference;
  if (ref == null) {
    return;
  }
  await ref.update(createUsersRecordData(
    mlConsent: consent,
    mlConsentAt: getCurrentTimestamp,
  ));
}
