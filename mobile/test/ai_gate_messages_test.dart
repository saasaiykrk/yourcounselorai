// The AI safety gate's stops (server: app/ai_gate.py) reach the counsellor in the server's own words: a technical
// issue that the team is fixing, never "come back tomorrow" (owner, 27 Dec 2026).
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/api/api_client.dart';
import 'package:your_counselor/core/api/api_exceptions.dart';

void main() {
  const tech =
      "We're facing a technical issue on our servers. Our team is already working on it and it will be "
      'fixed soon. Your credits are back.';

  test('every stop shows the server message', () {
    for (final code in ['ai_stopped', 'ai_paused', 'feature_off']) {
      final e = mapStatus(503, {
        'detail': {'error': code, 'message': tech},
      });
      expect(e, isA<BillingRefused>());
      expect((e as BillingRefused).message, tech);
      expect(e.message.toLowerCase(), isNot(contains('tomorrow')));
    }
  });

  test('a misuse stop and too many requests keep their own words', () {
    final e = mapStatus(429, {
      'detail': {'error': 'too_fast', 'message': 'Please wait a few minutes and try again.'},
    });
    expect((e as BillingRefused).message, 'Please wait a few minutes and try again.');
  });
}
