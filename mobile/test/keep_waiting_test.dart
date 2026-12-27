// keepWaiting (27 Dec 2026): when the connection drops during a long AI job, ask the server for the finished result.
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/api/api_exceptions.dart';
import 'package:your_counselor/core/growth/keep_waiting.dart';

void main() {
  const quick = Duration(milliseconds: 1);

  test('an answer is returned as is', () async {
    expect(await keepWaiting(() async => 1, check: () async => 2, every: quick), 1);
  });

  test('a dropped connection: waits for the saved result', () async {
    var checks = 0, waiting = 0;
    final got = await keepWaiting<int>(
      () async => throw const NetworkProblem(timedOut: true),
      check: () async => ++checks < 3 ? null : 7,
      onWaiting: () => waiting++,
      every: quick,
    );
    expect((got, checks, waiting), (7, 3, 1));
  });

  test('still offline while checking: keeps trying', () async {
    var checks = 0;
    final got = await keepWaiting<int>(
      () async => throw const NetworkProblem(),
      check: () async => ++checks < 2 ? throw const NetworkProblem() : 5,
      every: quick,
    );
    expect(got, 5);
  });

  test('nothing ever arrives: the original error after the last try', () async {
    await expectLater(
      keepWaiting<int>(() async => throw const NetworkProblem(), check: () async => null, every: quick, tries: 3),
      throwsA(isA<NetworkProblem>()),
    );
  });

  test('other errors are not waited on', () async {
    var checks = 0;
    await expectLater(
      keepWaiting<int>(() async => throw const ServerProblem(500), check: () async => ++checks, every: quick),
      throwsA(isA<ServerProblem>()),
    );
    expect(checks, 0);
  });
}
