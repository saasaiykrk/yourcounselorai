// My scripts (owner, 26 Dec 2026): filter chips Today / This week / This month / All, and the date and time on each.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:your_counselor/core/growth/brand_kit.dart';
import 'package:your_counselor/core/growth/scripts.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/growth/script_screens.dart';

GrowthScript _at(String id, DateTime when) =>
    GrowthScript.fromJson({...previewScriptJson(id, 'ANX-001'), 'created_at': when.toUtc().toIso8601String()});

class _Repo extends PreviewGrowthRepository {
  _Repo(this.list);
  final List<GrowthScript> list;

  @override
  Future<List<GrowthScript>> scripts() async => list;
}

void main() {
  group('periods (phone time, the week starts on Monday)', () {
    final now = DateTime(2026, 12, 26, 15, 30); // a Saturday
    test('today, this week, this month, all', () {
      final cases = {
        DateTime(2026, 12, 26, 0, 1): {ScriptPeriod.today, ScriptPeriod.week, ScriptPeriod.month},
        DateTime(2026, 12, 25, 23, 59): {ScriptPeriod.week, ScriptPeriod.month},
        DateTime(2026, 12, 21, 0, 0): {ScriptPeriod.week, ScriptPeriod.month},
        DateTime(2026, 12, 20, 23, 59): {ScriptPeriod.month},
        DateTime(2026, 12, 1, 0, 0): {ScriptPeriod.month},
        DateTime(2026, 11, 30, 23, 59): <ScriptPeriod>{},
      };
      for (final e in cases.entries) {
        for (final p in [ScriptPeriod.today, ScriptPeriod.week, ScriptPeriod.month]) {
          expect(inScriptPeriod(e.key, p, now), e.value.contains(p), reason: '${e.key} in $p');
        }
        expect(inScriptPeriod(e.key, ScriptPeriod.all, now), isTrue);
      }
      expect(inScriptPeriod(null, ScriptPeriod.all, now), isTrue, reason: 'All shows everything');
      expect(inScriptPeriod(null, ScriptPeriod.today, now), isFalse);
    });

    test('date and time', () {
      expect(scriptWhen(DateTime(2026, 12, 26, 15, 5), now: now), '26 Dec, 3:05 pm');
      expect(scriptWhen(DateTime(2026, 12, 26, 0, 40), now: now), '26 Dec, 12:40 am');
      expect(scriptWhen(DateTime(2025, 3, 2, 12, 0), now: now), '2 Mar 2025, 12:00 pm');
      expect(scriptWhen(null), '');
    });

    test('the server time is shown in the phone time zone', () {
      final s = GrowthScript.fromJson({
        ...previewScriptJson('x', 'ANX-001'),
        'created_at': '2026-12-26T09:35:00+00:00',
      });
      expect(s.createdAt!.isUtc, isFalse);
      expect(s.createdAt!.toUtc(), DateTime.utc(2026, 12, 26, 9, 35));
    });
  });

  testWidgets('the chips filter the list; each script shows its date and time', (tester) async {
    tester.view.physicalSize = const Size(430, 1600) * 3;
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day, 0, 5);
    final repo = _Repo([_at('a', today), _at('b', DateTime(now.year - 1, 1, 15, 10))]);
    final router = GoRouter(
      routes: [GoRoute(path: '/', builder: (_, _) => const ScriptsListScreen())],
    );
    await tester.pumpWidget(
      ProviderScope(
        overrides: [growthRepositoryProvider.overrideWithValue(repo)],
        child: MaterialApp.router(routerConfig: router),
      ),
    );
    await tester.pumpAndSettle();

    for (final p in ['today', 'week', 'month', 'all']) {
      expect(find.byKey(ValueKey('scripts-period-$p')), findsOneWidget);
    }
    expect(find.byKey(const ValueKey('script-a')), findsOneWidget, reason: 'All is chosen to start with');
    expect(find.byKey(const ValueKey('script-b')), findsOneWidget);
    expect(find.textContaining(scriptWhen(today.toLocal(), now: now)), findsOneWidget, reason: 'date and time');
    expect(find.textContaining('15 Jan ${now.year - 1}'), findsOneWidget, reason: 'the year when not this year');

    await tester.tap(find.byKey(const ValueKey('scripts-period-today')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('script-a')), findsOneWidget);
    expect(find.byKey(const ValueKey('script-b')), findsNothing);

    await tester.tap(find.byKey(const ValueKey('scripts-period-month')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('script-b')), findsNothing);

    final repo2 = _Repo([_at('b', DateTime(now.year - 1, 1, 15, 10))]);
    await tester.pumpWidget(
      ProviderScope(
        key: UniqueKey(),
        overrides: [growthRepositoryProvider.overrideWithValue(repo2)],
        child: MaterialApp.router(
          routerConfig: GoRouter(
            routes: [GoRoute(path: '/', builder: (_, _) => const ScriptsListScreen())],
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('scripts-period-week')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('scripts-none-in-period')), findsOneWidget, reason: 'says why the list is empty');
  });
}
