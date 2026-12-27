// "Your own topic" (owner, 27 Dec 2026): the 6th card on Today's topics; type any topic, choose Psychology or
// General / trending and a style; news needs the counsellor's facts; the AI's 4 points are edited and confirmed (a
// sensitive topic twice); the script is written from the own topic; styles without a free guide say so.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:your_counselor/core/api/api_exceptions.dart';
import 'package:your_counselor/core/growth/brand_kit.dart';
import 'package:your_counselor/core/growth/scripts.dart';
import 'package:your_counselor/core/growth/topics.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/growth/own_topic_screen.dart';
import 'package:your_counselor/features/growth/script_screens.dart';
import 'package:your_counselor/features/growth/topics_screen.dart';

class _Repo extends PreviewGrowthRepository {
  final asked = <Map<String, String>>[];
  final written = <Map<String, dynamic>>[];
  bool sensitive = false;
  bool dropConnection = false; // the server saves the script, but the reply never reaches the phone

  @override
  Future<Map<String, dynamic>> ownTopicPoints({
    required String title,
    required String kind,
    required String style,
    String facts = '',
    String view = '',
    String language = 'en',
  }) async {
    asked.add({'title': title, 'kind': kind, 'style': style, 'facts': facts, 'view': view});
    final out = await super.ownTopicPoints(title: title, kind: kind, style: style, facts: facts, view: view);
    return {
      ...out,
      'sensitive': sensitive,
      if (sensitive && style == 'relatable') ...{
        'style': 'behind_it',
        'style_note': 'This topic is sensitive, so the funny style is switched off.',
      },
    };
  }

  @override
  Future<GrowthScript> createOwnTopicScript({
    required Map<String, dynamic> ownTopic,
    required String language,
    String? hookFamily,
    String? personalLine,
    int lengthSeconds = 40,
  }) async {
    written.add(ownTopic);
    final s = await super.createOwnTopicScript(ownTopic: ownTopic, language: language);
    if (dropConnection) throw const NetworkProblem(timedOut: true);
    return s;
  }
}

Future<(_Repo, List<Object?>)> _pump(WidgetTester tester, {Widget home = const OwnTopicScreen()}) async {
  tester.view.physicalSize = const Size(430, 2600) * 3;
  tester.view.devicePixelRatio = 3;
  addTearDown(tester.view.reset);
  final repo = _Repo();
  final pushed = <Object?>[];
  final router = GoRouter(
    routes: [
      GoRoute(path: '/', builder: (_, _) => home),
      GoRoute(path: '/growth/own-topic', builder: (_, _) => const OwnTopicScreen()),
      GoRoute(
        path: '/growth/scripts/new',
        builder: (_, state) {
          pushed.add(state.extra);
          return ScriptSetupScreen(topic: state.extra! as GrowthTopic);
        },
      ),
      GoRoute(path: '/growth/scripts/:id', builder: (_, state) => Text('script ${state.pathParameters['id']}')),
    ],
  );
  await tester.pumpWidget(
    ProviderScope(
      overrides: [growthRepositoryProvider.overrideWithValue(repo)],
      child: MaterialApp.router(routerConfig: router),
    ),
  );
  await tester.pumpAndSettle();
  return (repo, pushed);
}

Future<void> _style(WidgetTester tester, String kind, String style) async {
  if (kind == 'general') {
    await tester.tap(find.text('General / trending'));
    await tester.pumpAndSettle();
  }
  await tester.tap(find.byKey(ValueKey('ot-style-$kind')));
  await tester.pumpAndSettle();
  await tester.tap(find.text(style).last);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets("Today's topics shows the 6th card, Your own topic", (tester) async {
    await _pump(tester, home: const TopicsScreen());
    expect(find.byKey(const ValueKey('own-topic-card')), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('own-topic-card')));
    await tester.pumpAndSettle();
    expect(find.byType(OwnTopicScreen), findsOneWidget);
  });

  testWidgets('type a topic, get 4 points, edit one, confirm, then write the script', (tester) async {
    final (repo, pushed) = await _pump(tester);
    await tester.enterText(find.byKey(const ValueKey('ot-title')), 'Gaslighting');
    await _style(tester, 'psychology', 'Practical tips');
    await tester.tap(find.byKey(const ValueKey('ot-suggest')));
    await tester.pumpAndSettle();
    expect(repo.asked.single, {'title': 'Gaslighting', 'kind': 'psychology', 'style': 'tips', 'facts': '', 'view': ''});
    expect(find.byKey(const ValueKey('ot-point-3')), findsOneWidget);
    await tester.enterText(find.byKey(const ValueKey('ot-point-0')), 'How it sounds at home');
    final write = find.byKey(const ValueKey('ot-write'));
    expect(tester.widget<ButtonStyleButton>(write).onPressed, isNull, reason: 'the points must be confirmed first');
    await tester.tap(find.byKey(const ValueKey('ot-check')));
    await tester.pumpAndSettle();
    await tester.tap(write);
    await tester.pumpAndSettle();
    final topic = pushed.single! as GrowthTopic;
    expect(topic.own!['points'], ['How it sounds at home', 'Why it happens', 'What helps', 'One thing to try today']);
    expect((topic.own!['kind'], topic.own!['style']), ('psychology', 'tips'));

    await tester.tap(find.byKey(const ValueKey('script-write')));
    await tester.pumpAndSettle();
    expect(repo.written.single['title'], 'Gaslighting');
    expect(find.textContaining('script preview-'), findsOneWidget);
  });

  testWidgets('the connection drops but the script was written: the app waits for it, no error', (tester) async {
    final (repo, pushed) = await _pump(tester);
    repo.dropConnection = true;
    await tester.enterText(find.byKey(const ValueKey('ot-title')), 'Exam pressure');
    await tester.tap(find.byKey(const ValueKey('ot-suggest')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('ot-check')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('ot-write')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('script-write')));
    await tester.pump();
    await tester.pump();
    expect(find.byKey(const ValueKey('script-waiting')), findsOneWidget);
    await tester.pump(const Duration(seconds: 11));
    await tester.pumpAndSettle();
    expect(find.textContaining('script preview-'), findsOneWidget);
    expect(repo.written, hasLength(1), reason: 'written once, never twice');
  });

  testWidgets("news needs the counsellor's facts; the AI never gets a news story without them", (tester) async {
    final (repo, _) = await _pump(tester);
    await tester.enterText(find.byKey(const ValueKey('ot-title')), 'Budget day');
    await _style(tester, 'general', 'News explained');
    await tester.tap(find.byKey(const ValueKey('ot-suggest')));
    await tester.pumpAndSettle();
    expect(find.textContaining("doesn't know today's news"), findsWidgets);
    expect(repo.asked, isEmpty);
    await tester.enterText(
      find.byKey(const ValueKey('ot-facts')),
      'The Union Budget was presented today in Parliament.',
    );
    await tester.tap(find.byKey(const ValueKey('ot-suggest')));
    await tester.pumpAndSettle();
    expect(repo.asked.single['facts'], 'The Union Budget was presented today in Parliament.');
  });

  testWidgets('a style without a free guide says so', (tester) async {
    await _pump(tester);
    await _style(tester, 'general', 'Trend reaction (no free guide)');
    expect(find.byKey(const ValueKey('ot-no-guide')), findsOneWidget);
  });

  testWidgets('a sensitive topic: never funny, and confirmed twice', (tester) async {
    final (repo, pushed) = await _pump(tester);
    repo.sensitive = true;
    await tester.enterText(find.byKey(const ValueKey('ot-title')), 'Grief during festivals');
    await _style(tester, 'general', 'Funny and relatable (no free guide)');
    await tester.tap(find.byKey(const ValueKey('ot-suggest')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('ot-sensitive')), findsOneWidget);
    expect(find.textContaining('funny style is switched off'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('ot-check')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('ot-write')));
    await tester.pumpAndSettle();
    expect(pushed, isEmpty, reason: 'the second confirmation is needed');
    await tester.tap(find.byKey(const ValueKey('ot-sensitive-ack')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('ot-write')));
    await tester.pumpAndSettle();
    final own = (pushed.single! as GrowthTopic).own!;
    expect((own['style'], own['sensitive'], own['sensitive_ack']), ('behind_it', true, true));
  });

  test('which scripts offer a free guide', () {
    GrowthScript s(Map<String, dynamic> script) =>
        GrowthScript.fromJson({...previewScriptJson('x', 'MINE-000'), 'script': script});
    expect(s({}).guideOffered, isTrue, reason: 'bank topics');
    expect(
      s({
        'own_topic': {'guide': true},
      }).guideOffered,
      isTrue,
    );
    expect(
      s({
        'own_topic': {'guide': false},
      }).guideOffered,
      isFalse,
    );
  });
}
