// Webinar demos and the tab order (owner, 27 Dec 2026).
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/api/api_models.dart';
import 'package:your_counselor/core/api/billing_models.dart';
import 'package:your_counselor/features/billing/pricing_screen.dart';
import 'package:your_counselor/core/auth/auth_service.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/demo/demo_widgets.dart';
import 'package:your_counselor/features/onboarding/onboarding_screens.dart';
import 'package:your_counselor/main.dart';
import 'package:your_counselor/router.dart';

Me _me({String status = 'pending', bool growth = true, Map<String, dynamic>? demo}) => Me.fromJson({
  'verification_status': status,
  'level': status == 'verified' ? 'L2' : null,
  'features': {'growth': growth, 'unlocked': <String>[]},
  'demo': ?demo,
});

final _later = DateTime.now().add(const Duration(hours: 5)).toUtc().toIso8601String();
final _running = {'active': true, 'ends_at': _later, 'ended': false, 'paid': false, 'booking_slug': 'demo-abc123'};
const _ended = {'active': false, 'ends_at': '2026-12-26T10:00:00+00:00', 'ended': true, 'paid': false};
const _paid = {'active': false, 'ends_at': '2026-12-26T10:00:00+00:00', 'ended': false, 'paid': true};

Future<void> _pumpShell(WidgetTester tester, Me me) async {
  final auth = DevAuthService('dev-L2');
  await auth.verifyCode('a@b.c', '123456');
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        authServiceProvider.overrideWithValue(auth),
        meProvider.overrideWith((_) async => me),
        billingPlansProvider.overrideWith(
          (_) async => BillingPlans.fromJson({
            'enabled': true,
            'currency': 'INR',
            'plans': [
              {
                'id': 'learn',
                'kind': 'tier',
                'name': 'Learn',
                'price_month': 59900,
                'periods': ['month', 'year'],
              },
              {
                'id': 'practice',
                'kind': 'tier',
                'name': 'Practice',
                'price_month': 99900,
                'periods': ['month'],
              },
            ],
          }),
        ),
      ],
      child: YourCounselorApp(router: buildRouter(initialLocation: '/account')),
    ),
  );
  await tester.pumpAndSettle();
}

List<String> _tabLabels(WidgetTester tester) => [
  for (final d in tester.widget<NavigationBar>(find.byType(NavigationBar)).destinations)
    (d as NavigationDestination).label,
];

void main() {
  test('the app reads the demo from /v1/me', () {
    final me = _me(demo: _running);
    expect((me.demoActive, me.demoEnded, me.demoEndsAt!.isAfter(DateTime.now())), (true, false, true));
    expect(_me(demo: _ended).demoEnded, isTrue);
    expect((_me().demoActive, _me().demoEnded), (false, false), reason: 'no demo');
  });

  test('where each account starts', () {
    expect(routeForProfile(_me(status: 'verified')), '/consult', reason: 'owner, 27 Dec 2026: Consult first again');
    expect(routeForProfile(_me(status: 'verified', growth: false)), '/consult');
    expect(routeForProfile(_me(demo: _running)), '/growth', reason: 'a demo starts on Growth Studio');
    expect(routeForProfile(_me(demo: _running, growth: false)), '/calendar');
    expect(routeForProfile(_me(demo: _ended)), '/education', reason: 'no plan: the app stays, on Knowledge');
    expect(routeForProfile(_me(demo: _paid)), '/growth', reason: 'paid: no waiting for what is not clinical');
    expect(routeForProfile(_me()), '/pending');
    expect(
      routeForProfile(_me(status: 'verified', demo: _ended)),
      '/consult',
      reason: 'verified accounts go home',
    );
  });

  test('hours left on the banner', () {
    final now = DateTime(2026, 12, 27, 10);
    expect(demoTimeLeft(now.add(const Duration(hours: 23, minutes: 10)), now), 'Demo: 24 hours left');
    expect(demoTimeLeft(now.add(const Duration(minutes: 61)), now), 'Demo: 2 hours left');
    expect(demoTimeLeft(now.add(const Duration(minutes: 60)), now), 'Demo: 1 hour left');
    expect(demoTimeLeft(now.add(const Duration(minutes: 25)), now), 'Demo: 25 min left');
    expect(demoTimeLeft(now, now), 'Demo ending now');
  });

  testWidgets('tabs left to right: Consult, Growth, Calendar, Knowledge, History, Account', (tester) async {
    await _pumpShell(tester, _me(status: 'verified'));
    expect(_tabLabels(tester), ['Consult', 'Growth', 'Calendar', 'Knowledge', 'History', 'Account']);
    expect(find.byKey(const ValueKey('demo-banner')), findsNothing);
  });

  testWidgets('a demo has no Consult or History tab, and shows the hours left', (tester) async {
    await _pumpShell(tester, _me(demo: _running));
    expect(_tabLabels(tester), ['Growth', 'Calendar', 'Knowledge', 'Account']);
    expect(find.byKey(const ValueKey('demo-banner')), findsOneWidget);
    expect(find.textContaining('hours left · Choose a plan'), findsOneWidget);
  });

  testWidgets('after a demo ends without a plan: Knowledge and Account stay, and Learn is offered', (tester) async {
    await _pumpShell(tester, _me(demo: _ended));
    expect(_tabLabels(tester), ['Growth', 'Calendar', 'Knowledge', 'Account']);
    expect(find.text('Demo ended · Learn ₹599/month · Choose a plan'), findsOneWidget);

    // Growth Studio: Learn ₹599 at least, then credits.
    await tester.tap(find.text('Growth'));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('upgrade-growth')), findsOneWidget);
    expect(find.textContaining('Growth Studio starts with Learn at ₹599/month'), findsOneWidget);
    expect(find.text('Choose Learn'), findsOneWidget);

    // Appointments: Practice ₹999.
    await tester.tap(find.text('Calendar'));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('upgrade-calendar')), findsOneWidget);
    expect(find.textContaining('start with Practice at ₹999/month'), findsOneWidget);

    // Choose Practice opens the plans.
    await tester.tap(find.text('Choose Practice'));
    await tester.pumpAndSettle();
    expect(find.byType(PricingScreen), findsOneWidget);
  });

  testWidgets('paid before verification: Growth and Calendar open, no Consult or History, no banner', (tester) async {
    await _pumpShell(tester, _me(demo: _paid));
    expect(_tabLabels(tester), ['Growth', 'Calendar', 'Knowledge', 'Account']);
    expect(find.byKey(const ValueKey('demo-banner')), findsNothing);
    expect(find.byKey(const ValueKey('upgrade-growth')), findsNothing);
  });

  testWidgets('the code dialog returns the code typed', (tester) async {
    String? got;
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => TextButton(
            onPressed: () async =>
                got = await showDialog<String>(context: context, builder: (_) => const DemoCodeDialog()),
            child: const Text('open'),
          ),
        ),
      ),
    );
    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const ValueKey('demo-code-field')), ' webinar27 ');
    await tester.tap(find.byKey(const ValueKey('demo-code-start')));
    await tester.pumpAndSettle();
    expect(got, 'webinar27');
  });
}
