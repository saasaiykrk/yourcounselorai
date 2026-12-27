import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api/api_models.dart';
import '../../core/api/billing_models.dart';
import '../../core/providers.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/surfaces.dart';

/// Webinar demos (owner, 27 Dec 2026): a new account types the code it was given at a webinar and gets Growth Studio
/// credits and a demo booking page for some hours. Never the clinical assistant: that needs verification.

/// Asks for the code; returns it, or null when cancelled.
class DemoCodeDialog extends StatefulWidget {
  const DemoCodeDialog({super.key});

  @override
  State<DemoCodeDialog> createState() => _DemoCodeDialogState();
}

class _DemoCodeDialogState extends State<DemoCodeDialog> {
  final _code = TextEditingController();

  @override
  void dispose() {
    _code.dispose();
    super.dispose();
  }

  void _done() {
    final code = _code.text.trim();
    if (code.isNotEmpty) Navigator.pop(context, code);
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Webinar code'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Type the code you were given at the webinar. Your demo runs for the hours shown afterwards.'),
          const SizedBox(height: 12),
          TextField(
            key: const ValueKey('demo-code-field'),
            controller: _code,
            autofocus: true,
            textCapitalization: TextCapitalization.characters,
            maxLength: 32,
            decoration: const InputDecoration(labelText: 'Code', hintText: 'WEBINAR27'),
            onSubmitted: (_) => _done(),
          ),
        ],
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
        FilledButton(key: const ValueKey('demo-code-start'), onPressed: _done, child: const Text('Start demo')),
      ],
    );
  }
}

/// "Demo: N hours left · Choose a plan", above the tabs while a demo runs.
String demoTimeLeft(DateTime ends, DateTime now) {
  final left = ends.difference(now);
  if (left.inMinutes < 1) return 'Demo ending now';
  if (left.inHours < 1) return 'Demo: ${left.inMinutes} min left';
  final h = (left.inMinutes / 60).ceil();
  return 'Demo: $h hour${h == 1 ? '' : 's'} left';
}

/// Owner, 27 Dec 2026: after a demo ends without a plan the app stays open (Knowledge and Account) and offers Learn.
String demoEndedText(PlanOffer? learn, String currency) => learn == null || learn.priceMonth <= 0
    ? 'Your demo has ended · Choose a plan'
    : 'Demo ended · ${learn.name} ${formatMoney(learn.priceMonth, currency)}/month · Choose a plan';

/// Above the tabs: "Demo: N hours left · Choose a plan" while a demo runs; after it ends without a plan, Learn's price.
class DemoBanner extends ConsumerWidget {
  const DemoBanner({super.key, required this.me, this.now});

  final Me me;

  /// For tests; the clock otherwise.
  final DateTime? now;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final ends = me.demoEndsAt;
    final String text;
    if (me.demoActive && ends != null) {
      text = '${demoTimeLeft(ends, now ?? DateTime.now())} · Choose a plan';
    } else if (me.demoEnded) {
      final plans = ref.watch(billingPlansProvider).value;
      final learn = plans?.plans.where((p) => p.id == 'learn' && p.periods.contains('month')).firstOrNull;
      text = demoEndedText(learn, plans?.currency ?? 'INR');
    } else {
      return const SizedBox.shrink();
    }
    return Material(
      color: Tone.check.background,
      child: SafeArea(
        bottom: false,
        child: InkWell(
          key: const ValueKey('demo-banner'),
          onTap: () async {
            await context.push('/pricing');
            ref.invalidate(meProvider); // a plan bought there opens Growth Studio and the calendar
          },
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
            child: Row(
              children: [
                Icon(
                  me.demoActive ? Icons.timer_outlined : Icons.school_outlined,
                  size: 18,
                  color: Tone.check.foreground,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    text,
                    style: TextStyle(color: Tone.check.foreground, fontWeight: FontWeight.w700),
                  ),
                ),
                Icon(Icons.chevron_right_rounded, color: Tone.check.foreground),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

enum UpgradeNeed { growth, calendar }

/// The text on the Growth or Calendar tab after a demo ended without a plan. Prices come from the server.
(String title, String text, String button) upgradeText(UpgradeNeed need, BillingPlans? plans) {
  PlanOffer? plan(String id) => plans?.plans.where((p) => p.id == id && p.priceMonth > 0).firstOrNull;
  String price(PlanOffer? p, String name) =>
      p == null ? name : '${p.name} at ${formatMoney(p.priceMonth, plans?.currency ?? 'INR')}/month';
  return switch (need) {
    UpgradeNeed.growth => (
      'Growth Studio needs a plan',
      'Growth Studio starts with ${price(plan('learn'), 'Learn')}. Then add credits for scripts, guides and video '
          'edits as you need them.',
      'Choose ${plan('learn')?.name ?? 'Learn'}',
    ),
    UpgradeNeed.calendar => (
      'Appointments need Practice',
      'Your calendar and booking page start with ${price(plan('practice'), 'Practice')}.',
      'Choose ${plan('practice')?.name ?? 'Practice'}',
    ),
  };
}

/// Shown in place of Growth Studio or the calendar after a demo ended without a plan (owner, 27 Dec 2026).
class UpgradeCard extends ConsumerWidget {
  const UpgradeCard({super.key, required this.need});

  final UpgradeNeed need;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final (title, text, button) = upgradeText(need, ref.watch(billingPlansProvider).value);
    Future<void> plans() async {
      await context.push('/pricing');
      ref.invalidate(meProvider); // a plan bought there opens the tab at once
    }

    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(24),
        child: AppCard(
          key: ValueKey('upgrade-${need.name}'),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Icon(
                need == UpgradeNeed.growth ? Icons.auto_awesome : Icons.calendar_month_rounded,
                size: 36,
                color: AppColors.royalPurple,
              ),
              const SizedBox(height: 12),
              Text(title, style: AppText.sectionTitle, textAlign: TextAlign.center),
              const SizedBox(height: 8),
              Text(text, style: AppText.body, textAlign: TextAlign.center),
              const SizedBox(height: 16),
              FilledButton(onPressed: plans, child: Text(button)),
              const SizedBox(height: 8),
              TextButton(onPressed: plans, child: const Text('See all plans')),
            ],
          ),
        ),
      ),
    );
  }
}
