// The Ethics Guard banner: blocks are shown with their fix and can't be dismissed; warnings can.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/growth/brand_kit.dart';
import 'package:your_counselor/features/growth/guard_banner.dart';

final _result = GuardResult.fromJson({
  'block': true,
  'rules_version': '0.1.0',
  'blocks': [
    {
      'rule': '3.claim',
      'level': 'block',
      'field': 'spoken',
      'message': 'No guarantees or cure claims.',
      'fix': 'Describe what you offer.',
      'match': 'cure',
    },
  ],
  'warnings': [
    {
      'rule': '3.unsourced_stat',
      'level': 'warn',
      'field': 'spoken',
      'message': 'A statistic without a named source.',
      'fix': 'Name the source.',
      'match': '70%',
    },
  ],
});

void main() {
  testWidgets('blocks stay; warnings can be dismissed', (tester) async {
    final dismissed = <String>{};
    await tester.pumpWidget(
      MaterialApp(
        home: StatefulBuilder(
          builder: (context, setState) => Scaffold(
            body: GuardBanner(
              result: _result,
              dismissed: dismissed,
              onDismiss: (w) => setState(() => dismissed.add(w.rule)),
            ),
          ),
        ),
      ),
    );
    expect(_result.blocked, isTrue);
    expect(find.text('No guarantees or cure claims.'), findsOneWidget);
    expect(find.text('"cure" · Describe what you offer.'), findsOneWidget);
    expect(find.byKey(const ValueKey('guard-dismiss-3.claim')), findsNothing, reason: 'blocks cannot be dismissed');
    await tester.tap(find.byKey(const ValueKey('guard-dismiss-3.unsourced_stat')));
    await tester.pump();
    expect(find.text('A statistic without a named source.'), findsNothing);
    expect(find.text('No guarantees or cure claims.'), findsOneWidget);
  });

  testWidgets('nothing shows when the content passed', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(body: GuardBanner(result: GuardResult())),
      ),
    );
    expect(find.byKey(const ValueKey('guard-banner')), findsNothing);
  });
}
