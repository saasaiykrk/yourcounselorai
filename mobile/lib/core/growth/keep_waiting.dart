import '../api/api_exceptions.dart';

/// Long AI jobs (a script, a free guide) can take a few minutes. A mobile network or the cloud entrance may close a
/// connection that stays silent that long, while the server goes on and saves the result (owner, 27 Dec 2026: "the
/// PDF was ready, but it said couldn't reach YourCounselor"). So when the connection drops, keep asking the server
/// for the finished result instead of showing an error.
///
/// Runs [start]; on a [NetworkProblem] calls [check] every [every] until it returns a result or [tries] run out,
/// then throws the original error. [onWaiting] is told once, when the waiting starts.
Future<T> keepWaiting<T>(
  Future<T> Function() start, {
  required Future<T?> Function() check,
  void Function()? onWaiting,
  Duration every = const Duration(seconds: 10),
  int tries = 30,
}) async {
  try {
    return await start();
  } on NetworkProblem {
    onWaiting?.call();
    for (var i = 0; i < tries; i++) {
      await Future<void>.delayed(every);
      try {
        final found = await check();
        if (found != null) return found;
      } on NetworkProblem {
        // still offline: keep trying
      }
    }
    rethrow;
  }
}
