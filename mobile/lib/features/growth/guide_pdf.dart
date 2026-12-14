import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/growth/scripts.dart';
import '../../core/providers.dart';
import '../consult/report_pdf.dart' show reportPdfExporterProvider;

/// The note the counsellor agrees to before a guide's PDF opens: true when they tapped "I agree".
Future<bool> confirmResponsibility(BuildContext context, GrowthHandout g) async =>
    await showDialog<bool>(
      context: context,
      builder: (d) => AlertDialog(
        key: const ValueKey('guide-agree-dialog'),
        title: const Text('Before you share'),
        content: Text(g.responsibility),
        actions: [
          TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Not now')),
          FilledButton(
            key: const ValueKey('guide-agree'),
            onPressed: () => Navigator.pop(d, true),
            child: const Text('I agree'),
          ),
        ],
      ),
    ) ==
    true;

/// Opens a free guide's PDF. The first time (and after every remake) the counsellor reads the note that they are
/// responsible for what they share and taps "I agree" ([agreed]: they already did, in [confirmResponsibility]); the
/// server records it once per guide. Returns the guide as it is now, or null if they didn't agree.
Future<GrowthHandout?> openGuidePdf(
  BuildContext context,
  WidgetRef ref,
  GrowthHandout guide, {
  bool agreed = false,
}) async {
  var g = guide;
  if (!g.responsibilityAgreed) {
    if (!agreed && !await confirmResponsibility(context, g)) return null;
    g = await ref.read(growthRepositoryProvider).agreeHandout(g.id);
  }
  final bytes = await ref.read(growthRepositoryProvider).handoutPdf(g.id);
  await ref.read(reportPdfExporterProvider)(bytes, '${g.keyword}-free-guide.pdf');
  return g;
}
