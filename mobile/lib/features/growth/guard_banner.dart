import 'package:flutter/material.dart';

import '../../core/growth/brand_kit.dart';
import '../../core/theme/app_colors.dart';

/// The Ethics Guard's answer above any Growth Studio content (growth-studio-kit/phase-1/P1-12): a red banner per
/// block with how to fix it (export stays disabled while any is shown), and yellow warnings the counsellor may
/// dismiss. Nothing is shown when the content passed.
class GuardBanner extends StatelessWidget {
  const GuardBanner({super.key, required this.result, this.dismissed = const {}, this.onDismiss});

  final GuardResult result;

  /// Warning rules already dismissed for this content.
  final Set<String> dismissed;
  final ValueChanged<GuardFinding>? onDismiss;

  @override
  Widget build(BuildContext context) {
    final warnings = [
      for (final w in result.warnings)
        if (!dismissed.contains(w.rule)) w,
    ];
    if (result.blocks.isEmpty && warnings.isEmpty) return const SizedBox.shrink();
    return Column(
      key: const ValueKey('guard-banner'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final b in result.blocks)
          _Box(
            key: ValueKey('guard-block-${b.rule}-${b.field}'),
            background: AppColors.crisisBg,
            foreground: AppColors.crisis,
            icon: Icons.block_rounded,
            title: b.message,
            detail: [if (b.match != null) '"${b.match}"', b.fix].join(' · '),
          ),
        for (final w in warnings)
          _Box(
            key: ValueKey('guard-warn-${w.rule}-${w.field}'),
            background: AppColors.checkBg,
            foreground: AppColors.checkInk,
            icon: Icons.info_outline_rounded,
            title: w.message,
            detail: [if (w.match != null) '"${w.match}"', w.fix].join(' · '),
            action: onDismiss == null
                ? null
                : TextButton(
                    key: ValueKey('guard-dismiss-${w.rule}'),
                    onPressed: () => onDismiss!(w),
                    child: const Text('Dismiss'),
                  ),
          ),
      ],
    );
  }
}

class _Box extends StatelessWidget {
  const _Box({
    super.key,
    required this.background,
    required this.foreground,
    required this.icon,
    required this.title,
    required this.detail,
    this.action,
  });

  final Color background;
  final Color foreground;
  final IconData icon;
  final String title;
  final String detail;
  final Widget? action;

  @override
  Widget build(BuildContext context) => Container(
    margin: const EdgeInsets.only(bottom: 8),
    padding: const EdgeInsets.fromLTRB(14, 10, 8, 10),
    decoration: BoxDecoration(color: background, borderRadius: BorderRadius.circular(12)),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.only(top: 2),
          child: Icon(icon, size: 18, color: foreground),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                title,
                style: TextStyle(fontWeight: FontWeight.w700, color: foreground, fontSize: 14),
              ),
              const SizedBox(height: 2),
              Text(detail, style: TextStyle(color: foreground, fontSize: 13, height: 1.4)),
            ],
          ),
        ),
        ?action,
      ],
    ),
  );
}
