// Credit history: what was used shows as minus, what came in (bought, given back) as plus.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/api/billing_models.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/billing/billing_history_screen.dart';

import 'billing_test.dart' show FakeBilling;

class _Ledger extends FakeBilling {
  @override
  Future<List<LedgerEntry>> ledger() async => const [
    LedgerEntry(kind: 'consume', amount: 4, reportType: 'growth', reason: 'AI video edit'),
    LedgerEntry(kind: 'reserve', amount: 4, reportType: 'growth', reason: 'AI video edit'),
    LedgerEntry(kind: 'release', amount: 2, reportType: 'growth', reason: 'reel not delivered'),
    LedgerEntry(kind: 'grant', amount: 50, reportType: 'growth'),
    LedgerEntry(kind: 'expire', amount: -3, reportType: 'growth'),
    LedgerEntry(kind: 'adjust', amount: -5, reportType: 'growth', reason: 'admin'),
  ];
}

void main() {
  testWidgets('used credits are minus; bought and given back are plus', (tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [billingRepositoryProvider.overrideWithValue(_Ledger())],
        child: const MaterialApp(home: BillingHistoryScreen()),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Credits'));
    await tester.pumpAndSettle();
    final shown = tester.widgetList<ListTile>(find.byType(ListTile)).map((t) => (t.trailing as Text).data).toList();
    expect(shown, ['-4', '+2', '+50', '-3', '-5'], reason: 'the held row is not shown');
  });
}
