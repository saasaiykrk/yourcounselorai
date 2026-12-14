// Growth Studio step 4: Today's 5, search, and confirming a topic (twice for a sensitive one).
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/growth/brand_kit.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/growth/topics_screen.dart';

Future<PreviewGrowthRepository> _pump(WidgetTester tester) async {
  tester.view.physicalSize = const Size(430, 1400) * 3;
  tester.view.devicePixelRatio = 3;
  addTearDown(tester.view.reset);
  final repo = PreviewGrowthRepository();
  await tester.pumpWidget(
    ProviderScope(
      overrides: [growthRepositoryProvider.overrideWithValue(repo)],
      child: const MaterialApp(home: TopicsScreen()),
    ),
  );
  await tester.pumpAndSettle();
  return repo;
}

void main() {
  testWidgets("today's topics show with their labels", (tester) async {
    await _pump(tester);
    expect(find.text("Today's 5"), findsOneWidget);
    expect(find.text('Why your partner stops listening mid-fight'), findsOneWidget);
    expect(find.text('Easy win'), findsOneWidget);
    expect(find.text('Sensitive'), findsOneWidget);
  });

  testWidgets('confirming a topic needs the box ticked', (tester) async {
    final repo = await _pump(tester);
    await tester.tap(find.byKey(const ValueKey('topic-REL-001')));
    await tester.pumpAndSettle();
    expect(find.text('Use a listening checklist'), findsOneWidget);
    final confirm = find.byKey(const ValueKey('topic-confirm'));
    expect(tester.widget<FilledButton>(confirm).onPressed, isNull);
    await tester.tap(find.byKey(const ValueKey('topic-check')));
    await tester.pump();
    await tester.tap(confirm);
    await tester.pumpAndSettle();
    expect((await repo.todaysTopics()).firstWhere((t) => t.id == 'REL-001').confirmed, isTrue);
    expect(find.byKey(const ValueKey('topic-write')), findsOneWidget, reason: 'next: write the script');
  });

  testWidgets('the counsellor can reword the 4 points and go back to the original', (tester) async {
    final repo = _Recording();
    tester.view.physicalSize = const Size(430, 1600) * 3;
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [growthRepositoryProvider.overrideWithValue(repo)],
        child: const MaterialApp(home: TopicsScreen()),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('topic-REL-001')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('topic-edit-points')));
    await tester.pumpAndSettle();
    expect(find.textContaining("You're responsible for the points you write"), findsOneWidget);
    await tester.enterText(find.byKey(const ValueKey('topic-point-0')), 'Say back what you heard');
    await tester.tap(find.byKey(const ValueKey('topic-check')));
    await tester.pump();
    await tester.tap(find.byKey(const ValueKey('topic-confirm')));
    await tester.pumpAndSettle();
    expect(repo.sent!.first, 'Say back what you heard');
    expect(find.text('Say back what you heard'), findsOneWidget);
    expect(find.text('Your own wording of the points.'), findsOneWidget);
    expect(find.byKey(const ValueKey('topic-write')), findsOneWidget);

    // Back to the original points.
    await tester.tap(find.byKey(const ValueKey('topic-edit-points')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('topic-points-original')));
    await tester.pump();
    await tester.tap(find.byKey(const ValueKey('topic-check')));
    await tester.pump();
    await tester.tap(find.byKey(const ValueKey('topic-confirm')));
    await tester.pumpAndSettle();
    expect(find.text('Your own wording of the points.'), findsNothing);
  });

  testWidgets('a sensitive topic needs the second confirmation', (tester) async {
    await _pump(tester);
    await tester.tap(find.byKey(const ValueKey('topic-CNS-120')));
    await tester.pumpAndSettle();
    expect(find.textContaining('Sensitive topic'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('topic-check')));
    await tester.pump();
    final confirm = find.byKey(const ValueKey('topic-confirm'));
    expect(tester.widget<FilledButton>(confirm).onPressed, isNull, reason: 'crisis-line acknowledgement missing');
    await tester.tap(find.byKey(const ValueKey('topic-sensitive-ack')));
    await tester.pump();
    expect(tester.widget<FilledButton>(confirm).onPressed, isNotNull);
  });

  testWidgets('search', (tester) async {
    await _pump(tester);
    await tester.enterText(find.byKey(const ValueKey('topic-search')), 'pause');
    await tester.testTextInput.receiveAction(TextInputAction.search);
    await tester.pumpAndSettle();
    expect(find.text('1 topics'), findsOneWidget);
    expect(find.text('The 3-second pause that saves arguments'), findsOneWidget);
  });
}

class _Recording extends PreviewGrowthRepository {
  List<String>? sent;

  @override
  Future<List<String>?> confirmTopic(String id, {bool sensitiveAck = false, List<String>? points}) {
    sent = points;
    return super.confirmTopic(id, sensitiveAck: sensitiveAck, points: points);
  }
}
