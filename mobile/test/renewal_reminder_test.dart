// Renewal reminder (owner, 26 Dec 2026): from 7 days before a plan ends, a pop-up when the app opens, at most once a
// day, to renew monthly or yearly right there, or "I'll do it later".
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/api/billing_models.dart';
import 'package:your_counselor/core/billing/payment_gateway.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/billing/renewal_reminder.dart';

import 'billing_test.dart' show FakeBilling, FakeGateway;

class _Store implements RenewalReminderStore {
  String? day;

  @override
  Future<String?> lastShown() async => day;

  @override
  Future<void> shown(String d) async => day = d;
}

final _now = DateTime(2026, 12, 26, 10);

BillingStatus _status(Duration left, {bool renewed = false, bool trial = false, String id = 'scale'}) => BillingStatus(
  enabled: true,
  plan: CurrentPlan(id: id, name: 'Scale', period: 'month', trial: trial, expiresAt: _now.add(left)),
  subscriptions: [if (renewed) const Entitlement(id: 'e2', plan: 'scale', state: 'scheduled')],
);

const _plans = BillingPlans(
  enabled: true,
  currency: 'INR',
  paymentsAvailable: true,
  plans: [
    PlanOffer(
      id: 'scale',
      kind: 'tier',
      name: 'Scale',
      periods: ['month', 'year'],
      priceMonth: 299900,
      priceYear: 2399900,
    ),
  ],
);

Future<(FakeBilling, _Store)> _open(WidgetTester tester, BillingStatus s, {_Store? store}) async {
  final repo = FakeBilling(plansValue: _plans, statusValue: s);
  final st = store ?? _Store();
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        billingRepositoryProvider.overrideWithValue(repo),
        paymentGatewayProvider.overrideWithValue(FakeGateway(const CheckoutCancelled())),
        renewalReminderStoreProvider.overrideWithValue(st),
      ],
      child: MaterialApp(
        home: Consumer(
          builder: (context, ref, _) => Scaffold(
            body: TextButton(
              onPressed: () => maybeRemindRenewal(context, ref, now: _now),
              child: const Text('open'),
            ),
          ),
        ),
      ),
    ),
  );
  await tester.tap(find.text('open'));
  await tester.pumpAndSettle();
  return (repo, st);
}

void main() {
  test('what it says, and when it says nothing', () {
    expect(renewalMessage(_status(const Duration(days: 9)), _now), isNull, reason: 'more than 7 days left');
    expect(
      renewalMessage(_status(const Duration(days: 5)), _now),
      'Your Scale plan ends in 5 days (31 Dec 2026). '
      'Renew now so nothing stops.',
    );
    expect(renewalMessage(_status(const Duration(hours: 20)), _now), contains('ends tomorrow'));
    expect(renewalMessage(_status(const Duration(hours: 12)), _now), contains('ends today'));
    expect(renewalMessage(_status(const Duration(days: 5, hours: 2)), _now), contains('ends in 5 days (31 Dec 2026)'));
    expect(
      renewalMessage(_status(const Duration(days: 5, hours: 15)), DateTime(2026, 12, 26, 23)),
      contains('ends in 6 days (1 Jan 2027)'),
      reason: 'late at night the end falls on the next date, and the number follows the date',
    );
    expect(renewalMessage(_status(const Duration(days: 3), renewed: true), _now), isNull, reason: 'already renewed');
    expect(renewalMessage(_status(const Duration(days: 3), id: 'launch'), _now), isNull, reason: 'once per account');
    expect(renewalMessage(_status(const Duration(days: 3), trial: true), _now), startsWith('Your free months end'));
    expect(renewalMessage(_status(const Duration(days: -1)), _now), isNull, reason: 'already ended');
  });

  testWidgets('7 days before: renew monthly or yearly, or later; shown once a day', (tester) async {
    final (repo, store) = await _open(tester, _status(const Duration(days: 6)));
    expect(find.byKey(const ValueKey('renew-reminder')), findsOneWidget);
    expect(find.text('Renew monthly · ₹2,999'), findsOneWidget);
    expect(find.text('Renew yearly · ₹23,999'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('renew-later')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('renew-reminder')), findsNothing);
    expect(store.day, '2026-12-26');
    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('renew-reminder')), findsNothing, reason: 'once a day');
    expect(repo.createdPlan, isNull);
  });

  testWidgets('renewing yearly starts the payment for the next year', (tester) async {
    final (repo, _) = await _open(tester, _status(const Duration(hours: 12)));
    expect(find.textContaining('ends today'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('renew-year')));
    await tester.pumpAndSettle();
    expect(repo.createdPlan, 'scale::year');
  });

  testWidgets('a new day shows it again', (tester) async {
    final (_, _) = await _open(tester, _status(const Duration(days: 2)), store: _Store()..day = '2026-12-25');
    expect(find.byKey(const ValueKey('renew-reminder')), findsOneWidget);
  });
}
