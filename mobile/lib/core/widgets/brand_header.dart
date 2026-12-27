import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';
import 'brand.dart';
import 'surfaces.dart';

const _roleLabels = {'counsellor_trainee': 'Trainee', 'psychologist': 'Psychologist', 'psychiatrist': 'Psychiatrist'};

/// The YourCounselor logo line at the top of a tab. [showLevel]: the verified level badge (Consult).
/// [compact]: the smaller line above Calendar, Knowledge, History and Account (owner, 27 Dec 2026).
class BrandHeader extends ConsumerWidget {
  const BrandHeader({super.key, this.showLevel = true, this.compact = false});

  final bool showLevel;
  final bool compact;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    // The level shown is the server-verified one; the app never decides it.
    // Only the level fits beside the wordmark on narrow phones; the role is on Account.
    final me = ref.watch(meProvider).value;
    final level = showLevel ? me?.level : null;
    final role = me?.role == null ? null : _roleLabels[me!.role] ?? me.role!;
    // Keep the header one line high even with very large system text.
    return MediaQuery.withClampedTextScaling(
      maxScaleFactor: 1.15,
      child: SizedBox(
        height: compact ? 36 : 48,
        child: Row(
          children: [
            BrandMark(size: compact ? 22 : 30),
            SizedBox(width: compact ? 6 : 8),
            // The wordmark never wraps; it shrinks a little if the row is tight.
            Expanded(
              child: FittedBox(
                fit: BoxFit.scaleDown,
                alignment: Alignment.centerLeft,
                child: BrandWordmark(fontSize: compact ? 16 : 21),
              ),
            ),
            if (level != null) ...[
              const SizedBox(width: 8),
              Semantics(
                label: 'Verified ${role ?? 'clinician'}, level $level',
                excludeSemantics: true,
                child: StatusPill(level, icon: Icons.verified_user_outlined),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
