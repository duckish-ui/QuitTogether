/// Platform-neutral wrapper around the TFLite interpreter, so that code which
/// scores risk still compiles on web (where tflite_flutter / dart:ffi is not
/// available) and simply gets no model there.
export 'risk_interpreter_base.dart';
export 'risk_interpreter_stub.dart'
    if (dart.library.ffi) 'risk_interpreter_tflite.dart';
