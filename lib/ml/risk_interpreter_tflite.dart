import 'package:tflite_flutter/tflite_flutter.dart';

import 'risk_interpreter_base.dart';

/// Loads the TFLite model from [assetPath] (full path, e.g.
/// 'assets/ml/risk_model.tflite', as tflite_flutter >= 0.10 expects).
/// Throws if the asset is missing; the caller handles that.
Future<RiskInterpreter?> loadRiskInterpreter(String assetPath) async {
  final interpreter = await Interpreter.fromAsset(assetPath);
  return _TfliteRiskInterpreter(interpreter);
}

class _TfliteRiskInterpreter implements RiskInterpreter {
  _TfliteRiskInterpreter(this._interpreter);

  final Interpreter _interpreter;

  @override
  double run(List<double> features) {
    // Input [1, 14] float32, output [1, 1] float32.
    final input = [features];
    final output = [
      [0.0]
    ];
    _interpreter.run(input, output);
    return output[0][0];
  }

  @override
  void close() => _interpreter.close();
}
