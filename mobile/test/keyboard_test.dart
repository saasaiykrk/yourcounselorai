// Owner, 2 Jan 2027: the keyboard closes when you tap outside a text box (it used to stay up until the phone's
// back button), and when you scroll the page.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:your_counselor/core/widgets/layout.dart';
import 'package:your_counselor/main.dart';

Future<void> _pump(WidgetTester tester) async {
  final router = GoRouter(
    routes: [
      GoRoute(
        path: '/',
        builder: (_, _) => Scaffold(
          body: PageBody(
            children: [
              const TextField(key: ValueKey('case'), maxLines: 6),
              const TextField(key: ValueKey('other')),
              for (var i = 0; i < 30; i++) Text('line $i'),
            ],
          ),
        ),
      ),
    ],
  );
  await tester.pumpWidget(ProviderScope(child: YourCounselorApp(router: router)));
  await tester.pumpAndSettle();
}

bool _typing(WidgetTester tester) => tester.testTextInput.isVisible;

void main() {
  testWidgets('a tap outside the text box closes the keyboard', (tester) async {
    await _pump(tester);
    await tester.tap(find.byKey(const ValueKey('case')));
    await tester.pump();
    expect(_typing(tester), isTrue);
    await tester.tapAt(tester.getCenter(find.text('line 3')));
    await tester.pump();
    expect(_typing(tester), isFalse);
  });

  testWidgets('scrolling the page closes the keyboard', (tester) async {
    await _pump(tester);
    await tester.tap(find.byKey(const ValueKey('case')));
    await tester.pump();
    expect(_typing(tester), isTrue);
    await tester.drag(find.text('line 5'), const Offset(0, -200));
    await tester.pump();
    expect(_typing(tester), isFalse);
  });

  testWidgets('a tap on another text box moves the typing there (keyboard stays)', (tester) async {
    await _pump(tester);
    await tester.tap(find.byKey(const ValueKey('case')));
    await tester.pump();
    await tester.tap(find.byKey(const ValueKey('other')));
    await tester.pump();
    expect(_typing(tester), isTrue);
    final other = tester.widget<EditableText>(
      find.descendant(of: find.byKey(const ValueKey('other')), matching: find.byType(EditableText)),
    );
    expect(other.focusNode.hasFocus, isTrue);
  });
}
