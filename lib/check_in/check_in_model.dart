import '/flutter_flow/flutter_flow_util.dart';
import 'check_in_widget.dart' show CheckInWidget;
import 'package:flutter/material.dart';

class CheckInModel extends FlutterFlowModel<CheckInWidget> {
  ///  Local state fields for this page.

  /// One of 'craving', 'slip', 'daily'.
  String type = 'craving';

  /// Craving strength 1–10 (stored as 0 for 'daily').
  double intensity = 5.0;

  /// 1 = very low … 5 = very good. Null until picked.
  int? mood;

  /// One of kTriggerLabels, or '' if no chip is picked.
  String trigger = '';

  bool isSaving = false;

  /// Set once the user answers the consent card on this screen, so the card
  /// hides immediately while Firestore catches up.
  bool consentAnswered = false;

  ///  State fields for stateful widgets in this page.

  // State field(s) for note TextField widget.
  FocusNode? noteFocusNode;
  TextEditingController? noteController;

  bool get isDaily => type == 'daily';

  @override
  void initState(BuildContext context) {}

  @override
  void dispose() {
    noteFocusNode?.dispose();
    noteController?.dispose();
  }
}
