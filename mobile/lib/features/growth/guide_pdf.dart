import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';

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

/// Sends a file with a message through the phone's share menu (WhatsApp keeps the message; tests replace it).
typedef GuideFileSharer = Future<void> Function(Uint8List bytes, String fileName, String message);

final guideFileSharerProvider = Provider<GuideFileSharer>(
  (ref) => (bytes, fileName, message) async {
    final file = File('${(await getTemporaryDirectory()).path}/$fileName');
    await file.writeAsBytes(bytes, flush: true);
    await SharePlus.instance.share(
      ShareParams(
        files: [XFile(file.path, mimeType: 'application/pdf')],
        text: message.isEmpty ? null : message,
      ),
    );
  },
);

/// Shares a free guide's PDF with [message] (owner, 26 Dec 2026: "Thank you for your comment. Here is the guide.").
/// Same responsibility note as opening it. On the web the PDF downloads instead (a browser can't attach a message).
Future<GrowthHandout?> shareGuidePdf(
  BuildContext context,
  WidgetRef ref,
  GrowthHandout guide, {
  required String message,
  bool agreed = false,
}) async {
  if (kIsWeb) return openGuidePdf(context, ref, guide, agreed: agreed);
  var g = guide;
  if (!g.responsibilityAgreed) {
    if (!agreed && !await confirmResponsibility(context, g)) return null;
    g = await ref.read(growthRepositoryProvider).agreeHandout(g.id);
  }
  final bytes = await ref.read(growthRepositoryProvider).handoutPdf(g.id);
  await ref.read(guideFileSharerProvider)(bytes, '${g.keyword}-free-guide.pdf', message);
  return g;
}
