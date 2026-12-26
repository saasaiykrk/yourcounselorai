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

/// Growth Studio's credits on its home screen: Scale's daily pack (free script, extra guide PDF), BYOK Scale's own
/// key, credits left, the pack to buy; on Learn, what Growth Studio needs. Hidden while plans are off.
class GrowthCreditsCard extends ConsumerWidget {
  const GrowthCreditsCard({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final credits = ref.watch(growthCreditsProvider).value;
    if (credits == null || !credits.pricing) return const SizedBox.shrink();
    final offer = credits.offer;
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
                const Expanded(child: Text('Your scripts', style: AppText.label)),
              ],
            ),
            const SizedBox(height: 8),
            if (credits.ownKey && !credits.ownKeyReady)
              const _Line(
                key: ValueKey('growth-own-key'),
                done: true,
                text: 'Add your own Gemini key to start. Nothing AI runs until it is added.',
              )
            else if (credits.ownKey)
              _Line(
                key: const ValueKey('growth-own-key'),
                done: credits.ownKeyLeft == 0,
                text: credits.ownKeyLeft == 0
                    ? "On your own Gemini key: today's limit reached"
                    : 'On your own Gemini key: ${credits.ownKeyLeft} more today, no credits used',
              ),
            if (credits.daily)
              _Line(
                key: const ValueKey('growth-daily'),
                done: credits.dailyUsed,
                text: credits.dailyUsed ? "Today's free script: used" : "Today's free script: ready",
              ),
            if (credits.pdfDaily)
              _Line(
                key: const ValueKey('growth-pdf-daily'),
                done: credits.pdfDailyUsed,
                text: credits.pdfDailyUsed
                    ? "Today's extra guide PDF: used"
                    : "Today's extra guide PDF: ready (for your own script or a remake)",
              ),
            if (!credits.locked && !credits.ownKey)
              _Line(
                key: const ValueKey('growth-left'),
                done: credits.credits == 0,
                text: 'Growth credits: ${credits.credits} left',
              ),
            if (credits.locked) Text(credits.message ?? '', style: AppText.caption),
            const SizedBox(height: 12),
            if (credits.locked)
              OutlinedButton(
                key: const ValueKey('growth-see-plans'),
                onPressed: () => context.push('/pricing'),
                child: const Text('See plans'),
              )
            else if (offer != null && !credits.ownKey)
              OutlinedButton(
                key: const ValueKey('growth-buy'),
                onPressed: () => buyGrowthCredits(context, ref),
                child: Text('Buy ${offer.credits} credits · ${formatMoney(offer.price, offer.currency)}'),
              )
            else if (credits.ownKey && !credits.ownKeyReady)
              FilledButton(
                key: const ValueKey('growth-add-key'),
                onPressed: () => context.push('/pricing/own-key'),
                child: const Text('Add my Gemini key'),
              ),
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

/// How credits are used, in small print under the buy button (owner, 26 Dec 2026): every path, for this plan, and
/// that prices follow AI token costs.
String growthCreditsNote(GrowthCredits c) {
  final valid = c.offer == null ? '' : ' Valid ${c.offer!.validity}.';
  const reel =
      '• AI reel edit (Reel Studio): today\'s free edit on Scale, else a reel credit (separate from Growth '
      'credits).';
  const prices =
      'Everything here runs on AI, paid by tokens. If AI token costs change, credit prices may be reviewed or raised '
      'at any time (for new purchases).';
  if (c.ownKey) {
    return 'How it works on BYOK Scale:\n'
        '• AI scripts, remakes, "Write these with AI" and free guide PDFs run on your own Gemini key: no credits, up '
        'to 30 a day. Nothing runs until your key is added. Google bills your key for its use.\n'
        '• Your own script: free to paste and record.\n'
        '$reel\n'
        '$prices';
  }
  return '1 credit = 1 AI script with its free guide PDF, or 1 AI remake.$valid\n'
      'How credits are used:\n'
      '• AI script: today\'s free script on Scale, else 1 credit. Its first free guide PDF is included.\n'
      '• Your own script: free to paste and record. "Write these with AI" (caption, comment, reply): 1 credit.\n'
      '• Free guide PDF for your own script, or a new version of a guide: today\'s extra guide PDF on Scale, else 1 '
      'credit.\n'
      '$reel\n'
      'Example on Scale: paste your own script, make its free guide PDF and edit its reel, all on the same day: no '
      'credits used.\n'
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

/// Buys a Growth pack (Razorpay). True once the SERVER has confirmed the payment.
Future<bool> buyGrowthCredits(BuildContext context, WidgetRef ref) async {
  final flow = PurchaseFlow(ref.read(billingRepositoryProvider), ref.read(paymentGatewayProvider));
  final outcome = await flow.buy(plan: 'growth_pack');
  ref.invalidate(growthCreditsProvider);
  ref.invalidate(billingStatusProvider);
  if (!context.mounted) return outcome is PurchaseDone;
  final messenger = ScaffoldMessenger.of(context);
  switch (outcome) {
    case PurchaseDone():
      messenger.showSnackBar(const SnackBar(content: Text('Payment received. Your Growth credits are ready.')));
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

/// True when [e] is Growth Studio saying "nothing to pay with" (402): no free script left and no credits, or Learn.
bool isGrowthPayment(Object e) =>
    (e is PaymentRequired && e.plan == 'growth_pack') ||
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
  final offer = locked
      ? null
      : (await ref.read(growthRepositoryProvider).credits().catchError((_) => const GrowthCredits())).offer;
  if (!context.mounted) return false;
  final buy = await showModalBottomSheet<bool>(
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
                  : 'Get more scripts',
              style: AppText.sectionTitle,
            ),
            const SizedBox(height: 8),
            Text(message, style: AppText.body),
            if (offer != null) ...[
              const SizedBox(height: 8),
              Text(
                '${offer.credits} credits for ${formatMoney(offer.price, offer.currency)}, valid ${offer.validity}. '
                'One credit = one new script with its free guide, or one AI remake. A failed one is given back.',
                style: AppText.caption,
              ),
            ],
            const SizedBox(height: 16),
            if (offer != null)
              FilledButton(
                key: const ValueKey('growth-sheet-buy'),
                onPressed: () => Navigator.pop(sheet, true),
                child: Text('Buy ${offer.credits} credits · ${formatMoney(offer.price, offer.currency)}'),
              ),
            if (offer != null) const SizedBox(height: 8),
            OutlinedButton(
              key: const ValueKey('growth-sheet-plans'),
              onPressed: () {
                Navigator.pop(sheet, false);
                context.push('/pricing');
              },
              child: const Text('See plans'),
            ),
          ],
        ),
      ),
    ),
  );
  if (buy != true || !context.mounted) return false;
  return buyGrowthCredits(context, ref);
}
