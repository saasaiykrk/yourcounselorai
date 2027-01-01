import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/config.dart';
import '../../core/content/safety_content.dart';
import '../../core/demo/preview_data.dart';
import '../../core/deid/cleaner.dart';
import '../../core/theme/app_colors.dart';
import '../../core/widgets/layout.dart';
import '../../core/widgets/ready_notice.dart';
import '../../core/widgets/wait_panel.dart';
import 'consult_controller.dart';

/// Waiting state while the server drafts and safety-checks the reply.
/// Nothing reaches the clinician until the inspector has passed it, so this
/// screen shows progress, never streamed text. When the consult finishes it
/// replaces itself with the reply, the safety pathway, or the right error.
class DraftingScreen extends ConsumerStatefulWidget {
  const DraftingScreen({super.key});

  @override
  ConsumerState<DraftingScreen> createState() => _DraftingScreenState();
}

class _DraftingScreenState extends ConsumerState<DraftingScreen> {
  int _current = kReportWritingStop; // the phone, the cleaner and the secure send are done before this screen
  bool _left = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      final state = ref.read(consultControllerProvider);
      if (state is ConsultIdle && AppConfig.previewMode) {
        // Opened directly (design preview): run the sample case.
        final sample = clean(kSampleCase);
        ref
            .read(consultControllerProvider.notifier)
            .send(text: sample.text, mode: ConsultMode.fullPlan, redactionCounts: sample.counts);
      } else {
        _maybeFinish(state);
      }
    });
  }

  void _maybeFinish(ConsultState state) {
    if (_left || state is ConsultSending || state is ConsultIdle) return;
    _left = true;
    setState(() => _current = kReportStops.length);
    final (route, extra) = routeForOutcome(state);
    Future<void>.delayed(const Duration(milliseconds: 400), () {
      if (!mounted) return;
      if (route == '/sign-in' || route == '/pending') {
        context.go(route);
      } else {
        context.pushReplacement(route, extra: extra);
      }
    });
  }

  /// "Use the app while you wait": the server keeps writing; a notice offers the reply when it is ready.
  void _leave() {
    _left = true;
    ref.read(backgroundWaitProvider.notifier).start(BackgroundWait.consult);
    context.go('/consult');
  }

  @override
  Widget build(BuildContext context) {
    ref.listen(consultControllerProvider, (_, next) => _maybeFinish(next));
    final state = ref.watch(consultControllerProvider);
    final modeLabel = state is ConsultSending ? state.mode.label : 'Consult';
    return Scaffold(
      appBar: AppBar(
        automaticallyImplyLeading: false,
        title: Text(
          modeLabel,
          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: AppColors.muted),
        ),
      ),
      body: PageBody(
        children: [
          const PageHeading('Drafting your work-up', message: "You'll only see it after it passes the safety checks."),
          WaitPanel(
            title: "YOUR CASE'S JOURNEY",
            stops: kReportStops,
            current: _current,
            timeNote: 'Usually 1–2 minutes',
            onLeave: state is ConsultSending ? _leave : null,
          ),
        ],
      ),
    );
  }
}
