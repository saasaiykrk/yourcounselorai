import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../features/consult/consult_controller.dart';
import '../../features/consultation/consultation_controller.dart';

/// Owner, 1 Jan 2027: "You don't have to wait here." A clinician who leaves a Consult reply or an AI-Guided
/// report while it is being written is told, wherever they are in the app, when it is ready.
enum BackgroundWait { consult, guided }

class BackgroundWaitNotifier extends Notifier<BackgroundWait?> {
  @override
  BackgroundWait? build() => null;

  void start(BackgroundWait kind) => state = kind;

  void clear() => state = null;
}

final backgroundWaitProvider = NotifierProvider<BackgroundWaitNotifier, BackgroundWait?>(BackgroundWaitNotifier.new);

/// The app's one messenger, so the notice shows on whatever screen is open.
final appMessengerKey = GlobalKey<ScaffoldMessengerState>();

/// Listens for the reply or report the clinician stopped waiting for, and offers to open it.
class ReadyNotice extends ConsumerWidget {
  const ReadyNotice({super.key, required this.router, required this.child});

  final GoRouter router;
  final Widget child;

  void _show(String text, {required String action, required VoidCallback onOpen}) {
    final m = appMessengerKey.currentState;
    if (m == null) return;
    m
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(
          key: const ValueKey('ready-notice'),
          content: Text(text),
          duration: const Duration(minutes: 2),
          showCloseIcon: true,
          behavior: SnackBarBehavior.floating,
          action: SnackBarAction(label: action, onPressed: onOpen),
        ),
      );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    ref.listen(consultControllerProvider, (prev, next) {
      if (prev is! ConsultSending || next is ConsultSending) return;
      if (ref.read(backgroundWaitProvider) != BackgroundWait.consult) return;
      ref.read(backgroundWaitProvider.notifier).clear();
      if (next is ConsultIdle) return; // started over meanwhile
      final (route, extra) = routeForOutcome(next);
      _show(
        next is ConsultReplied ? 'Your report is ready.' : 'Your consult could not be finished.',
        action: 'Open',
        onOpen: () => route == '/sign-in' || route == '/pending' ? router.go(route) : router.push(route, extra: extra),
      );
    });
    ref.listen(consultationControllerProvider, (prev, next) {
      if (prev == null || !prev.generating || next.generating) return;
      if (ref.read(backgroundWaitProvider) != BackgroundWait.guided) return;
      ref.read(backgroundWaitProvider.notifier).clear();
      final reply = next.consultation?.reply;
      if (reply != null && next.error == null) {
        _show(
          'Your consultation report is ready.',
          action: 'Open',
          onOpen: () {
            ref.read(consultControllerProvider.notifier).showReply(reply);
            final (route, extra) = routeForOutcome(ConsultReplied(reply));
            router.push(route, extra: extra);
          },
        );
      } else if (next.consultation != null) {
        _show('The report could not be finished.', action: 'Open', onOpen: () => router.push('/consultation'));
      }
    });
    return child;
  }
}
