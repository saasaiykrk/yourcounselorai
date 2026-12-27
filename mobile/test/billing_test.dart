// Plans, payments and the clinician's own key in the app:
// - errors from the server (402 no credit or not in the plan, 424 own key failed) reach the right screen;
// - a purchase is "done" only when the SERVER says the order is paid — never on the checkout's word;
// - plans, prices and what each includes come from the server, not from the app;
// - the own key is sent once, never shown again, and a failure never switches to the platform key.
import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/api/api_client.dart';
import 'package:your_counselor/core/api/api_exceptions.dart';
import 'package:your_counselor/core/api/api_models.dart';
import 'package:your_counselor/core/api/billing_models.dart';
import 'package:your_counselor/core/billing/billing_repository.dart';
import 'package:your_counselor/core/billing/payment_gateway.dart';
import 'package:your_counselor/core/billing/purchase.dart';
import 'package:your_counselor/core/growth/credits.dart';
import 'package:your_counselor/core/growth/reel_studio.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/core/repositories.dart';
import 'package:your_counselor/features/billing/own_key_screen.dart';
import 'package:your_counselor/features/consult/consult_controller.dart';
import 'package:your_counselor/main.dart';
import 'package:your_counselor/router.dart';

BillingOrder anOrder(String status, {String? reason, String? refund}) =>
    BillingOrder(id: 'o1', plan: 'scale', status: status, amount: 1999900, failureReason: reason, refundStatus: refund);

const checkout = CheckoutDetails(
  key: 'rzp_test_x',
  orderId: 'order_1',
  amount: 199900,
  currency: 'INR',
  name: 'YourCounselor',
  description: 'Monthly',
);

const paid = CheckoutCompleted(orderId: 'order_1', paymentId: 'pay_1', signature: 'sig');

class FakeGateway implements PaymentGateway {
  FakeGateway(this.result, {this.supported = true});

  final CheckoutResult result;
  @override
  final bool supported;
  int opened = 0;

  @override
  Future<CheckoutResult> open(CheckoutDetails details) async {
    opened++;
    return result;
  }
}

class FakeBilling implements BillingRepository {
  FakeBilling({
    this.start = const OrderStart(BillingOrder(id: 'o1', plan: 'scale', status: 'created', amount: 1999900), checkout),
    this.verifyResult,
    this.verifyError,
    List<BillingOrder>? polls,
    this.plansValue,
    this.statusValue = const BillingStatus(enabled: true),
  }) : polls = polls ?? [];

  OrderStart start;
  BillingOrder? verifyResult;
  ApiException? verifyError;
  List<BillingOrder> polls;
  BillingPlans? plansValue;
  BillingStatus statusValue;
  final cancelled = <String>[];
  final savedKeys = <String>[];
  String? createdPlan;
  int createdQuantity = 0;

  @override
  Future<OrderStart> createOrder({
    required String plan,
    String? reportType,
    String? item,
    String? period,
    int quantity = 1,
  }) async {
    createdQuantity = quantity;
    createdPlan = '$plan:${reportType ?? ''}${item == null ? '' : ':$item'}${period == null ? '' : ':$period'}';
    return start;
  }

  @override
  Future<BillingOrder> verify(String orderId, CheckoutCompleted payment) async {
    if (verifyError != null) throw verifyError!;
    return verifyResult!;
  }

  @override
  Future<BillingOrder> order(String orderId) async => polls.isEmpty ? anOrder('pending') : polls.removeAt(0);

  @override
  Future<void> cancelOrder(String orderId) async => cancelled.add(orderId);

  @override
  Future<BillingPlans> plans() async => plansValue!;

  @override
  Future<BillingStatus> status() async => statusValue;

  @override
  Future<List<BillingOrder>> orders() async => const [];

  @override
  Future<List<LedgerEntry>> ledger() async => const [];

  @override
  Future<OwnKeyCheck> saveOwnKey(String apiKey) async {
    savedKeys.add(apiKey);
    statusValue = const BillingStatus(
      enabled: true,
      ownKey: OwnKeyStatus(available: true, included: true, connected: true, status: 'valid', last4: 'AbCd'),
    );
    return const OwnKeyCheck(connected: true, status: 'valid', last4: 'AbCd');
  }

  @override
  Future<OwnKeyCheck> checkOwnKey() async => const OwnKeyCheck(connected: true, status: 'valid', last4: 'AbCd');

  @override
  Future<void> removeOwnKey() async {}
}

class Verified implements ProfileRepository {
  @override
  Future<Me> me() async => const Me(verificationStatus: 'verified', level: 'L2', role: 'psychologist', pricing: true);

  @override
  Future<void> submit(ProfileSubmission profile) async {}

  @override
  Future<ProfileEditResult> edit(ProfileEdit profile) async =>
      const ProfileEditResult(verificationStatus: 'verified', reverify: false);
}

PurchaseFlow flow(FakeBilling repo, PaymentGateway gw) =>
    PurchaseFlow(repo, gw, pollEvery: Duration.zero, pollTimes: 3);

Widget app(FakeBilling repo, String at, {List overrides = const []}) => ProviderScope(
  overrides: [
    profileRepositoryProvider.overrideWithValue(Verified()),
    billingRepositoryProvider.overrideWithValue(repo),
    paymentGatewayProvider.overrideWithValue(FakeGateway(const CheckoutCancelled())),
    ...overrides,
  ],
  child: YourCounselorApp(router: buildRouter(initialLocation: at)),
);

void main() {
  group('server errors', () {
    test('402 → PaymentRequired with the server price', () {
      final e = mapStatus(402, {
        'detail': {
          'error': 'payment_required',
          'report_type': 'guided',
          'price': 19900,
          'currency': 'INR',
          'message': 'No credits.',
        },
      });
      expect(
        e,
        isA<PaymentRequired>().having((p) => p.price, 'price', 19900).having((p) => p.reportType, 'type', 'guided'),
      );
    });

    test('402 plan_required → PlanRequired, naming what the plan lacks', () {
      final e = mapStatus(402, {
        'detail': {
          'error': 'plan_required',
          'feature': 'guided',
          'message': 'AI-Guided Case Taking is in BYOK Scale and Scale.',
          'plan': 'per_report',
          'price': 19900,
        },
      });
      expect(
        e,
        isA<PlanRequired>().having((p) => p.feature, 'feature', 'guided').having((p) => p.price, 'price', 19900),
      );
    });

    test('424 → OwnKeyFailed, not a generic error', () {
      final e = mapStatus(424, {
        'detail': {
          'error': 'byok_failed',
          'code': 'invalid_key',
          'message': 'Anthropic did not accept this API key.',
          'retry': false,
        },
      });
      expect(e, isA<OwnKeyFailed>().having((k) => k.code, 'code', 'invalid_key'));
    });

    test('a refusal with a message keeps the message; identifiers stay identifiers', () {
      expect(
        mapStatus(409, {
          'detail': {'error': 'not_purchasable', 'message': 'This plan is not on sale.'},
        }),
        isA<BillingRefused>().having((b) => b.message, 'message', 'This plan is not on sale.'),
      );
      expect(
        mapStatus(422, {
          'detail': {
            'error': 'identifiers_detected',
            'types': ['PHONE'],
          },
        }),
        isA<IdentifiersDetected>(),
      );
      expect(mapStatus(409, {'detail': 'busy'}), isA<Conflict>());
    });

    test('no credit or a failed own key opens the explanation screen', () {
      expect(routeForOutcome(const ConsultFailed(PaymentRequired(message: 'x'))).$1, '/no-credit');
      expect(routeForOutcome(const ConsultFailed(OwnKeyFailed(code: 'invalid_key', message: 'x'))).$1, '/no-credit');
    });
  });

  test('money is shown in rupees with Indian grouping', () {
    expect(formatMoney(199900), '₹1,999');
    expect(formatMoney(10000000), '₹1,00,000');
    expect(formatMoney(19950), '₹199.50');
    expect(formatMoney(0), '₹0');
    expect(formatMoney(1199, 'USD'), r'$11.99', reason: 'outside India');
    expect(formatMoney(119900, 'USD'), r'$1,199');
    expect(formatMoney(99, 'USD'), r'$0.99');
  });

  test('a consult request carries its retry id and the own-key choice', () {
    const r = ConsultRequest(text: 't', mode: 'B', redactionCounts: {}, requestId: 'abc12345', useOwnKey: true);
    expect(r.toJson(), containsPair('request_id', 'abc12345'));
    expect(r.toJson(), containsPair('use_own_key', true));
    expect(
      const ConsultRequest(text: 't', mode: 'B', redactionCounts: {}).toJson().containsKey('use_own_key'),
      isFalse,
    );
  });

  group('purchase', () {
    test('done only when the server confirms the payment', () async {
      final repo = FakeBilling(verifyResult: anOrder('paid'));
      final out = await flow(repo, FakeGateway(paid)).buy(plan: 'scale', period: 'year');
      expect(out, isA<PurchaseDone>());
      expect(repo.createdPlan, 'scale::year');
    });

    test('a payment refunded at once (a card from outside India) is not shown as done', () async {
      const why =
          'Refunded in full: ₹ prices are for Indian cards only. With a card from outside India, use your own mobile '
          'number to get dollar prices.';
      final repo = FakeBilling(
        verifyResult: anOrder('paid', reason: why, refund: 'refunded'),
      );
      final out = await flow(repo, FakeGateway(paid)).buy(plan: 'scale', period: 'year');
      expect(out, isA<PurchaseFailed>().having((f) => f.message, 'message', why));
    });

    test('the checkout saying "success" is not enough: a refused signature is a failure', () async {
      final repo = FakeBilling(
        verifyError: const BillingRefused(code: 'invalid_signature', message: 'This payment could not be verified.'),
      );
      final out = await flow(repo, FakeGateway(paid)).buy(plan: 'scale', period: 'year');
      expect(out, isA<PurchaseFailed>().having((f) => f.message, 'message', 'This payment could not be verified.'));
    });

    test('a payment still confirming is polled, then shown as pending — never as paid', () async {
      final later = FakeBilling(verifyResult: anOrder('pending'), polls: [anOrder('pending'), anOrder('paid')]);
      expect(await flow(later, FakeGateway(paid)).buy(plan: 'scale', period: 'year'), isA<PurchaseDone>());
      final slow = FakeBilling(verifyResult: anOrder('pending'));
      expect(await flow(slow, FakeGateway(paid)).buy(plan: 'scale', period: 'year'), isA<PurchasePending>());
      final failed = FakeBilling(verifyResult: anOrder('failed', reason: 'card declined'));
      expect(await flow(failed, FakeGateway(paid)).buy(plan: 'scale', period: 'year'), isA<PurchaseFailed>());
    });

    test('server unreachable after checkout → pending (the server still hears from Razorpay)', () async {
      final repo = FakeBilling(verifyError: const NetworkProblem());
      expect(await flow(repo, FakeGateway(paid)).buy(plan: 'scale', period: 'year'), isA<PurchasePending>());
    });

    test('closing the checkout cancels the order', () async {
      final repo = FakeBilling();
      expect(
        await flow(repo, FakeGateway(const CheckoutCancelled())).buy(plan: 'scale', period: 'year'),
        isA<PurchaseCancelled>(),
      );
      expect(repo.cancelled, ['o1']);
    });

    test('where payments cannot run, nothing is opened and the order is cancelled', () async {
      final repo = FakeBilling();
      final gw = FakeGateway(paid, supported: false);
      expect(await flow(repo, gw).buy(plan: 'scale', period: 'year'), isA<PurchaseFailed>());
      expect(gw.opened, 0);
      expect(repo.cancelled, ['o1']);
    });

    test('a free plan granted by the server opens no checkout', () async {
      final repo = FakeBilling(
        start: const OrderStart(BillingOrder(id: 'o2', plan: 'learn', status: 'paid', amount: 0), null),
      );
      final gw = FakeGateway(paid);
      expect(await flow(repo, gw).buy(plan: 'scale', period: 'year'), isA<PurchaseDone>());
      expect(gw.opened, 0);
    });
  });

  group('screens', () {
    final plans = BillingPlans(
      enabled: true,
      paymentsAvailable: true,
      plans: [
        const PlanOffer(
          id: 'per_report',
          kind: 'per_report',
          name: 'Pay per report',
          prices: {'guided': 24900, 'direct': 9900},
        ),
        const PlanOffer(
          id: 'learn',
          kind: 'tier',
          name: 'Learn',
          badge: 'Launch offer',
          periods: ['month', 'year'],
          priceMonth: 59900,
          priceYear: 499900,
          trialDays: 90,
          table: {'library': 'Included', 'pdf': null, 'guided': null},
        ),
        const PlanOffer(
          id: 'scale',
          kind: 'tier',
          name: 'Scale',
          badge: 'Launch offer',
          periods: ['month', 'year'],
          priceMonth: 299900,
          priceYear: 1999900,
          wasYear: 2999900,
          guidedPerMonth: 10,
          extraPrice: 12900,
          table: {'library': 'Included', 'pdf': 'Included', 'guided': '10 per month · extra ₹129 each'},
        ),
      ],
      rows: const [
        PlanRow('library', 'Full practice library'),
        PlanRow('pdf', 'PDF downloads with your name'),
        PlanRow('guided', 'AI-Guided Case Taking'),
      ],
    );

    testWidgets('plans, prices and what each includes come from the server', (tester) async {
      final repo = FakeBilling(plansValue: plans, statusValue: const BillingStatus(enabled: true));
      tester.view.physicalSize = const Size(800, 2400); // a tall screen: every plan card is built
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      await tester.pumpWidget(app(repo, '/pricing'));
      await tester.pumpAndSettle();
      expect(find.text('Scale'), findsOneWidget);
      expect(find.text('Launch offer'), findsNWidgets(2));
      expect(find.byKey(const ValueKey('indian-cards-note')), findsOneWidget, reason: '₹ prices: Indian cards only');
      expect(find.textContaining('₹19,999'), findsWidgets);
      expect(find.textContaining('₹29,999'), findsOneWidget, reason: 'the old price, struck through');
      expect(find.textContaining('or ₹2,999/month'), findsOneWidget);
      expect(find.textContaining('for 3 months, then ₹599/month or ₹4,999/year'), findsOneWidget);
      expect(find.textContaining('10 per month · extra ₹129 each'), findsOneWidget);
      expect(find.textContaining('Not included'), findsNWidgets(2), reason: "Learn's PDF and AI-Guided rows");
      expect(find.text('Monthly · 30 reports'), findsNothing, reason: 'a plan the server does not list is not shown');
      expect(
        find.byKey(const ValueKey('period')),
        findsNothing,
        reason: 'owner, 27 Dec 2026: no Monthly/Yearly switch',
      );
      final choose = find.byKey(const ValueKey('choose-scale'));
      await tester.ensureVisible(choose);
      await tester.pumpAndSettle();
      await tester.tap(choose);
      await tester.pumpAndSettle();
      // "Monthly or yearly?": yearly first, with what it saves against 12 monthly payments.
      expect(find.text('Monthly or yearly?'), findsOneWidget);
      expect(find.text('Pay ₹19,999'), findsOneWidget);
      expect(find.text('Best value'), findsOneWidget);
      expect(find.textContaining('You save ₹15,989'), findsOneWidget);
      expect(find.text('₹1,667 a month, paid once a year'), findsOneWidget, reason: 'whole rupees');
      expect(repo.createdPlan, isNull, reason: 'nothing bought until Pay');
      await tester.tap(find.byKey(const ValueKey('period-month')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Pay ₹2,999'));
      await tester.pumpAndSettle();
      expect(repo.createdPlan, 'scale::month', reason: 'the period chosen is the one bought');
      await tester.ensureVisible(find.text('AI-Guided report · ₹249'));
      expect(find.text('AI-Guided report · ₹249'), findsOneWidget);
    });

    testWidgets('monthly Scale shows what the month gives; yearly shows the yearly table', (tester) async {
      // Owner, 26 Dec 2026: by the month Scale adds 1 AI reel edit a day; BYOK Scale gets 2 reports a month.
      final monthly = BillingPlans(
        enabled: true,
        paymentsAvailable: true,
        plans: [
          const PlanOffer(
            id: 'scale',
            kind: 'tier',
            name: 'Scale',
            periods: ['month', 'year'],
            priceMonth: 299900,
            priceYear: 1999900,
            table: {'growth': '1 free script a day · 50 for ₹1,000'},
            monthTable: {'growth': '1 free script and 1 AI reel edit a day · 50 for ₹1,000'},
          ),
        ],
        rows: const [PlanRow('growth', 'Growth Studio')],
      );
      final repo = FakeBilling(plansValue: monthly, statusValue: const BillingStatus(enabled: true));
      await tester.pumpWidget(app(repo, '/pricing'));
      await tester.pumpAndSettle();
      expect(find.textContaining('1 free script a day · 50 for ₹1,000'), findsOneWidget, reason: 'yearly first');
      await tester.tap(find.byKey(const ValueKey('choose-scale')));
      await tester.pumpAndSettle();
      // The choice says what each period gives where they differ.
      expect(find.text('1 free script and 1 AI reel edit a day · 50 for ₹1,000'), findsOneWidget);
      expect(find.text('Save ₹15,989 a year with yearly'), findsOneWidget);
    });

    testWidgets('Growth Studio credits: top-ups of 4 typed up to 5, and packs, bought in one payment', (tester) async {
      final repo = FakeBilling(plansValue: plans, statusValue: const BillingStatus(enabled: true));
      await tester.pumpWidget(
        app(
          repo,
          '/pricing',
          overrides: [
            reelCreditsProvider.overrideWith(
              (ref) async => const ReelCredits(
                pricing: true,
                offers: [
                  GrowthPackOffer(price: 3900, credits: 4, days: 365, plan: 'reel_pack', maxQuantity: 5),
                  GrowthPackOffer(price: 84900, credits: 100, days: 365, quantity: 2, best: true),
                ],
              ),
            ),
          ],
        ),
      );
      await tester.pumpAndSettle();
      final qty = find.byKey(const ValueKey('rs-qty'));
      await tester.scrollUntilVisible(qty, 300, scrollable: find.byType(Scrollable).first);
      expect(find.text('Growth Studio credits'), findsOneWidget);
      expect(find.textContaining('2 credits a minute of your video'), findsOneWidget);
      await tester.enterText(qty, '3');
      await tester.pump();
      expect(find.text('Buy 12 credits · ₹117'), findsOneWidget, reason: '3 × 4 credits for ₹39');
      await tester.enterText(qty, '');
      await tester.pump();
      expect(tester.widget<FilledButton>(find.byKey(const ValueKey('rs-buy'))).onPressed, isNull);
      await tester.enterText(qty, '3');
      await tester.pump();
      await tester.ensureVisible(find.byKey(const ValueKey('rs-buy')));
      await tester.tap(find.byKey(const ValueKey('rs-buy')));
      await tester.pumpAndSettle();
      expect((repo.createdPlan, repo.createdQuantity), ('reel_pack:', 3));
      await tester.ensureVisible(find.text('Buy 100 credits · ₹849 · best value'));
      await tester.tap(find.text('Buy 100 credits · ₹849 · best value'));
      await tester.pumpAndSettle();
      expect((repo.createdPlan, repo.createdQuantity), ('growth_pack:', 2), reason: '100 = two packs of 50');
    });

    testWidgets('outside India the plans are shown in US dollars, as the server priced them', (tester) async {
      final usd = BillingPlans(
        enabled: true,
        currency: 'USD',
        paymentsAvailable: true,
        plans: const [
          PlanOffer(
            id: 'scale',
            kind: 'tier',
            name: 'Scale',
            periods: ['month', 'year'],
            priceMonth: 3599,
            priceYear: 23599,
            guidedPerMonth: 10,
            extraPrice: 199,
            table: {'library': 'Included', 'guided': r'10 per month · extra $1.99 each'},
          ),
        ],
        rows: const [PlanRow('library', 'Full practice library'), PlanRow('guided', 'AI-Guided Case Taking')],
      );
      final repo = FakeBilling(plansValue: usd, statusValue: const BillingStatus(enabled: true));
      await tester.pumpWidget(app(repo, '/pricing'));
      await tester.pumpAndSettle();
      expect(find.textContaining(r'$235.99'), findsWidgets);
      expect(find.textContaining(r'or $35.99/month'), findsOneWidget);
      expect(find.textContaining('Prices in US dollars'), findsOneWidget);
      expect(find.byKey(const ValueKey('indian-cards-note')), findsNothing);
      expect(find.textContaining('₹'), findsNothing);
    });

    testWidgets('the current plan, this month\'s Scale reports and the extra report', (tester) async {
      final repo = FakeBilling(
        plansValue: plans,
        statusValue: const BillingStatus(
          enabled: true,
          guidedCredits: 4,
          plan: CurrentPlan(id: 'scale', name: 'Scale', period: 'month'),
          scale: ScaleStatus(guidedLeft: 4, perMonth: 10, extraPrice: 12900),
          features: {'library', 'pdf', 'guided_included'},
        ),
      );
      await tester.pumpWidget(app(repo, '/pricing'));
      await tester.pumpAndSettle();
      expect(find.textContaining('4 of 10 AI-Guided reports left this month'), findsOneWidget);
      expect(find.text('Your plan'), findsWidgets);
      final extra = find.byKey(const ValueKey('buy-extra'));
      await tester.scrollUntilVisible(
        extra,
        200,
        scrollable: find.descendant(of: find.byType(ListView), matching: find.byType(Scrollable)).first,
      );
      await tester.pumpAndSettle();
      await tester.tap(extra);
      await tester.pumpAndSettle();
      expect(repo.createdPlan, 'scale_extra:');
    });

    testWidgets('pricing off: reports are free, nothing to buy', (tester) async {
      final repo = FakeBilling(
        plansValue: const BillingPlans(enabled: false),
        statusValue: const BillingStatus(enabled: false),
      );
      await tester.pumpWidget(app(repo, '/pricing'));
      await tester.pumpAndSettle();
      expect(find.text('Everything is free right now'), findsOneWidget);
      expect(find.textContaining('Choose '), findsNothing);
    });

    testWidgets('own key: sent once, field cleared, only the last 4 shown, switch turns it on', (tester) async {
      final repo = FakeBilling(
        plansValue: plans,
        statusValue: const BillingStatus(enabled: true, ownKey: OwnKeyStatus(available: true, included: true)),
      );
      final container = ProviderContainer(
        overrides: [
          profileRepositoryProvider.overrideWithValue(Verified()),
          billingRepositoryProvider.overrideWithValue(repo),
          paymentGatewayProvider.overrideWithValue(FakeGateway(const CheckoutCancelled())),
        ],
      );
      addTearDown(container.dispose);
      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: YourCounselorApp(router: buildRouter(initialLocation: '/pricing/own-key')),
        ),
      );
      await tester.pumpAndSettle();
      const key = 'AIzaabcdefghijklmnopqrstuvwxyz01234AbCd';
      await tester.enterText(find.byType(TextField), key);
      await tester.tap(find.text('Check and save'));
      await tester.pumpAndSettle();
      expect(repo.savedKeys, [key]);
      expect(find.text('Key ending …AbCd'), findsOneWidget);
      expect(find.textContaining('abcdefghij'), findsNothing, reason: 'the key is never shown again');
      expect(find.byType(TextField), findsNothing);
      expect(container.read(useOwnKeyProvider), isFalse, reason: 'never on without the clinician choosing it');
      await tester.tap(find.byType(Switch));
      await tester.pumpAndSettle();
      expect(container.read(useOwnKeyProvider), isTrue);
    });

    testWidgets('a Gemini key is accepted, the safety tip shows, any other key is refused', (tester) async {
      final repo = FakeBilling(
        plansValue: plans,
        statusValue: const BillingStatus(enabled: true, ownKey: OwnKeyStatus(available: true, included: true)),
      );
      await tester.pumpWidget(app(repo, '/pricing/own-key'));
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('own-key-tip')), findsOneWidget);
      expect(find.textContaining('spend limit'), findsOneWidget);
      await tester.enterText(find.byType(TextField), 'sk-proj-${'z' * 50}');
      await tester.tap(find.text('Check and save'));
      await tester.pumpAndSettle();
      expect(repo.savedKeys, isEmpty, reason: 'not a Gemini key');
      expect(find.textContaining('starts with AIza'), findsOneWidget);
      final gemini = 'AIza${'g' * 31}WxYz';
      await tester.enterText(find.byType(TextField), gemini);
      await tester.tap(find.text('Check and save'));
      await tester.pumpAndSettle();
      expect(repo.savedKeys, [gemini]);
    });

    test('own key shapes match the server', () {
      expect(looksLikeOwnKey('AIza${'S' * 35}'), isTrue);
      expect(looksLikeOwnKey('sk-ant-api03-${'x' * 40}'), isFalse, reason: 'Gemini keys only');
      for (final bad in ['', 'AIza', 'sk-ant-', 'AIza${'S' * 20} ${'S' * 14}', 'sk-${'x' * 50}']) {
        expect(looksLikeOwnKey(bad), isFalse, reason: bad);
      }
    });

    testWidgets('own key without BYOK Scale: the screen says which plan includes it', (tester) async {
      final repo = FakeBilling(
        plansValue: plans,
        statusValue: const BillingStatus(enabled: true, ownKey: OwnKeyStatus(available: true)),
      );
      await tester.pumpWidget(app(repo, '/pricing/own-key'));
      await tester.pumpAndSettle();
      expect(find.text('Choose BYOK Scale to use your key'), findsOneWidget);
      expect(find.textContaining('Using your own key is part of BYOK Scale'), findsOneWidget);
    });

    testWidgets('own key failed: "write without my key" is the clinician\'s choice, not automatic', (tester) async {
      final repo = FakeBilling(plansValue: plans);
      final container = ProviderContainer(
        overrides: [
          profileRepositoryProvider.overrideWithValue(Verified()),
          billingRepositoryProvider.overrideWithValue(repo),
          consultRepositoryProvider.overrideWithValue(PreviewConsultRepository()),
        ],
      );
      addTearDown(container.dispose);
      container.read(useOwnKeyProvider.notifier).set(true);
      final router = buildRouter(initialLocation: '/consult');
      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: YourCounselorApp(router: router),
        ),
      );
      await tester.pumpAndSettle();
      unawaited(
        router.push(
          '/no-credit',
          extra: const OwnKeyFailed(code: 'invalid_key', message: 'Anthropic did not accept this API key.'),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text("Your AI key couldn't be used"), findsOneWidget);
      expect(container.read(useOwnKeyProvider), isTrue, reason: 'still the clinician\'s own key until they decide');
      await tester.tap(find.text('Write without my key'));
      await tester.pumpAndSettle();
      expect(container.read(useOwnKeyProvider), isFalse);
    });
  });
}
