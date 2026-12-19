// Updated terms (prices follow AI costs): verified clinicians on an older version are asked once; agreeing is
// recorded on the server.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/api/api_models.dart';
import 'package:your_counselor/core/auth/auth_service.dart';
import 'package:your_counselor/core/config.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/main.dart';
import 'package:your_counselor/router.dart';

Future<List<String>> _pump(WidgetTester tester, String? version) async {
  tester.view.physicalSize = const Size(1200, 2400);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final auth = DevAuthService('dev-L2');
  await auth.verifyCode('a@b.c', '123456');
  final accepted = <String>[];
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        authServiceProvider.overrideWithValue(auth),
        meProvider.overrideWith(
          (ref) async => Me(verificationStatus: 'verified', level: 'L2', consentVersion: version),
        ),
        acceptTermsProvider.overrideWithValue((v) async => accepted.add(v)),
      ],
      child: YourCounselorApp(router: buildRouter(initialLocation: '/account')),
    ),
  );
  await tester.pumpAndSettle();
  return accepted;
}

void main() {
  testWidgets('an older version is asked once and the agreement is recorded', (tester) async {
    final accepted = await _pump(tester, '2026-11-v5');
    expect(find.text("We've updated our terms"), findsOneWidget);
    expect(find.textContaining('Prices and credits follow the cost of the AI'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('terms-agree')));
    await tester.pumpAndSettle();
    expect(accepted, [AppConfig.consentVersion]);
    expect(find.text("We've updated our terms"), findsNothing);
  });

  testWidgets('the current version is not asked again', (tester) async {
    await _pump(tester, AppConfig.consentVersion);
    expect(find.text("We've updated our terms"), findsNothing);
  });
}
