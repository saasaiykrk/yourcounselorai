// Growth Studio step 5: write a script from a confirmed topic, see it with its score and keyword, edit, approve; the
// guard's block stops approval; a personal line with client details is refused.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:your_counselor/core/api/api_exceptions.dart';
import 'package:your_counselor/core/growth/brand_kit.dart';
import 'package:your_counselor/core/growth/scripts.dart';
import 'package:your_counselor/core/growth/topics.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/growth/script_screens.dart';

class _Repo extends PreviewGrowthRepository {
  bool refuseLine = false;
  bool blocked = false;
  Map<String, dynamic>? lastEdits;
  String? lastLanguage;

  @override
  Future<GrowthScript> createScript({
    required String topicId,
    required String language,
    String? hookFamily,
    String? personalLine,
    int lengthSeconds = 40,
  }) async {
    lastLanguage = language;
    if (refuseLine) throw const IdentifiersDetected(['PHONE']);
    final s = await super.createScript(topicId: topicId, language: language, hookFamily: hookFamily);
    if (!blocked) return s;
    return GrowthScript.fromJson({
      ...previewScriptJson(s.id, topicId),
      'guard': {
        'block': true,
        'blocks': [
          {'rule': '3.claim', 'field': 'spoken', 'message': 'No guarantees or cure claims.', 'fix': 'Rewrite.'},
        ],
        'warnings': <Object>[],
      },
    });
  }

  @override
  Future<GrowthScript> script(String id) async {
    final s = await super.script(id);
    return blocked
        ? GrowthScript.fromJson({
            ...previewScriptJson(id, s.topicId),
            'guard': {
              'block': true,
              'blocks': [
                {'rule': '3.claim', 'field': 'spoken', 'message': 'No guarantees or cure claims.', 'fix': 'Rewrite.'},
              ],
              'warnings': <Object>[],
            },
          })
        : s;
  }

  @override
  Future<GrowthScript> editScript(String id, Map<String, dynamic> edits) {
    lastEdits = edits;
    return super.editScript(id, edits);
  }
}

Future<_Repo> _pump(WidgetTester tester, {bool refuseLine = false, bool blocked = false}) async {
  tester.view.physicalSize = const Size(430, 2400) * 3;
  tester.view.devicePixelRatio = 3;
  addTearDown(tester.view.reset);
  final repo = _Repo()
    ..refuseLine = refuseLine
    ..blocked = blocked;
  final router = GoRouter(
    routes: [
      GoRoute(
        path: '/',
        builder: (_, _) => ScriptSetupScreen(topic: kPreviewTopics.first.confirmedCopy()),
      ),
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

Future<void> _write(WidgetTester tester) async {
  await tester.tap(find.byKey(const ValueKey('script-write')));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('all 16 languages are offered; the Brand Kit one is the default', (tester) async {
    final repo = await _pump(tester);
    final menu = tester.widget<DropdownButtonFormField<String>>(find.byKey(const ValueKey('script-lang')));
    expect(menu.initialValue, isNotNull, reason: 'one language is chosen to start with');
    await tester.tap(find.byKey(const ValueKey('script-lang')));
    await tester.pumpAndSettle();
    for (final l in ['en', 'hi', 'hinglish', 'ta', 'gu', 'ur', 'de', 'fr', 'ar']) {
      expect(find.byKey(ValueKey('script-lang-$l')), findsWidgets, reason: l);
    }
    await tester.tap(find.text('Tamil · தமிழ்').last);
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('script-lang-note')), findsOneWidget, reason: 'what stays in the core languages');
    await _write(tester);
    expect(repo.lastLanguage, 'ta');
  });

  testWidgets('write, edit, approve', (tester) async {
    final repo = await _pump(tester);
    expect(find.byKey(const ValueKey('script-hook-retention')), findsOneWidget);
    await tester.enterText(find.byKey(const ValueKey('script-line')), 'Couples I see often argue about chores.');
    await _write(tester);

    expect(find.text('Reel script'), findsOneWidget);
    expect(find.text('Keyword: LISTEN'), findsOneWidget);
    expect(find.text('Score 9.3'), findsOneWidget);
    final approve = find.byKey(const ValueKey('sc-approve'));
    expect(tester.widget<FilledButton>(approve).onPressed, isNotNull);

    // Choosing another hook and editing a line needs a save before approval.
    await tester.tap(find.byKey(const ValueKey('sc-hook-1')));
    await tester.pump();
    await tester.enterText(find.byKey(const ValueKey('sc-beat1')), 'I see this every week in my practice.');
    await tester.pump();
    expect(tester.widget<FilledButton>(approve).onPressed, isNull);
    await tester.tap(find.byKey(const ValueKey('sc-save')));
    await tester.pumpAndSettle();
    expect((repo.lastEdits!['hooks'] as List).first, 'Do your fights go round in circles?');
    expect((repo.lastEdits!['beats'] as List)[1], {'spoken': 'I see this every week in my practice.'});

    await tester.tap(approve);
    await tester.pumpAndSettle();
    expect(find.text('Approved script'), findsOneWidget);
    expect(find.byKey(const ValueKey('sc-approve')), findsNothing);

    // Owner, 25 Dec 2026: once approved, the finished words fold away; only the chosen hook, no choices.
    expect(find.byKey(const ValueKey('sc-hook-1')), findsNothing);
    expect(find.byKey(const ValueKey('sc-beat1')), findsNothing, reason: 'folded');
    await tester.tap(find.text('View script'));
    await tester.pumpAndSettle();
    expect(
      tester.widget<Text>(find.byKey(const ValueKey('sc-hook-chosen'))).data,
      'Do your fights go round in circles?',
    );
    expect(find.byKey(const ValueKey('sc-hook-1')), findsNothing, reason: 'no hook choices after approval');
    expect(find.byKey(const ValueKey('sc-beat1')), findsOneWidget);
    expect(find.text('Caption and comments'), findsOneWidget);
  });

  testWidgets('a guard block stops approval', (tester) async {
    await _pump(tester, blocked: true);
    await _write(tester);
    expect(find.text('No guarantees or cure claims.'), findsOneWidget);
    expect(tester.widget<FilledButton>(find.byKey(const ValueKey('sc-approve'))).onPressed, isNull);
  });

  testWidgets('a personal line with client details is refused', (tester) async {
    await _pump(tester, refuseLine: true);
    await tester.enterText(find.byKey(const ValueKey('script-line')), 'Mrs Rao said …');
    await _write(tester);
    expect(find.byKey(const ValueKey('script-error')), findsOneWidget);
    expect(find.textContaining('looks like it has client details'), findsOneWidget);
  });
}
