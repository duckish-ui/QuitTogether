import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:firebase_storage/firebase_storage.dart';
import 'package:flutter/foundation.dart';

/// Outcome of [deleteCurrentAccount].
enum DeleteAccountResult {
  /// Data and the Firebase Auth user are gone.
  deleted,

  /// Firebase wants a fresh sign-in before it deletes the Auth user. The
  /// caller should sign the user out and ask them to sign in and try again.
  needsRecentLogin,

  /// Something else went wrong; nothing more is known.
  failed,
}

/// Firebase rejects `User.delete()` with `requires-recent-login` once the last
/// sign-in is older than about five minutes. Checking first means we usually
/// ask for a fresh sign-in *before* deleting any data, instead of leaving
/// the user with their data deleted and their account still there.
const kRecentLoginWindow = Duration(minutes: 5);

/// Whether [lastSignIn] is recent enough for Firebase to allow deletion.
/// A missing time counts as not recent.
@visibleForTesting
bool signedInRecently(DateTime? lastSignIn, {DateTime? now}) {
  if (lastSignIn == null) return false;
  final age = (now ?? DateTime.now()).difference(lastSignIn);
  return age < kRecentLoginWindow;
}

/// Deletes everything the app stores for the signed-in user, then the
/// Firebase Auth user itself:
///
/// 1. `users/{uid}/check_ins/*`
/// 2. the user's goals (`budgets` where `userBudgets` is the user, and their
///    `budgetList` doc, kept under those names from the original template)
/// 3. profile uploads in Storage under `users/{uid}/uploads/` (best effort)
/// 4. the `users/{uid}` document
/// 5. the Firebase Auth user
///
/// Anonymous (guest) users skip the recent-login check: they can't sign in
/// again, and Firebase rarely asks them to.
Future<DeleteAccountResult> deleteCurrentAccount({
  FirebaseAuth? auth,
  FirebaseFirestore? firestore,
  FirebaseStorage? storage,
}) async {
  auth ??= FirebaseAuth.instance;
  firestore ??= FirebaseFirestore.instance;

  final user = auth.currentUser;
  if (user == null) return DeleteAccountResult.failed;

  if (!user.isAnonymous && !signedInRecently(user.metadata.lastSignInTime)) {
    return DeleteAccountResult.needsRecentLogin;
  }

  try {
    final userRef = firestore.collection('users').doc(user.uid);

    await _deleteAll(userRef.collection('check_ins'));
    await _deleteAll(firestore
        .collection('budgets')
        .where('userBudgets', isEqualTo: userRef));
    await _deleteAll(firestore
        .collection('budgetList')
        .where('budgetUser', isEqualTo: userRef));
    await _deleteUploads(storage, user.uid);
    await userRef.delete();

    await user.delete();
    return DeleteAccountResult.deleted;
  } on FirebaseAuthException catch (e) {
    if (e.code == 'requires-recent-login') {
      return DeleteAccountResult.needsRecentLogin;
    }
    debugPrint('Account deletion failed: ${e.code}');
    return DeleteAccountResult.failed;
  } catch (e) {
    debugPrint('Account deletion failed: $e');
    return DeleteAccountResult.failed;
  }
}

/// Deletes every document [query] matches, in batches under Firestore's
/// 500-writes-per-batch limit.
Future<void> _deleteAll(Query<Map<String, dynamic>> query) async {
  while (true) {
    final page = await query.limit(400).get();
    if (page.docs.isEmpty) return;
    final batch = query.firestore.batch();
    for (final doc in page.docs) {
      batch.delete(doc.reference);
    }
    await batch.commit();
    if (page.docs.length < 400) return;
  }
}

/// Profile photos are uploaded to `users/{uid}/uploads/`. Storage may not be
/// set up on every Firebase project, so a failure here doesn't stop the rest
/// of the deletion.
Future<void> _deleteUploads(FirebaseStorage? storage, String uid) async {
  try {
    storage ??= FirebaseStorage.instance;
    final listing = await storage.ref('users/$uid/uploads').listAll();
    for (final item in listing.items) {
      await item.delete();
    }
  } catch (e) {
    debugPrint('Skipped deleting uploads: $e');
  }
}
