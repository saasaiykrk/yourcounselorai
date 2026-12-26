// Growth Studio credits (P1-14): the card on Growth Studio's home for Scale (free script a day), Practice (buy a
// pack) and Learn (locked); a refused "Write script" opens the buy sheet and nothing is written.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:your_counselor/core/api/api_exceptions.dart';
import 'package:your_counselor/core/growth/brand_kit.dart';
import 'package:your_counselor/core/growth/credits.dart';
import 'package:your_counselor/core/growth/scripts.dart';
import 'package:your_counselor/core/growth/topics.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/growth/growth_credits_card.dart';
import 'package:your_counselor/features/growth/script_screens.dart';

const _pack = GrowthPackOffer(price: 100000, credits: 50, days: 365);

class _Repo extends PreviewGrowthRepository {
  _Repo(this.status, {this.refuse});

  GrowthCredits status;
  final ApiException? refuse;

  @override
  Future<GrowthCredits> credits() async => status;

  @override
  Future<GrowthScript> createScript({
    required String topicId,
    required String language,
    String? hookFamily,
    String? personalLine,
    int lengthSeconds = 40,
  }) async {
    if (refuse != null) throw refuse!;
    return super.createScript(topicId: topicId, language: language, hookFamily: hookFamily);
  }
}

Future<void> _card(WidgetTester tester, GrowthCredits status) async {
  await tester.pumpWidget(
    ProviderScope(
      overrides: [growthRepositoryProvider.overrideWithValue(_Repo(status))],
      child: const MaterialApp(
        home: Scaffold(body: SingleChildScrollView(child: GrowthCreditsCard())),
      ),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('plans off: no card (Growth Studio is free)', (tester) async {
    await _card(tester, const GrowthCredits());
    expect(find.byKey(const ValueKey('growth-credits')), findsNothing);
  });

  testWidgets('Scale: today\'s free script, credits and the pack', (tester) async {
    await _card(tester, const GrowthCredits(pricing: true, daily: true, credits: 12, offer: _pack));
    expect(find.text("Today's free script: ready"), findsOneWidget);
    expect(find.text('Growth credits: 12 left'), findsOneWidget);
    expect(find.text('Buy 50 credits · ₹1,000'), findsOneWidget);
    expect(find.textContaining('Valid 12 months'), findsOneWidget);
  });

  testWidgets('Scale after today\'s free script', (tester) async {
    await _card(tester, const GrowthCredits(pricing: true, daily: true, dailyUsed: true, offer: _pack));
    expect(find.text("Today's free script: used"), findsOneWidget);
    expect(find.text('Growth credits: 0 left'), findsOneWidget);
  });

  testWidgets('Scale daily pack: the extra guide PDF of the day', (tester) async {
    await _card(tester, const GrowthCredits(pricing: true, daily: true, pdfDaily: true, offer: _pack));
    expect(find.textContaining("Today's extra guide PDF: ready"), findsOneWidget);
    await _card(tester, const GrowthCredits(pricing: true, daily: true, pdfDaily: true, pdfDailyUsed: true));
    expect(find.text("Today's extra guide PDF: used"), findsOneWidget);
  });

  testWidgets('BYOK Scale: on its own key, no credits and nothing to buy', (tester) async {
    await _card(
      tester,
      const GrowthCredits(pricing: true, ownKey: true, ownKeyReady: true, ownKeyLeft: 30, offer: _pack),
    );
    expect(find.text('On your own Gemini key: 30 more today, no credits used'), findsOneWidget);
    expect(find.byKey(const ValueKey('growth-left')), findsNothing);
    expect(find.byKey(const ValueKey('growth-buy')), findsNothing);
    expect(find.byKey(const ValueKey('growth-add-key')), findsNothing);
    expect(const GrowthCredits(pricing: true, ownKey: true, ownKeyReady: true, ownKeyLeft: 30).canWrite, isTrue);
    expect(
      const GrowthCredits(pricing: true, ownKey: true, ownKeyReady: true).canWrite,
      isFalse,
      reason: "today's 30 are used",
    );
    await _card(tester, const GrowthCredits(pricing: true, ownKey: true, ownKeyReady: true));
    expect(find.text("On your own Gemini key: today's limit reached"), findsOneWidget);
  });

  testWidgets('BYOK Scale without its key: nothing runs, add the key', (tester) async {
    // Owner, 26 Dec 2026: BYOK gets no AI scripts or guides until its own Gemini key is connected.
    const c = GrowthCredits(pricing: true, ownKey: true, ownKeyLeft: 30, credits: 5, offer: _pack);
    expect(c.canWrite, isFalse, reason: 'no key: not even with credits left');
    await _card(tester, c);
    expect(find.textContaining('Add your own Gemini key to start'), findsOneWidget);
    expect(find.byKey(const ValueKey('growth-add-key')), findsOneWidget);
    expect(find.byKey(const ValueKey('growth-buy')), findsNothing);
    expect(find.textContaining('Nothing runs until your key is added'), findsOneWidget);
  });

  testWidgets('small print: how credits are used, and that prices follow AI token costs', (tester) async {
    await _card(tester, const GrowthCredits(pricing: true, daily: true, pdfDaily: true, credits: 2, offer: _pack));
    final note = tester.widget<Text>(find.byKey(const ValueKey('growth-how'))).data!;
    for (final part in [
      '1 credit = 1 AI script with its free guide PDF, or 1 AI remake. Valid 12 months.',
      'Your own script: free to paste and record',
      '"Write these with AI" (caption, comment, reply): 1 credit',
      "Free guide PDF for your own script, or a new version of a guide: today's extra guide PDF on Scale",
      "AI reel edit (Reel Studio): today's free edit on Scale, else a reel credit",
      'no credits used',
      'credit prices may be reviewed or raised at any time',
    ]) {
      expect(note, contains(part));
    }
    final buy = tester.getBottomLeft(find.byKey(const ValueKey('growth-buy'))).dy;
    expect(tester.getTopLeft(find.byKey(const ValueKey('growth-how'))).dy, greaterThan(buy), reason: 'below Buy');
    expect(tester.widget<Text>(find.byKey(const ValueKey('growth-how'))).style!.fontSize, 11, reason: 'small');
    await _card(tester, const GrowthCredits(pricing: true, ownKey: true, ownKeyReady: true, ownKeyLeft: 30));
    final byok = tester.widget<Text>(find.byKey(const ValueKey('growth-how'))).data!;
    expect(byok, contains('run on your own Gemini key: no credits, up to 30 a day'));
    expect(byok, contains('credit prices may be reviewed or raised'));
    await _card(tester, const GrowthCredits(pricing: true, locked: true, message: 'x'));
    expect(find.byKey(const ValueKey('growth-how')), findsNothing, reason: 'Learn sees the plans instead');
  });

  test('the server status is read', () {
    final c = GrowthCredits.fromJson({
      'pricing': true, 'pdf_daily': true, 'pdf_daily_used': true, 'own_key': true, 'own_key_left': 12, //
      'own_key_ready': true,
    });
    expect((c.pdfDaily, c.pdfDailyUsed, c.ownKey, c.ownKeyLeft, c.ownKeyReady), (true, true, true, 12, true));
  });

  testWidgets('Practice: no free script, can buy', (tester) async {
    await _card(tester, const GrowthCredits(pricing: true, credits: 3, offer: _pack));
    expect(find.byKey(const ValueKey('growth-daily')), findsNothing);
    expect(find.byKey(const ValueKey('growth-buy')), findsOneWidget);
  });

  testWidgets('Learn: locked, see plans', (tester) async {
    await _card(
      tester,
      const GrowthCredits(
        pricing: true,
        locked: true,
        message: 'Growth Studio is part of Scale (a free script every day).',
      ),
    );
    expect(find.byKey(const ValueKey('growth-see-plans')), findsOneWidget);
    expect(find.byKey(const ValueKey('growth-buy')), findsNothing);
    expect(find.textContaining('part of Scale'), findsOneWidget);
  });

  testWidgets('no credit left: Write script opens the buy sheet and nothing is written', (tester) async {
    tester.view.physicalSize = const Size(430, 2400) * 3;
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
    final repo = _Repo(
      const GrowthCredits(pricing: true, daily: true, dailyUsed: true, offer: _pack),
      refuse: const PaymentRequired(
        message: "You've used today's free script. Buy Growth credits to write more.",
        reportType: 'growth',
        plan: 'growth_pack',
        price: 100000,
      ),
    );
    final router = GoRouter(
      routes: [
        GoRoute(
          path: '/',
          builder: (_, _) => ScriptSetupScreen(topic: kPreviewTopics.first.confirmedCopy()),
        ),
        GoRoute(
          path: '/pricing',
          builder: (_, _) => const Scaffold(body: Text('Plans')),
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
    await tester.tap(find.byKey(const ValueKey('script-write')));
    await tester.pumpAndSettle();
    expect(find.text('Get more scripts'), findsOneWidget);
    expect(find.textContaining("You've used today's free script"), findsOneWidget);
    expect(find.byKey(const ValueKey('growth-sheet-buy')), findsOneWidget);
    expect(find.text('Buy 50 credits · ₹1,000'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('growth-sheet-plans')));
    await tester.pumpAndSettle();
    expect(find.text('Plans'), findsOneWidget);
  });

  testWidgets('Learn: Write script explains Growth Studio is in Scale', (tester) async {
    tester.view.physicalSize = const Size(430, 2400) * 3;
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
    final repo = _Repo(
      const GrowthCredits(pricing: true, locked: true),
      refuse: const PlanRequired(
        feature: 'growth',
        message: 'Growth Studio is part of Scale (a free script every day). On Practice you can buy Growth credits.',
      ),
    );
    final router = GoRouter(
      routes: [
        GoRoute(
          path: '/',
          builder: (_, _) => ScriptSetupScreen(topic: kPreviewTopics.first.confirmedCopy()),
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
    await tester.tap(find.byKey(const ValueKey('script-write')));
    await tester.pumpAndSettle();
    expect(find.text('Growth Studio is part of Scale'), findsOneWidget);
    expect(find.byKey(const ValueKey('growth-sheet-buy')), findsNothing, reason: 'Learn cannot buy credits');
  });
}
