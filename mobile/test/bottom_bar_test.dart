// Owner, 1 Jan 2027: bottom sheets sit above the phone's own bottom bar (back / home / recent apps), so
// "Send securely" is never half hidden.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/features/consult/check_sheet.dart';

void main() {
  testWidgets('"Send securely" sits fully above a 48-pixel navigation bar', (tester) async {
    tester.view.physicalSize = const Size(390, 800) * 3;
    tester.view.devicePixelRatio = 3;
    tester.view.padding = const FakeViewPadding(top: 24 * 3, bottom: 48 * 3);
    tester.view.viewPadding = const FakeViewPadding(top: 24 * 3, bottom: 48 * 3);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(
          home: Builder(
            builder: (context) => Scaffold(
              body: TextButton(
                onPressed: () => showCheckSheet(context, text: 'Client reports low mood for two months.'),
                child: const Text('open'),
              ),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();
    final button = find.ancestor(of: find.text('Tick the box to send'), matching: find.byType(FilledButton));
    expect(button, findsOneWidget);
    expect(tester.getRect(button).bottom, lessThanOrEqualTo(800 - 48));
  });
}
