import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

import '../api/api_models.dart';

import '../content/safety_content.dart';
import '../providers.dart';
import '../theme/app_colors.dart';

/// The v2.1 disclaimer, shown verbatim at the end of every reply.
class DisclaimerBlock extends StatelessWidget {
  const DisclaimerBlock({super.key, this.compact = false});

  final bool compact;

  @override
  Widget build(BuildContext context) {
    final text = Text(
      kDisclaimer,
      style: TextStyle(
        fontSize: compact ? 12.5 : 13.5,
        height: 1.55,
        fontWeight: FontWeight.w600,
        color: compact ? AppColors.muted : AppColors.quietInk,
      ),
    );
    if (compact) return text;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(color: AppColors.quiet, borderRadius: BorderRadius.circular(18)),
      child: text,
    );
  }
}

/// Tap-to-call crisis numbers for the counsellor's country (owner, 28 Dec 2026).
///
/// India (and while the account is loading, or from an older server): the clinical register's numbers
/// ([kCrisisLines], CLAUDE.md rule 8). Another country: its lines from the owner-approved list the server sends
/// (app/crisis_card.py). A country not on that list: no numbers, only "call your local emergency number" (never
/// India's). Below them, the numbers the counsellor added, marked as not checked by us.
class CrisisNumbersCard extends ConsumerWidget {
  const CrisisNumbersCard({super.key, this.title = 'If there is any immediate risk to your client', this.card});

  final String title;

  /// Null: the signed-in counsellor's card from /v1/me.
  final CrisisCard? card;

  Future<void> _call(BuildContext context, String number) async {
    final ok = await launchUrl(Uri(scheme: 'tel', path: number.replaceAll(RegExp(r'[^0-9+]'), '')));
    if (!ok && context.mounted) {
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('Could not open the dialler. Call $number directly.')));
    }
  }

  Widget _row(BuildContext context, String service, String number) => Semantics(
    button: true,
    label: 'Call $service, $number',
    excludeSemantics: true,
    child: InkWell(
      onTap: () => _call(context, number),
      borderRadius: BorderRadius.circular(8),
      child: ConstrainedBox(
        constraints: const BoxConstraints(minHeight: 48),
        child: Row(
          children: [
            Expanded(
              child: Text(service, style: const TextStyle(fontSize: 15, color: AppColors.ink)),
            ),
            Text(
              number,
              style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: AppColors.crisis),
            ),
            const SizedBox(width: 8),
            const Icon(Icons.call_rounded, size: 18, color: AppColors.crisis),
          ],
        ),
      ),
    ),
  );

  List<Widget> _rows(BuildContext context, List<(String, String)> lines) => [
    for (final (i, (service, number)) in lines.indexed) ...[if (i > 0) const Divider(), _row(context, service, number)],
  ];

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = card ?? ref.watch(meProvider).value?.crisis;
    final india = c == null || c.india;
    final lines = india
        ? [for (final l in kCrisisLines) (l.service, l.number)]
        : [for (final l in c.lines) (l.service, l.number)];
    final own = [for (final l in c?.own ?? const <CrisisNumber>[]) (l.service, l.number)];
    final country = c?.countryName ?? 'your country';
    return Container(
      key: const ValueKey('crisis-card'),
      width: double.infinity,
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 10),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: AppColors.crisis, width: 1.5),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            title,
            style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: AppColors.crisis),
          ),
          const SizedBox(height: 4),
          if (lines.isEmpty)
            const Padding(
              key: ValueKey('crisis-local-emergency'),
              padding: EdgeInsets.symmetric(vertical: 8),
              child: Text(
                'Call your local emergency number.',
                style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: AppColors.crisis),
              ),
            ),
          ..._rows(context, lines),
          if (own.isNotEmpty) ...[
            const SizedBox(height: 10),
            const Text(
              'Added by you, not checked by YourCounselor',
              key: ValueKey('crisis-own-label'),
              style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, color: AppColors.muted),
            ),
            ..._rows(context, own),
          ],
          const SizedBox(height: 6),
          Text(
            india
                ? kCrisisVerifiedNote
                : lines.isEmpty
                ? 'We don\'t have checked numbers for $country yet. You can add your local numbers in Account.'
                : 'Numbers for $country from public sources, checked 25 Dec 2026; confirm your local pathway.',
            style: const TextStyle(fontSize: 12, color: AppColors.muted),
          ),
        ],
      ),
    );
  }
}
