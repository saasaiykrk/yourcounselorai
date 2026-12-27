import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api/api_models.dart';
import '../../core/providers.dart';
import '../../core/widgets/layout.dart';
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

class DemoBanner extends StatelessWidget {
  const DemoBanner({super.key, required this.me, this.now});

  final Me me;

  /// For tests; the clock otherwise.
  final DateTime? now;

  @override
  Widget build(BuildContext context) {
    final ends = me.demoEndsAt;
    if (!me.demoActive || ends == null) return const SizedBox.shrink();
    return Material(
      color: Tone.check.background,
      child: SafeArea(
        bottom: false,
        child: InkWell(
          key: const ValueKey('demo-banner'),
          onTap: () => context.push('/pricing'),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
            child: Row(
              children: [
                Icon(Icons.timer_outlined, size: 18, color: Tone.check.foreground),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    '${demoTimeLeft(ends, now ?? DateTime.now())} · Choose a plan',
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

/// The demo has ended and no plan was bought: the account is kept and waits here.
class DemoEndedScreen extends ConsumerStatefulWidget {
  const DemoEndedScreen({super.key});

  @override
  ConsumerState<DemoEndedScreen> createState() => _DemoEndedScreenState();
}

class _DemoEndedScreenState extends ConsumerState<DemoEndedScreen> {
  bool _busy = false;

  Future<void> _plans() async {
    await context.push('/pricing');
    if (mounted) await _check();
  }

  /// After a plan is bought: verified accounts go to their home tab; others wait for verification, as usual.
  Future<void> _check() async {
    setState(() => _busy = true);
    try {
      ref.invalidate(meProvider);
      final me = await ref.read(meProvider.future);
      if (!mounted || me.demoEnded) return;
      context.go(me.isVerified ? (me.growth ? '/growth' : '/consult') : '/pending');
    } catch (_) {
      // Offline: stay here; the buttons still work.
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _signOut() async {
    await ref.read(authServiceProvider).signOut();
    if (mounted) context.go('/welcome');
  }

  @override
  Widget build(BuildContext context) {
    return StatusPage(
      icon: Icons.timer_off_outlined,
      tone: Tone.brand,
      title: 'Your demo has ended',
      message: 'Choose a plan to keep using YourCounselor. Your account is kept, so you can come back any time.',
      actions: [
        FilledButton(
          key: const ValueKey('demo-choose-plan'),
          onPressed: _busy ? null : _plans,
          child: const Text('Choose a plan'),
        ),
        OutlinedButton(onPressed: _busy ? null : _check, child: const Text('Check again')),
        TextButton(onPressed: _signOut, child: const Text('Sign out')),
      ],
      children: const [
        NoticeBanner(
          icon: Icons.info_outline_rounded,
          text: 'What you made in the demo is kept for 7 days. Your demo booking page has been switched off.',
        ),
      ],
    );
  }
}
