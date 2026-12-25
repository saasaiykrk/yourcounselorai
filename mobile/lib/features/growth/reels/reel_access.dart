// Opening AI Reel Studio from anywhere: the button is always shown, and when editing can't open the counsellor is
// told why in plain words (owner, 25 Dec 2026: a button that silently disappears looks like a bug).
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/api/api_exceptions.dart';
import '../../../core/growth/reel_studio.dart';
import '../../../core/providers.dart';

/// Why AI editing can't open now, or null when it can.
String? reelStudioBlocked(AsyncValue<ReelCredits> credits) {
  if (credits.isLoading && !credits.hasValue) return 'Checking your account. Please try again in a moment.';
  final e = credits.error;
  if (e is NetworkProblem) return "Couldn't reach the editor. Check your internet connection and try again.";
  if (credits.asData?.value.available ?? false) return null;
  return "AI video editing isn't open for your account yet. You can still download your video and post it, "
      'or write to us to switch it on.';
}

/// Runs `open` when AI Reel Studio can open; otherwise explains why (and checks again next time).
Future<void> openReelStudio(BuildContext context, WidgetRef ref, Future<void> Function() open) async {
  final why = reelStudioBlocked(ref.read(reelCreditsProvider));
  if (why == null) return open();
  ref.invalidate(reelCreditsProvider);
  await showDialog<void>(
    context: context,
    builder: (c) => AlertDialog(
      key: const ValueKey('reel-blocked'),
      title: const Text('Edit with AI'),
      content: Text(why),
      actions: [TextButton(onPressed: () => Navigator.of(c).pop(), child: const Text('OK'))],
    ),
  );
}
