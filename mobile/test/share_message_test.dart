// The message box before a video or guide is shared (owner, 26 Dec 2026): filled, changeable, copied for
// Instagram and YouTube (they drop text sent with a file), and closing it shares nothing.
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/features/growth/share_message.dart';

void main() {
  testWidgets('the message is shown, can be changed, and is copied on Share', (tester) async {
    String? copied;
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
      if (call.method == 'Clipboard.setData') copied = (call.arguments as Map)['text'] as String;
      return null;
    });
    addTearDown(() => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, null));
    String? got = 'unset';
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (c) => TextButton(
            onPressed: () async => got = await askShareMessage(c, initial: 'Comment CALM for my guide.', what: 'video'),
            child: const Text('go'),
          ),
        ),
      ),
    );
    await tester.tap(find.text('go'));
    await tester.pumpAndSettle();
    expect(find.text('Message with your video'), findsOneWidget);
    expect(find.text('Comment CALM for my guide.'), findsOneWidget);
    await tester.enterText(find.byKey(const ValueKey('share-message')), 'Thank you for replying. Please find the PDF.');
    await tester.tap(find.byKey(const ValueKey('share-message-go')));
    await tester.pumpAndSettle();
    expect(got, 'Thank you for replying. Please find the PDF.');
    expect(copied, got, reason: 'copied for Instagram and YouTube');

    await tester.tap(find.text('go'));
    await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byKey(const ValueKey('share-message-sheet')))).pop();
    await tester.pumpAndSettle();
    expect(got, isNull, reason: 'closed: nothing is shared');
  });
}
