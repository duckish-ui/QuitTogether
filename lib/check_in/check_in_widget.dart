import 'dart:async';

import '/auth/firebase_auth/auth_util.dart';
import '/backend/backend.dart';
import '/flutter_flow/flutter_flow_theme.dart';
import '/flutter_flow/flutter_flow_util.dart';
import '/flutter_flow/flutter_flow_widgets.dart';
import '/ml/ml_consent.dart';
import '/ml/risk_features.dart';
import '/ml/risk_nudge.dart';
import '/ml/trigger_classifier.dart';
import 'package:flutter/material.dart';
import 'check_in_model.dart';
export 'check_in_model.dart';

/// Log a craving, a slip, or a plain daily check-in.
/// Writes to `users/{uid}/check_ins` (see docs/ml/DATA_CONTRACT.md).
class CheckInWidget extends StatefulWidget {
  const CheckInWidget({super.key});

  @override
  State<CheckInWidget> createState() => _CheckInWidgetState();
}

class _CheckInWidgetState extends State<CheckInWidget> {
  late CheckInModel _model;

  final scaffoldKey = GlobalKey<ScaffoldState>();

  static const _types = <(String, String, IconData)>[
    ('craving', 'Craving', Icons.local_fire_department_outlined),
    ('slip', 'I slipped', Icons.replay_rounded),
    ('daily', 'Just checking in', Icons.wb_sunny_outlined),
  ];

  static const _moods = <(int, String, String)>[
    (1, '😣', 'Very low'),
    (2, '🙁', 'Low'),
    (3, '😐', 'Okay'),
    (4, '🙂', 'Good'),
    (5, '😄', 'Very good'),
  ];

  static const _triggerNames = <String, String>{
    'stress': 'Stress',
    'social': 'Social',
    'alcohol': 'Alcohol',
    'boredom': 'Boredom',
    'after_meals': 'After meals',
    'other': 'Other',
  };

  @override
  void initState() {
    super.initState();
    _model = createModel(context, () => CheckInModel());

    _model.noteController ??= TextEditingController();
    _model.noteFocusNode ??= FocusNode();
  }

  @override
  void dispose() {
    _model.dispose();

    super.dispose();
  }

  Future<void> _answerConsent(bool consent) async {
    safeSetState(() => _model.consentAnswered = true);
    try {
      await setMlConsent(consent);
    } catch (e) {
      if (mounted) {
        safeSetState(() => _model.consentAnswered = false);
        showSnackbar(context, 'Could not save your choice. Please try again.');
      }
    }
  }

  Future<void> _save(UsersRecord user) async {
    final mood = _model.mood;
    if (mood == null) {
      showSnackbar(context, 'Please pick how you are feeling.');
      return;
    }
    final userRef = currentUserReference;
    if (userRef == null || _model.isSaving) {
      return;
    }
    safeSetState(() => _model.isSaving = true);

    final now = DateTime.now();
    final type = _model.type;
    final intensity = _model.isDaily ? 0 : _model.intensity.round();
    final trigger = _model.trigger;
    final note = _model.noteController?.text.trim() ?? '';
    final tzOffsetMin = now.timeZoneOffset.inMinutes;

    try {
      final checkInRef = CheckInsRecord.createDoc(userRef);
      await checkInRef.set(createCheckInsRecordData(
        createdAt: now,
        type: type,
        intensity: intensity,
        mood: mood,
        trigger: trigger,
        triggerSource: trigger.isEmpty ? '' : 'user',
        note: note,
        tzOffsetMin: tzOffsetMin,
      ));

      // Fire and forget: label the trigger from the note (only with consent).
      unawaited(classifyCheckInTrigger(
        checkIn: checkInRef,
        note: note,
        pickedTrigger: trigger,
        mlConsent: user.mlConsent,
      ));

      if (!mounted) {
        return;
      }
      showSnackbar(context, 'Check-in saved. Nice work showing up.');

      // Slips are outcomes, not prediction rows, so they are not scored.
      if (type != 'slip') {
        unawaited(maybeShowRiskNudge(
          context,
          event: RiskEvent(
            createdAt: now,
            type: type,
            intensity: intensity,
            mood: mood,
            trigger: trigger,
            tzOffsetMin: tzOffsetMin,
          ),
        ));
      }
      context.safePop();
    } catch (e) {
      if (mounted) {
        safeSetState(() => _model.isSaving = false);
        showSnackbar(context, 'Could not save your check-in. Please try again.');
      }
    }
  }

  TextStyle _sectionStyle(BuildContext context) =>
      FlutterFlowTheme.of(context).titleMedium.override(
            fontFamily: 'Lexend',
            letterSpacing: 0.0,
          );

  Widget _section(BuildContext context, String title, Widget child) => Padding(
        padding: EdgeInsetsDirectional.fromSTEB(20.0, 20.0, 20.0, 0.0),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Semantics(
              header: true,
              child: Text(title, style: _sectionStyle(context)),
            ),
            SizedBox(height: 10.0),
            child,
          ],
        ),
      );

  Widget _consentCard(BuildContext context) {
    final theme = FlutterFlowTheme.of(context);
    return Padding(
      padding: EdgeInsetsDirectional.fromSTEB(16.0, 16.0, 16.0, 0.0),
      child: Container(
        width: double.infinity,
        decoration: BoxDecoration(
          color: theme.secondaryBackground,
          borderRadius: BorderRadius.circular(16.0),
          border: Border.all(color: theme.alternate),
        ),
        padding: EdgeInsets.all(16.0),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.shield_outlined, color: theme.primary),
                SizedBox(width: 8.0),
                Expanded(
                  child: Semantics(
                    header: true,
                    child: Text(
                      'Help improve QuitTogether?',
                      style: _sectionStyle(context),
                    ),
                  ),
                ),
              ],
            ),
            SizedBox(height: 8.0),
            Text(
              kMlConsentExplanation,
              style: theme.bodyMedium.override(
                fontFamily: 'Lexend',
                letterSpacing: 0.0,
              ),
            ),
            SizedBox(height: 12.0),
            Wrap(
              spacing: 12.0,
              runSpacing: 8.0,
              children: [
                FFButtonWidget(
                  onPressed: () => _answerConsent(true),
                  text: "Yes, I'm in",
                  options: FFButtonOptions(
                    height: 44.0,
                    padding:
                        EdgeInsetsDirectional.fromSTEB(20.0, 0.0, 20.0, 0.0),
                    color: theme.primary,
                    textStyle: theme.titleSmall.override(
                      fontFamily: 'Lexend',
                      color: Colors.white,
                      letterSpacing: 0.0,
                    ),
                    elevation: 0.0,
                    borderRadius: BorderRadius.circular(30.0),
                  ),
                ),
                FFButtonWidget(
                  onPressed: () => _answerConsent(false),
                  text: 'No thanks',
                  options: FFButtonOptions(
                    height: 44.0,
                    padding:
                        EdgeInsetsDirectional.fromSTEB(20.0, 0.0, 20.0, 0.0),
                    color: theme.secondaryBackground,
                    textStyle: theme.titleSmall.override(
                      fontFamily: 'Lexend',
                      color: theme.primaryText,
                      letterSpacing: 0.0,
                    ),
                    elevation: 0.0,
                    borderSide: BorderSide(color: theme.alternate, width: 1.0),
                    borderRadius: BorderRadius.circular(30.0),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _chip({
    required BuildContext context,
    required Widget label,
    required bool selected,
    required ValueChanged<bool> onSelected,
  }) {
    final theme = FlutterFlowTheme.of(context);
    return ChoiceChip(
      label: label,
      selected: selected,
      onSelected: onSelected,
      selectedColor: theme.primary,
      backgroundColor: theme.secondaryBackground,
      side: BorderSide(color: selected ? theme.primary : theme.alternate),
      labelStyle: theme.bodyMedium.override(
        fontFamily: 'Lexend',
        color: selected ? Colors.white : theme.primaryText,
        letterSpacing: 0.0,
      ),
      showCheckmark: false,
      padding: EdgeInsets.symmetric(horizontal: 10.0, vertical: 8.0),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = FlutterFlowTheme.of(context);

    return GestureDetector(
      onTap: () => FocusScope.of(context).unfocus(),
      child: Scaffold(
        key: scaffoldKey,
        backgroundColor: theme.primaryBackground,
        appBar: AppBar(
          backgroundColor: theme.primaryBackground,
          automaticallyImplyLeading: false,
          leading: IconButton(
            tooltip: 'Back',
            icon: Icon(
              Icons.chevron_left_rounded,
              color: theme.primaryText,
              size: 32.0,
            ),
            onPressed: () => context.safePop(),
          ),
          title: Text(
            'Check in',
            style: theme.headlineSmall.override(
              fontFamily: 'Lexend',
              letterSpacing: 0.0,
            ),
          ),
          centerTitle: false,
          elevation: 0.0,
        ),
        body: SafeArea(
          top: true,
          child: StreamBuilder<UsersRecord>(
            stream: UsersRecord.getDocument(currentUserReference!),
            builder: (context, snapshot) {
              if (!snapshot.hasData) {
                return Center(
                  child: SizedBox(
                    width: 40.0,
                    height: 40.0,
                    child: CircularProgressIndicator(color: theme.primary),
                  ),
                );
              }
              final user = snapshot.data!;
              final showConsent =
                  !user.hasMlConsent() && !_model.consentAnswered;

              return SingleChildScrollView(
                padding: EdgeInsets.only(bottom: 32.0),
                child: Column(
                  mainAxisSize: MainAxisSize.max,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (showConsent) _consentCard(context),
                    _section(
                      context,
                      'What is happening?',
                      SizedBox(
                        width: double.infinity,
                        child: SegmentedButton<String>(
                          segments: [
                            for (final (value, label, icon) in _types)
                              ButtonSegment<String>(
                                value: value,
                                label: Text(label, textAlign: TextAlign.center),
                                icon: Icon(icon),
                              ),
                          ],
                          selected: {_model.type},
                          showSelectedIcon: false,
                          onSelectionChanged: (s) =>
                              safeSetState(() => _model.type = s.first),
                        ),
                      ),
                    ),
                    if (!_model.isDaily)
                      _section(
                        context,
                        _model.type == 'slip'
                            ? 'How strong was the urge?'
                            : 'How strong is the craving?',
                        Row(
                          children: [
                            Text('1', style: theme.bodyMedium),
                            Expanded(
                              child: Slider(
                                value: _model.intensity,
                                min: 1.0,
                                max: 10.0,
                                divisions: 9,
                                label: _model.intensity.round().toString(),
                                semanticFormatterCallback: (v) =>
                                    'Intensity ${v.round()} out of 10',
                                activeColor: theme.primary,
                                inactiveColor: theme.alternate,
                                onChanged: (v) =>
                                    safeSetState(() => _model.intensity = v),
                              ),
                            ),
                            Text('10', style: theme.bodyMedium),
                          ],
                        ),
                      ),
                    _section(
                      context,
                      'How are you feeling?',
                      Wrap(
                        spacing: 8.0,
                        runSpacing: 8.0,
                        children: [
                          for (final (value, emoji, name) in _moods)
                            Tooltip(
                              message: name,
                              child: _chip(
                                context: context,
                                label: Text(
                                  emoji,
                                  semanticsLabel: 'Mood: $name',
                                  style: TextStyle(fontSize: 24.0),
                                ),
                                selected: _model.mood == value,
                                onSelected: (_) =>
                                    safeSetState(() => _model.mood = value),
                              ),
                            ),
                        ],
                      ),
                    ),
                    _section(
                      context,
                      'What set it off? (optional)',
                      Wrap(
                        spacing: 8.0,
                        runSpacing: 8.0,
                        children: [
                          for (final label in kTriggerLabels)
                            _chip(
                              context: context,
                              label: Text(_triggerNames[label] ?? label),
                              selected: _model.trigger == label,
                              // Tap again to clear.
                              onSelected: (selected) => safeSetState(() =>
                                  _model.trigger = selected ? label : ''),
                            ),
                        ],
                      ),
                    ),
                    _section(
                      context,
                      'Anything you want to note? (optional)',
                      TextFormField(
                        controller: _model.noteController,
                        focusNode: _model.noteFocusNode,
                        minLines: 2,
                        maxLines: 5,
                        maxLength: 500,
                        textCapitalization: TextCapitalization.sentences,
                        decoration: InputDecoration(
                          hintText: 'Where were you, what was going on…',
                          hintStyle: theme.labelMedium,
                          filled: true,
                          fillColor: theme.secondaryBackground,
                          enabledBorder: OutlineInputBorder(
                            borderSide: BorderSide(color: theme.alternate),
                            borderRadius: BorderRadius.circular(12.0),
                          ),
                          focusedBorder: OutlineInputBorder(
                            borderSide:
                                BorderSide(color: theme.primary, width: 2.0),
                            borderRadius: BorderRadius.circular(12.0),
                          ),
                        ),
                        style: theme.bodyMedium.override(
                          fontFamily: 'Lexend',
                          letterSpacing: 0.0,
                        ),
                      ),
                    ),
                    Padding(
                      padding:
                          EdgeInsetsDirectional.fromSTEB(20.0, 16.0, 20.0, 0.0),
                      child: FFButtonWidget(
                        onPressed:
                            _model.isSaving ? null : () => _save(user),
                        text: _model.isSaving ? 'Saving…' : 'Save check-in',
                        options: FFButtonOptions(
                          width: double.infinity,
                          height: 52.0,
                          color: theme.primary,
                          textStyle: theme.titleSmall.override(
                            fontFamily: 'Lexend',
                            color: Colors.white,
                            letterSpacing: 0.0,
                          ),
                          elevation: 2.0,
                          borderRadius: BorderRadius.circular(30.0),
                        ),
                      ),
                    ),
                  ],
                ),
              );
            },
          ),
        ),
      ),
    );
  }
}
