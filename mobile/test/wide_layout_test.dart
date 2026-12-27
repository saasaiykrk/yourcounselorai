// The web panel on a computer (and tablets): the tabs move from the bottom bar to a side rail.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/auth/auth_service.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/main.dart';
import 'package:your_counselor/router.dart';

Future<void> _pump(WidgetTester tester, Size size) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final auth = DevAuthService('dev-L2');
  await auth.verifyCode('a@b.c', '123456');
  await tester.pumpWidget(
    ProviderScope(
      overrides: [authServiceProvider.overrideWithValue(auth)],
      child: YourCounselorApp(router: buildRouter(initialLocation: '/account')),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('a phone-sized window keeps the bottom bar', (tester) async {
    await _pump(tester, const Size(390, 844));
    expect(find.byType(NavigationBar), findsOneWidget);
    expect(find.byType(NavigationRail), findsNothing);
  });

  testWidgets('a wide window gets the side rail, and its tabs work', (tester) async {
    await _pump(tester, const Size(1280, 800));
    expect(find.byType(NavigationRail), findsOneWidget);
    expect(find.byType(NavigationBar), findsNothing);
    await tester.tap(find.descendant(of: find.byType(NavigationRail), matching: find.text('Knowledge')));
    await tester.pumpAndSettle();
    // Left to right: Consult · (Growth when on) · Calendar · Knowledge · History · Account; Growth is off here.
    expect(tester.widget<NavigationRail>(find.byType(NavigationRail)).selectedIndex, 2);
  });
}
