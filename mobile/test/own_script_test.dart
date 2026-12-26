// Growth Studio → Paste my own script (owner, 24 December 2026): paste, let AI write the post text (optional),
// save, see it as written with the Ethics Guard's tips (never blocking), edit the draft, approve; client details
// are refused.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:your_counselor/core/api/api_exceptions.dart';
import 'package:your_counselor/core/growth/brand_kit.dart';
import 'package:your_counselor/core/growth/credits.dart';
import 'package:your_counselor/core/growth/scripts.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/growth/own_script_screen.dart';
import 'package:your_counselor/features/growth/script_screens.dart';

class _Repo extends PreviewGrowthRepository {
  bool refuse = false;
  GrowthCredits status = const GrowthCredits();

  @override
  Future<GrowthCredits> credits() async => status;

  int suggested = 0;
  Map<String, String>? saved;

  @override
  Future<GrowthScript> saveOwnScript({
    String? id,
    required String title,
    required String text,
    String caption = '',
    String keyword = '',
    String pinnedComment = '',
    String dmReply = '',
  }) async {
    if (refuse) throw const IdentifiersDetected(['PHONE']);
    saved = {'id': id ?? '', 'title': title, 'text': text, 'keyword': keyword, 'caption': caption};
    final s = await super.saveOwnScript(
      id: id,
      title: title,
      text: text,
      caption: caption,
      keyword: keyword,
      pinnedComment: pinnedComment,
      dmReply: dmReply,
    );
    // The server's Ethics Guard only warns on the counsellor's own words.
    return GrowthScript.fromJson({
      'id': s.id,
      'topic_id': 'OWN-000',
      'status': s.status,
      'own': true,
      'hook_family': 'own',
      'language': 'en',
      'keyword': s.keyword,
      'script': s.script,
      'estimated_seconds': s.estimatedSeconds,
      'guard': {
        'block': false,
        'blocks': <Object>[],
        'warnings': [
          {'rule': '3.claim', 'field': 'spoken', 'message': 'This sounds like a guarantee.', 'fix': 'Soften it.'},
        ],
      },
    });
  }

  @override
  Future<GrowthScript> script(String id) async {
    final s = await super.script(id);
    if (!s.own || s.approved) return s;
    return GrowthScript.fromJson({
      'id': s.id,
      'topic_id': 'OWN-000',
      'status': s.status,
      'own': true,
      'hook_family': 'own',
      'language': 'en',
      'keyword': s.keyword,
      'script': s.script,
      'estimated_seconds': s.estimatedSeconds,
      'guard': {
        'block': false,
        'blocks': <Object>[],
        'warnings': [
          {'rule': '3.claim', 'field': 'spoken', 'message': 'This sounds like a guarantee.', 'fix': 'Soften it.'},
        ],
      },
    });
  }

  @override
  Future<OwnPostSuggestion> suggestOwnPost({required String title, required String text}) {
    suggested++;
    return super.suggestOwnPost(title: title, text: text);
  }
}

Future<_Repo> _pump(WidgetTester tester, {bool refuse = false}) async {
  tester.view.physicalSize = const Size(430, 2600) * 3;
  tester.view.devicePixelRatio = 3;
  addTearDown(tester.view.reset);
  final repo = _Repo()..refuse = refuse;
  final router = GoRouter(
    routes: [
      GoRoute(path: '/', builder: (_, _) => const OwnScriptScreen()),
      GoRoute(
        path: '/growth/scripts/:id',
        builder: (_, s) => ScriptScreen(id: s.pathParameters['id']!),
      ),
    ],
  );
  await tester.pumpWidget(
    ProviderScope(
      overrides: [growthRepositoryProvider.overrideWithValue(repo)],
      child: MaterialApp.router(routerConfig: router),
    ),
  );
  await tester.pumpAndSettle();
  return repo;
}

Future<void> _tap(WidgetTester tester, String key) async {
  final f = find.byKey(ValueKey(key));
  await tester.ensureVisible(f);
  await tester.tap(f);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('paste, AI post text, save, see it as written, tips only, approve', (tester) async {
    final repo = await _pump(tester);
    await _tap(tester, 'own-save');
    expect(find.text('Give your script a title.'), findsOneWidget, reason: 'nothing is sent without the basics');
    expect(repo.saved, isNull);

    await tester.enterText(find.byKey(const ValueKey('own-title')), 'Sleep before exams');
    await tester.enterText(
      find.byKey(const ValueKey('own-text')),
      'Exams are close and sleep feels optional.\n\nIt is not: sleep is when memory sets.',
    );
    expect(find.byKey(const ValueKey('own-ai')), findsNothing, reason: 'post texts wait under one closed section');
    await tester.pump();
    expect(find.byKey(const ValueKey('own-estimate')), findsOneWidget, reason: 'owner: an estimate, never a limit');
    expect(tester.widget<Text>(find.byKey(const ValueKey('own-estimate'))).data, startsWith('About 0:0'));
    await tester.ensureVisible(find.text('Add caption and comment reply (optional)'));
    await tester.tap(find.text('Add caption and comment reply (optional)'));
    await tester.pumpAndSettle();
    await _tap(tester, 'own-ai');
    expect(repo.suggested, 1);
    expect(find.text('CALM'), findsOneWidget, reason: 'the AI keyword is filled in, still editable');

    await _tap(tester, 'own-save');
    expect(repo.saved!['keyword'], 'CALM');
    expect(find.text('My own script'), findsWidgets);
    expect(find.text('Keyword: CALM'), findsOneWidget);
    expect(find.text('Exams are close and sleep feels optional.'), findsOneWidget, reason: 'each paragraph shown');
    expect(find.text('It is not: sleep is when memory sets.'), findsOneWidget);
    expect(find.byKey(const ValueKey('sc-hook-0')), findsNothing, reason: 'no AI hooks');
    expect(find.byKey(const ValueKey('rw-pdf')), findsNothing, reason: 'no free guide');
    expect(find.text('This sounds like a guarantee.'), findsOneWidget, reason: 'the guard shows a tip');
    final approve = find.byKey(const ValueKey('sc-approve'));
    expect(tester.widget<FilledButton>(approve).onPressed, isNotNull, reason: 'a tip never blocks');
    await _tap(tester, 'sc-approve');
    expect(find.text('Approved script'), findsOneWidget);
  });

  testWidgets('a draft is changed with Edit my script; no keyword is fine', (tester) async {
    final repo = await _pump(tester);
    await tester.enterText(find.byKey(const ValueKey('own-title')), 'Breathing');
    await tester.enterText(find.byKey(const ValueKey('own-text')), 'Breathe in for four.');
    await _tap(tester, 'own-save');
    expect(find.textContaining('Keyword:'), findsNothing);
    await _tap(tester, 'own-edit');
    expect(find.text('Edit my script'), findsWidgets);
    await tester.enterText(find.byKey(const ValueKey('own-text')), 'Breathe in for four, out for six.');
    await _tap(tester, 'own-save');
    expect(repo.saved!['id'], isNotEmpty, reason: 'the same draft is changed');
    expect(find.text('Breathe in for four, out for six.'), findsOneWidget);
  });

  testWidgets('no Scale, BYOK or credits: pasting is closed and explains why', (tester) async {
    final repo = await _pump(tester);
    repo.status = const GrowthCredits(pricing: true, own: false);
    await tester.enterText(find.byKey(const ValueKey('own-title')), 'Breathing');
    await tester.enterText(find.byKey(const ValueKey('own-text')), 'Breathe in for four.');
    await _tap(tester, 'own-save');
    expect(repo.saved, isNull);
    expect(find.text('In Scale, or with credits'), findsOneWidget);
  });

  testWidgets('client details are refused with a clear message', (tester) async {
    await _pump(tester, refuse: true);
    await tester.enterText(find.byKey(const ValueKey('own-title')), 'A story');
    await tester.enterText(find.byKey(const ValueKey('own-text')), 'Kavita (98123 45678) told me…');
    await _tap(tester, 'own-save');
    expect(find.textContaining('client details'), findsOneWidget);
  });
}
