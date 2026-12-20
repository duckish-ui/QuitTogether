/// A loaded risk model: takes the 14-float feature vector and returns the
/// sigmoid probability of a slip in the next 24 hours.
abstract class RiskInterpreter {
  double run(List<double> features);
  void close();
}
