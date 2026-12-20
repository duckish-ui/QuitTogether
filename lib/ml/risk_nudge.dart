import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '/auth/firebase_auth/auth_util.dart';
import 'risk_features.dart';
import 'risk_service.dart';

const _kLastNudgeKey = 'ml_last_risk_nudge_ms';
const _kNudgeCooldown = Duration(hours: 6);

/// Route name of the QuitBot screen (see lib/flutter_flow/nav/nav.dart).
const kQuitBotRouteName = 'AiChatbot';

/// Scores [event] (or, if null, a synthetic `daily` event for "now" with the
/// user's last known mood) and, if the risk is at or above the model's
/// threshold and the user was not nudged in the last 6 hours, shows a
/// dismissible nudge that opens QuitBot.
///
/// Grabs the messenger and router up front, so it is safe to call right
/// before the current page is popped. Never throws.
Future<void> maybeShowRiskNudge(BuildContext context, {RiskEvent? event}) async {
  final userRef = currentUserReference;
  if (userRef == null) {
    return;
  }
  final messenger = ScaffoldMessenger.maybeOf(context);
  final router = GoRouter.maybeOf(context);
  if (messenger == null || router == null) {
    return;
  }

  try {
    final prefs = await SharedPreferences.getInstance();
    final lastMs = prefs.getInt(_kLastNudgeKey);
    final now = DateTime.now();
    if (lastMs != null &&
        now.difference(DateTime.fromMillisecondsSinceEpoch(lastMs)) <
            _kNudgeCooldown) {
      return;
    }

    final threshold = await RiskService.instance.threshold;
    if (threshold == null) {
      return; // No model on this device.
    }

    final history = await RiskHistory.load(userRef, now: now);
    final scored = event ?? RiskEvent.now(mood: history.lastMood ?? 3);
    final risk = await RiskService.instance.scoreEvent(scored, history);
    if (risk == null || risk < threshold) {
      return;
    }

    await prefs.setInt(_kLastNudgeKey, now.millisecondsSinceEpoch);
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(
          content: const Text(
            'Cravings tend to hit around now. Want to talk it through?',
          ),
          duration: const Duration(seconds: 12),
          behavior: SnackBarBehavior.floating,
          showCloseIcon: true,
          action: SnackBarAction(
            label: 'Talk to QuitBot',
            onPressed: () => router.pushNamed(kQuitBotRouteName),
          ),
        ),
      );
  } catch (e) {
    debugPrint('maybeShowRiskNudge: $e');
  }
}
