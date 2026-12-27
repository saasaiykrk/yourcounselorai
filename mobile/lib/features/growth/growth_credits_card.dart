import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api/api_exceptions.dart';
import '../../core/api/billing_models.dart';
import '../../core/billing/purchase.dart';
import '../../core/growth/credits.dart';
import '../../core/providers.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/surfaces.dart';

/// Growth Studio's credits on its home screen: today's free credits (Scale, BYOK Scale), credits left, what to buy,
/// BYOK Scale's own key. Hidden while plans are off.
class GrowthCreditsCard extends ConsumerWidget {
  const GrowthCreditsCard({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final credits = ref.watch(growthCreditsProvider).value;
    if (credits == null || !credits.pricing) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(bottom: 16),
      child: AppCard(
        key: const ValueKey('growth-credits'),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Icon(
                  credits.locked ? Icons.lock_outline : Icons.auto_awesome,
                  color: credits.locked ? AppColors.muted : AppColors.royalPurple,
                ),
                const SizedBox(width: 8),
                const Expanded(child: Text('Your credits', style: AppText.label)),
              ],
            ),
            const SizedBox(height: 8),
            if (credits.ownKey && !credits.ownKeyReady)
              const _Line(
                key: ValueKey('growth-own-key'),
                done: true,
                text:
                    'Add your own Gemini key to start: scripts and guides run on it, and your 2 free credits a day '
                    'start once it is connected.',
              )
            else if (credits.ownKey)
              _Line(
                key: const ValueKey('growth-own-key'),
                done: credits.ownKeyLeft == 0,
                text: credits.ownKeyLeft == 0
                    ? "Scripts and guides on your own Gemini key: today's limit reached"
                    : 'Scripts and guides on your own Gemini key: ${credits.ownKeyLeft} more today, no credits used',
              ),
            if (credits.daily)
              _Line(
                key: const ValueKey('growth-daily'),
                done: credits.dailyLeft == 0,
                text: 'Free credits today: ${credits.dailyLeft} of ${credits.dailyTotal} left',
              ),
            if (!credits.locked)
              _Line(
                key: const ValueKey('growth-left'),
                done: credits.credits == 0,
                text: 'Credits you can use now: ${credits.credits}',
              ),
            if (credits.daily && credits.dailyLeft > 0)
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Text(
                  dailyReminder(credits),
                  key: const ValueKey('growth-daily-reminder'),
                  style: AppText.caption,
                ),
              ),
            if (!credits.locked && credits.credits > 0 && credits.credits <= 2 && credits.dailyLeft == 0)
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Text(
                  'Running low: ${creditsText(credits.credits)} left.',
                  key: const ValueKey('growth-low'),
                  style: AppText.caption,
                ),
              ),
            if (credits.locked) Text(credits.message ?? '', style: AppText.caption),
            const SizedBox(height: 12),
            if (credits.locked)
              OutlinedButton(
                key: const ValueKey('growth-see-plans'),
                onPressed: () => context.push('/pricing'),
                child: const Text('See plans'),
              )
            else ...[
              for (final o in credits.offers) ...[
                OutlinedButton(
                  key: ValueKey('growth-buy-${o.plan}-${o.quantity}'),
                  onPressed: () => buyGrowthCredits(context, ref, o),
                  child: Text(offerLabel(o)),
                ),
                const SizedBox(height: 6),
              ],
              if (credits.offers.any((o) => o.currency != 'USD'))
                Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Text(indianCardsNote, style: AppText.caption),
                ),
              if (credits.ownKey && !credits.ownKeyReady)
                FilledButton(
                  key: const ValueKey('growth-add-key'),
                  onPressed: () => context.push('/pricing/own-key'),
                  child: const Text('Add my Gemini key'),
                ),
            ],
            if (!credits.locked) ...[
              const SizedBox(height: 8),
              Text(
                growthCreditsNote(credits),
                key: const ValueKey('growth-how'),
                style: AppText.caption.copyWith(fontSize: 11, height: 1.35),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// " · 1 credit" after a button's words, while credits are charged for it (not while plans are off, nor on BYOK
/// Scale's own key).
String costSuffix(GrowthCredits? c, int cost) =>
    c == null || !c.pricing || (c.ownKey && c.ownKeyReady) ? '' : ' · ${creditsText(cost)}';

/// "Buy 4 credits · ₹39", "Buy 100 credits · ₹849 · best value".
String offerLabel(GrowthPackOffer o) =>
    'Buy ${o.credits} credits · ${formatMoney(o.price, o.currency)}${o.best ? ' · best value' : ''}';

/// The friendly nudge while today's free credits are unused (owner, 26 Dec 2026: positive, no push).
String dailyReminder(GrowthCredits c) =>
    'Your ${c.dailyTotal} free credits refresh every morning. Showing up daily is what grows an audience, so '
    "today's credits are for today: ${creditsText(c.dailyLeft)} still waiting.";

/// How credits are used, in small print under the buy buttons (owner, 26 Dec 2026), for this plan.
String growthCreditsNote(GrowthCredits c) {
  final k = c.costs;
  final valid = c.offer == null ? '' : ' Bought credits last ${c.offer!.validity}.';
  final daily = c.daily || c.member ? "Free credits of the day are used first and don't carry over to tomorrow." : '';
  const prices = 'Everything here runs on AI. If AI costs change, credit prices may be reviewed (for new purchases).';
  final uses =
      'What uses credits:\n'
      '• AI script: ${creditsText(k.script)}. Its free guide PDF: ${creditsText(k.guide)}.\n'
      '• A remake or a new version of a guide: ${creditsText(k.remake)}.\n'
      '• Your own script: free to paste and record. "Write these with AI": ${creditsText(k.postTexts)}.\n'
      '• AI video edit: ${creditsText(k.videoPerMinute)} a minute of your video (a 2:40 video = '
      '${creditsText(videoCredits(160, perMinute: k.videoPerMinute))}). A failed edit gives every credit back.';
  if (c.ownKey) {
    return 'On BYOK Scale, AI scripts, remakes, "Write these with AI" and free guide PDFs run on your own Gemini key: '
        'no credits, up to 30 a day. Google bills your key for its use.\n'
        '• AI video edit: ${creditsText(k.videoPerMinute)} a minute of your video, from your free credits or bought '
        'ones.\n'
        '$daily$valid\n'
        '$prices';
  }
  return '$uses\n'
      '${[daily, valid.trim()].where((t) => t.isNotEmpty).join(' ')}\n'
      '$prices';
}

class _Line extends StatelessWidget {
  const _Line({super.key, required this.done, required this.text});

  final bool done;
  final String text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 4),
    child: Row(
      children: [
        Icon(
          done ? Icons.radio_button_unchecked : Icons.check_circle_rounded,
          size: 18,
          color: done ? AppColors.muted : AppColors.checkInk,
        ),
        const SizedBox(width: 8),
        Expanded(child: Text(text, style: AppText.body)),
      ],
    ),
  );
}

/// Buys credits (Razorpay): [offer], or the first on sale; a top-up [times] times. True once the SERVER has
/// confirmed the payment.
Future<bool> buyGrowthCredits(BuildContext context, WidgetRef ref, [GrowthPackOffer? offer, int times = 1]) async {
  final o = offer ?? ref.read(growthCreditsProvider).value?.offer;
  final flow = PurchaseFlow(ref.read(billingRepositoryProvider), ref.read(paymentGatewayProvider));
  final outcome = await flow.buy(plan: o?.plan ?? 'growth_pack', quantity: (o?.quantity ?? 1) * times);
  ref.invalidate(growthCreditsProvider);
  ref.invalidate(reelCreditsProvider);
  ref.invalidate(billingStatusProvider);
  if (!context.mounted) return outcome is PurchaseDone;
  final messenger = ScaffoldMessenger.of(context);
  switch (outcome) {
    case PurchaseDone():
      messenger.showSnackBar(const SnackBar(content: Text('Payment received. Your credits are ready.')));
    case PurchaseCancelled():
      messenger.showSnackBar(const SnackBar(content: Text('Payment cancelled. Nothing was charged.')));
    case PurchasePending():
      messenger.showSnackBar(
        const SnackBar(content: Text("Your payment is still being confirmed. You won't be charged twice.")),
      );
    case PurchaseFailed(:final message):
      messenger.showSnackBar(SnackBar(content: Text(message)));
  }
  return outcome is PurchaseDone;
}

/// Before a remake (owner, 26 Dec 2026): "This uses 1 credit. You have 5 left." True to go ahead. Nothing is asked
/// while plans are off, on BYOK Scale's own key, or when there are no credits (the buy sheet explains instead).
Future<bool> confirmCredits(BuildContext context, WidgetRef ref, int cost, {String what = 'This'}) async {
  final c = ref.read(growthCreditsProvider).value;
  if (c == null || !c.pricing || (c.ownKey && c.ownKeyReady) || c.credits < cost) return true;
  final ok = await showDialog<bool>(
    context: context,
    builder: (d) => AlertDialog(
      key: const ValueKey('credit-confirm'),
      content: Text('$what uses ${creditsText(cost)}. You have ${c.credits} left.'),
      actions: [
        TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Not now')),
        FilledButton(
          key: const ValueKey('credit-confirm-go'),
          onPressed: () => Navigator.pop(d, true),
          child: Text('Use ${creditsText(cost)}'),
        ),
      ],
    ),
  );
  return ok == true;
}

/// After a charged action: refreshes the credits and shows "Used 1 credit · 5 left". Quiet while plans are off and
/// on BYOK Scale's own key.
Future<void> showCreditsUsed(BuildContext context, WidgetRef ref, int cost) async {
  final messenger = ScaffoldMessenger.of(context); // the screen may close meanwhile (a new script opens)
  final before = ref.read(growthCreditsProvider).value;
  ref.invalidate(growthCreditsProvider);
  ref.invalidate(reelCreditsProvider);
  if (before == null || !before.pricing || (before.ownKey && before.ownKeyReady)) return;
  final GrowthCredits now;
  try {
    now = await ref.read(growthCreditsProvider.future);
  } catch (_) {
    return;
  }
  if (now.credits >= before.credits) return;
  messenger.showSnackBar(
    SnackBar(key: const ValueKey('credits-used'), content: Text(now.usedNote(before.credits - now.credits))),
  );
}

/// True when [e] is Growth Studio saying "nothing to pay with" (402): no free script left and no credits, or Learn.
bool isGrowthPayment(Object e) =>
    (e is PaymentRequired && (e.reportType == 'growth' || e.plan == 'growth_pack' || e.plan == 'reel_pack')) ||
    (e is PlanRequired && (e.feature == 'growth' || e.feature == 'own_scripts'));

/// Own scripts and downloading or sharing a recorded video (owner, 24 Dec 2026): Scale, BYOK Scale or any credits
/// left. True when open; otherwise explains and offers a pack or the plans, and returns false.
Future<bool> ownFeaturesOpen(BuildContext context, WidgetRef ref) async {
  final GrowthCredits c;
  try {
    c = await ref.read(growthRepositoryProvider).credits();
  } catch (_) {
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text("Couldn't reach YourCounselor. Check your connection and try again.")),
      );
    }
    return false;
  }
  if (c.own) return true;
  if (context.mounted) {
    await askForGrowthCredits(context, ref, const PlanRequired(feature: 'own_scripts', message: ownLockedMessage));
  }
  return false;
}

/// After a 402 from a Growth action: explains and offers the pack (or the plans, on Learn). True if bought.
Future<bool> askForGrowthCredits(BuildContext context, WidgetRef ref, Object e) async {
  final locked = e is PlanRequired && e.feature == 'growth';
  final own = e is PlanRequired && e.feature == 'own_scripts';
  final message = switch (e) {
    PaymentRequired(:final message) => message,
    PlanRequired(:final message) => message,
    _ => '',
  };
  final offers = locked
      ? const <GrowthPackOffer>[]
      : (await ref.read(growthRepositoryProvider).credits().catchError((_) => const GrowthCredits())).offers;
  if (!context.mounted) return false;
  final buy = await showModalBottomSheet<GrowthPackOffer>(
    context: context,
    showDragHandle: true,
    builder: (sheet) => SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              locked
                  ? 'Growth Studio is part of Scale'
                  : own
                  ? 'In Scale, or with credits'
                  : 'Get more credits',
              style: AppText.sectionTitle,
            ),
            const SizedBox(height: 8),
            Text(message, style: AppText.body),
            if (offers.isNotEmpty) ...[
              const SizedBox(height: 8),
              Text(
                'Bought credits last ${offers.first.validity}. A failed script, guide or video edit gives its credits '
                'back.',
                style: AppText.caption,
              ),
            ],
            const SizedBox(height: 16),
            for (final o in offers) ...[
              FilledButton(
                key: ValueKey('growth-sheet-buy-${o.plan}-${o.quantity}'),
                onPressed: () => Navigator.pop(sheet, o),
                child: Text(offerLabel(o)),
              ),
              const SizedBox(height: 8),
            ],
            OutlinedButton(
              key: const ValueKey('growth-sheet-plans'),
              onPressed: () {
                Navigator.pop(sheet);
                context.push('/pricing');
              },
              child: const Text('See plans'),
            ),
          ],
        ),
      ),
    ),
  );
  if (buy == null || !context.mounted) return false;
  return buyGrowthCredits(context, ref, buy);
}
