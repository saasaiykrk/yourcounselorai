// Growth Studio credits (owner, 26 Dec 2026): one wallet. The card on Growth Studio's home for Scale (4 free credits a
// day, top-ups), BYOK Scale (own key, 2 free a day once connected), Practice and others (packs of 50); a refused
// "Write script" opens the buy sheet and nothing is written.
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

const _fifty = GrowthPackOffer(price: 50000, credits: 50, days: 365, maxQuantity: 10);
const _hundred = GrowthPackOffer(price: 100000, credits: 100, days: 365, quantity: 2, maxQuantity: 10);
const _others = [_fifty, _hundred];
const _topUp = GrowthPackOffer(price: 3900, credits: 4, days: 365, plan: 'reel_pack', maxQuantity: 5);
const _members = [
  _topUp,
  GrowthPackOffer(price: 44900, credits: 50, days: 365),
  GrowthPackOffer(price: 84900, credits: 100, days: 365, quantity: 2, best: true),
];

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

  testWidgets("Scale: today's 4 free credits, top-ups and member packs", (tester) async {
    await _card(
      tester,
      const GrowthCredits(
        pricing: true,
        daily: true,
        member: true,
        dailyTotal: 4,
        dailyLeft: 3,
        credits: 15,
        offers: _members,
      ),
    );
    expect(find.text('Free credits today: 3 of 4 left'), findsOneWidget);
    expect(find.text('Credits you can use now: 15'), findsOneWidget);
    expect(find.text('Buy 4 credits · ₹39'), findsOneWidget);
    expect(find.text('Buy 50 credits · ₹449'), findsOneWidget);
    expect(find.text('Buy 100 credits · ₹849 · best value'), findsOneWidget);
    expect(find.textContaining('Your 4 free credits refresh every morning'), findsOneWidget);
    expect(find.textContaining('3 credits still waiting'), findsOneWidget);
  });

  testWidgets("Scale after today's free credits: low-balance line", (tester) async {
    await _card(
      tester,
      const GrowthCredits(pricing: true, daily: true, dailyUsed: true, dailyTotal: 4, credits: 2, offers: _members),
    );
    expect(find.text('Free credits today: 0 of 4 left'), findsOneWidget);
    expect(find.text('Running low: 2 credits left.'), findsOneWidget);
    expect(find.byKey(const ValueKey('growth-daily-reminder')), findsNothing);
  });

  testWidgets('BYOK Scale: on its own key, its free credits for video edits, can buy', (tester) async {
    await _card(
      tester,
      const GrowthCredits(
        pricing: true,
        ownKey: true,
        ownKeyReady: true,
        ownKeyLeft: 30,
        daily: true,
        dailyTotal: 2,
        dailyLeft: 2,
        credits: 2,
        member: true,
        offers: _members,
      ),
    );
    expect(find.text('Scripts and guides on your own Gemini key: 30 more today, no credits used'), findsOneWidget);
    expect(find.text('Free credits today: 2 of 2 left'), findsOneWidget);
    expect(find.byKey(const ValueKey('growth-buy-reel_pack-1')), findsOneWidget, reason: 'anyone can buy');
    expect(find.byKey(const ValueKey('growth-add-key')), findsNothing);
    expect(const GrowthCredits(pricing: true, ownKey: true, ownKeyReady: true, ownKeyLeft: 30).canWrite, isTrue);
    expect(
      const GrowthCredits(pricing: true, ownKey: true, ownKeyReady: true).canWrite,
      isFalse,
      reason: "today's 30 are used",
    );
    await _card(tester, const GrowthCredits(pricing: true, ownKey: true, ownKeyReady: true));
    expect(find.text("Scripts and guides on your own Gemini key: today's limit reached"), findsOneWidget);
  });

  testWidgets('BYOK Scale without its key: no free credits yet, add the key, can still buy', (tester) async {
    // Owner, 26 Dec 2026: BYOK gets nothing included until its own Gemini key is connected; anyone can buy.
    const c = GrowthCredits(pricing: true, ownKey: true, ownKeyLeft: 30, credits: 5, member: true, offers: _members);
    expect(c.canWrite, isFalse, reason: 'no key: no AI scripts');
    await _card(tester, c);
    expect(find.textContaining('Add your own Gemini key to start'), findsOneWidget);
    expect(find.textContaining('2 free credits a day start once it is connected'), findsOneWidget);
    expect(find.byKey(const ValueKey('growth-add-key')), findsOneWidget);
    expect(find.byKey(const ValueKey('growth-daily')), findsNothing);
    expect(find.byKey(const ValueKey('growth-buy-reel_pack-1')), findsOneWidget);
  });

  testWidgets('small print: what each action uses, under the buy buttons', (tester) async {
    await _card(tester, const GrowthCredits(pricing: true, credits: 2, offers: _others));
    final note = tester.widget<Text>(find.byKey(const ValueKey('growth-how'))).data!;
    for (final part in [
      'AI script: 1 credit. Its free guide PDF: 1 credit.',
      'A remake or a new version of a guide: 1 credit.',
      'Your own script: free to paste and record. "Write these with AI": 1 credit.',
      'AI video edit: 2 credits a minute of your video (a 2:40 video = 6 credits). A failed edit gives every credit '
          'back.',
      'Bought credits last 12 months.',
      'credit prices may be reviewed',
    ]) {
      expect(note, contains(part));
    }
    final buy = tester.getBottomLeft(find.byKey(const ValueKey('growth-buy-growth_pack-2'))).dy;
    expect(tester.getTopLeft(find.byKey(const ValueKey('growth-how'))).dy, greaterThan(buy), reason: 'below Buy');
    expect(tester.widget<Text>(find.byKey(const ValueKey('growth-how'))).style!.fontSize, 11, reason: 'small');
    await _card(tester, const GrowthCredits(pricing: true, ownKey: true, ownKeyReady: true, ownKeyLeft: 30));
    final byok = tester.widget<Text>(find.byKey(const ValueKey('growth-how'))).data!;
    expect(byok, contains('run on your own Gemini key: no credits, up to 30 a day'));
    expect(byok, contains('credit prices may be reviewed'));
    await _card(tester, const GrowthCredits(pricing: true, locked: true, message: 'x'));
    expect(find.byKey(const ValueKey('growth-how')), findsNothing, reason: 'locked: the plans instead');
  });

  test('the server status is read', () {
    final c = GrowthCredits.fromJson({
      'pricing': true, 'daily': true, 'daily_total': 4, 'daily_left': 1, 'credits': 7, 'member': true, //
      'own_key': true, 'own_key_left': 12, 'own_key_ready': true,
      'costs': {'script': 1, 'remake': 1, 'guide': 1, 'post_texts': 1, 'video_per_minute': 2},
      'offers': [
        {'plan': 'reel_pack', 'quantity': 1, 'max_quantity': 5, 'credits': 4, 'price': 3900, 'days': 365},
        {'plan': 'growth_pack', 'quantity': 2, 'credits': 100, 'price': 84900, 'days': 365, 'best': true},
      ],
    });
    expect((c.dailyTotal, c.dailyLeft, c.credits, c.bought, c.member), (4, 1, 7, 6, true));
    expect((c.ownKey, c.ownKeyLeft, c.ownKeyReady), (true, 12, true));
    expect((c.offers.length, c.offer!.topUp, c.offer!.maxQuantity, c.offers.last.best), (2, true, 5, true));
    expect(c.usedNote(1), 'Used 1 credit · 7 left');
  });

  test('a video edit uses 2 credits a minute after a 10-second grace', () {
    for (final (s, n) in [(0, 2), (50, 2), (70, 2), (71, 4), (130, 4), (160, 6), (180, 6), (600, 20)]) {
      expect(videoCredits(s), n, reason: '$s seconds');
    }
  });

  testWidgets('Practice: no free credits, buys packs of 50', (tester) async {
    await _card(tester, const GrowthCredits(pricing: true, credits: 3, offers: _others));
    expect(find.byKey(const ValueKey('growth-daily')), findsNothing);
    expect(find.text('Buy 50 credits · ₹500'), findsOneWidget);
    expect(find.text('Buy 100 credits · ₹1,000'), findsOneWidget);
    expect(find.byKey(const ValueKey('growth-buy-reel_pack-1')), findsNothing, reason: 'top-ups are for members');
  });

  testWidgets('locked: see plans', (tester) async {
    await _card(tester, const GrowthCredits(pricing: true, locked: true, message: 'Growth Studio is part of Scale.'));
    expect(find.byKey(const ValueKey('growth-see-plans')), findsOneWidget);
    expect(find.byKey(const ValueKey('growth-buy-growth_pack-1')), findsNothing);
    expect(find.textContaining('part of Scale'), findsOneWidget);
  });

  testWidgets('no credit left: Write script opens the buy sheet and nothing is written', (tester) async {
    tester.view.physicalSize = const Size(430, 2400) * 3;
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
    final repo = _Repo(
      const GrowthCredits(pricing: true, daily: true, dailyUsed: true, dailyTotal: 4, offers: _members),
      refuse: const PaymentRequired(
        message: 'An AI script needs 1 credit. You have 0. Buy credits to continue.',
        reportType: 'growth',
        plan: 'reel_pack',
        price: 3900,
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
    expect(find.text('Get more credits'), findsOneWidget);
    expect(find.textContaining('needs 1 credit. You have 0.'), findsOneWidget);
    expect(find.byKey(const ValueKey('growth-sheet-buy-reel_pack-1')), findsOneWidget);
    expect(find.text('Buy 100 credits · ₹849 · best value'), findsOneWidget);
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
    expect(find.byKey(const ValueKey('growth-sheet-buy-growth_pack-1')), findsNothing, reason: 'nothing on sale');
  });
}
