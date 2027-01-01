// Owner, 1 Jan 2027: the report wait as a journey, the owner's psychology concept cards (name and one sentence,
// never repeated until all have been shown), a quiz, a breathing pause, and "Your report is ready".
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:your_counselor/core/api/api_exceptions.dart';
import 'package:your_counselor/core/content/safety_content.dart';
import 'package:your_counselor/core/widgets/ready_notice.dart';
import 'package:your_counselor/core/widgets/wait_panel.dart';
import 'package:your_counselor/features/consult/consult_controller.dart';

const _three = [Concept('Alpha Effect', 'One.'), Concept('Beta Bias', 'Two.'), Concept('Gamma Gap', 'Three.')];

Widget _host(Widget child, {required ConceptStore store, List<Concept> concepts = _three}) => ProviderScope(
  overrides: [conceptStoreProvider.overrideWithValue(store), conceptsProvider.overrideWith((ref) async => concepts)],
  child: MaterialApp(
    home: Scaffold(body: SingleChildScrollView(child: child)),
  ),
);

String _name(WidgetTester tester) => tester.widget<Text>(find.byKey(const ValueKey('concept-name'))).data!;

void main() {
  group('the concepts file', () {
    final json = File('assets/concepts/concepts.json').readAsStringSync();
    final concepts = parseConcepts(json);

    test('holds the owner\'s concepts: a name and one sentence each, no name twice', () {
      expect(concepts.length, greaterThan(980));
      expect(concepts.map((c) => c.name.toLowerCase()).toSet().length, concepts.length);
      for (final c in concepts) {
        expect(c.line.length, lessThanOrEqualTo(120), reason: c.name);
      }
      final item = (jsonDecode(json) as Map)['items'][0] as List;
      expect(item.length, 2, reason: 'name and one sentence, nothing more');
    });

    test('sentences that claim proof are held back until the owner approves new wording', () {
      final held = ((jsonDecode(json) as Map)['held'] as List).cast<String>();
      expect(held, contains('The Spotlight Effect'));
      final names = concepts.map((c) => c.name).toSet();
      for (final h in held) {
        expect(names, isNot(contains(h)));
      }
      for (final c in concepts) {
        expect(
          c.line,
          isNot(matches(RegExp(r'\b(proves it|research proves|science confirms)\b', caseSensitive: false))),
        );
      }
    });

    test('the mixed order is the same every time and keeps every card', () {
      final a = conceptOrder(concepts).map((c) => c.name).toList();
      final b = conceptOrder(concepts).map((c) => c.name).toList();
      expect(a, b);
      expect(a.toSet(), concepts.map((c) => c.name).toSet());
      expect(a.take(5), isNot(concepts.take(5).map((c) => c.name)), reason: 'mixed, not the file order');
    });
  });

  testWidgets('no card twice until all have been shown, then from the start again', (tester) async {
    final store = MemoryConceptStore();
    final seen = <String>[];
    for (var wait = 0; wait < 2; wait++) {
      await tester.pumpWidget(_host(const ConceptCards(key: ValueKey('w')), store: store));
      await tester.pump();
      await tester.pump();
      seen.add(_name(tester));
      await tester.pumpWidget(const SizedBox()); // the wait ends
    }
    // A third card within the next wait, on "Next".
    await tester.pumpWidget(_host(const ConceptCards(), store: store));
    await tester.pump();
    await tester.pump();
    seen.add(_name(tester));
    expect(seen.toSet().length, 3, reason: 'three waits, three different cards');
    expect(store.value, 0, reason: 'all three shown: the next starts again from the first');
    await tester.tap(find.byKey(const ValueKey('concept-next')));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));
    expect(_name(tester), seen.first);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('cards change by themselves every 25 seconds; every 4th is a quiz', (tester) async {
    final store = MemoryConceptStore();
    await tester.pumpWidget(_host(const ConceptCards(), store: store));
    await tester.pump();
    await tester.pump();
    final first = _name(tester);
    await tester.pump(const Duration(seconds: kCardSeconds));
    await tester.pump(const Duration(milliseconds: 400));
    expect(_name(tester), isNot(first));
    await tester.pump(const Duration(seconds: kCardSeconds));
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pump(const Duration(seconds: kCardSeconds));
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.text('QUICK QUIZ'), findsOneWidget);
    expect(find.text('Which idea is this?'), findsOneWidget);
    final right = _three.firstWhere((c) => find.text('"${c.line}"').evaluate().isNotEmpty);
    await tester.tap(find.byKey(ValueKey('quiz-${right.name}')));
    await tester.pump();
    expect(find.text('Right!'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('the breathing pause runs for a minute, then the cards come back', (tester) async {
    await tester.pumpWidget(_host(const ConceptCards(), store: MemoryConceptStore()));
    await tester.pump();
    await tester.pump();
    await tester.tap(find.byKey(const ValueKey('breathe')));
    await tester.pump();
    expect(find.byKey(const ValueKey('breathing')), findsOneWidget);
    expect(find.text('Breathe in…'), findsOneWidget);
    await tester.pump(const Duration(seconds: 5));
    expect(find.text('Breathe out…'), findsOneWidget);
    await tester.pump(const Duration(seconds: 56));
    expect(find.byKey(const ValueKey('breathing')), findsNothing);
    expect(find.byKey(const ValueKey('concept-name')), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('Growth Studio cards offer "Make a reel on this" with the concept\'s name', (tester) async {
    String? used;
    await tester.pumpWidget(_host(ConceptCards(onUseTopic: (n) => used = n), store: MemoryConceptStore()));
    await tester.pump();
    await tester.pump();
    await tester.tap(find.byKey(const ValueKey('concept-use')));
    expect(used, _name(tester));
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('the journey shows the real step it is on, with the brain resting there', (tester) async {
    await tester.pumpWidget(
      _host(
        const WaitJourney(stops: kReportStops, current: kReportWritingStop),
        store: MemoryConceptStore(),
      ),
    );
    expect(find.text('Step 4 of 6'), findsOneWidget);
    expect(find.text('Writing your report'), findsOneWidget);
    expect(find.byIcon(Icons.psychology_rounded), findsOneWidget);
    expect(find.byIcon(Icons.check_rounded), findsNWidgets(3), reason: 'phone, cleaner and secure send are done');
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('"Use the app while you wait": the reply is offered when it is ready', (tester) async {
    final container = ProviderContainer();
    addTearDown(container.dispose);
    final router = GoRouter(
      routes: [
        GoRoute(
          path: '/',
          builder: (_, _) => const Scaffold(body: Text('home')),
        ),
        GoRoute(
          path: '/reply',
          builder: (_, _) => const Scaffold(body: Text('the reply')),
        ),
      ],
    );
    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp.router(
          routerConfig: router,
          scaffoldMessengerKey: appMessengerKey,
          builder: (context, child) => ReadyNotice(router: router, child: child!),
        ),
      ),
    );
    final consult = container.read(consultControllerProvider.notifier);
    // Without "Use the app while you wait" nothing is shown (the waiting screen opens the reply itself).
    consult.state = const ConsultSending(ConsultMode.auto);
    consult.state = const ConsultFailed(ServerProblem(null));
    await tester.pump();
    expect(find.byKey(const ValueKey('ready-notice')), findsNothing);

    container.read(backgroundWaitProvider.notifier).start(BackgroundWait.consult);
    consult.state = const ConsultSending(ConsultMode.auto);
    await tester.pump();
    consult.state = const ConsultFailed(ServerProblem(null));
    await tester.pumpAndSettle();
    expect(find.text('Your consult could not be finished.'), findsOneWidget);
    expect(container.read(backgroundWaitProvider), isNull, reason: 'told once');
  });
}
