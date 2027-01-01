import 'dart:io' show Platform;

import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../api/api_exceptions.dart';
import '../config.dart';
import '../providers.dart';
import '../theme/app_colors.dart';
import '../theme/app_theme.dart';

/// The phone's system, for the support team (no phone ID, no identifiers).
String deviceSummary() {
  if (kIsWeb) return 'Web browser';
  try {
    final s = '${Platform.operatingSystem} ${Platform.operatingSystemVersion}';
    return s.length > 60 ? s.substring(0, 60) : s;
  } catch (_) {
    return 'unknown';
  }
}

/// Report a problem (owner, 27 Dec 2026): to our support team, filled in for them. The server adds their own name,
/// email and mobile from their account; we send the screen, the error, the app version and the phone's system, plus an
/// optional note. Never case text or client details.
Future<void> showReportProblem(BuildContext context, {required String screen, String error = ''}) {
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    useRootNavigator: true,
    useSafeArea: true,
    builder: (_) => SafeArea(
      top: false,
      child: ReportProblemSheet(screen: screen, error: error),
    ),
  );
}

/// The small "Report this problem" link under an error message.
class ReportProblemLink extends StatelessWidget {
  const ReportProblemLink({super.key, required this.screen, required this.error});

  final String screen;
  final String error;

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: Alignment.centerLeft,
      child: TextButton.icon(
        key: const ValueKey('report-problem'),
        onPressed: () => showReportProblem(context, screen: screen, error: error),
        icon: const Icon(Icons.flag_outlined, size: 18),
        label: const Text('Report this problem'),
        style: TextButton.styleFrom(padding: EdgeInsets.zero, visualDensity: VisualDensity.compact),
      ),
    );
  }
}

class ReportProblemSheet extends ConsumerStatefulWidget {
  const ReportProblemSheet({super.key, required this.screen, this.error = ''});

  final String screen;
  final String error;

  @override
  ConsumerState<ReportProblemSheet> createState() => _ReportProblemSheetState();
}

class _ReportProblemSheetState extends ConsumerState<ReportProblemSheet> {
  final _note = TextEditingController();
  bool _busy = false;
  String? _problem;

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    final messenger = ScaffoldMessenger.of(context);
    setState(() {
      _busy = true;
      _problem = null;
    });
    try {
      final thanks = await ref
          .read(apiClientProvider)
          .reportProblem(
            screen: widget.screen,
            errorMessage: widget.error,
            note: _note.text.trim(),
            appVersion: AppConfig.appVersion,
            device: deviceSummary(),
          );
      if (!mounted) return;
      Navigator.of(context).pop();
      messenger.showSnackBar(SnackBar(content: Text(thanks)));
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _problem = switch (e) {
          BillingRefused(:final message) => message,
          IdentifiersDetected() => 'Please leave out names, phone numbers and other details about clients.',
          NetworkProblem() => "Couldn't reach YourCounselor. Check your connection and try again.",
          _ => "Couldn't send the report. Please write to yourcounselor@fabeminds.com.",
        };
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return ConstrainedBox(
      constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.92),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 0, 8, 0),
            child: Row(
              children: [
                const Expanded(child: Text('Report a problem', style: AppText.sheetTitle)),
                IconButton(
                  tooltip: 'Close',
                  onPressed: () => Navigator.of(context).pop(),
                  icon: const Icon(Icons.close_rounded),
                ),
              ],
            ),
          ),
          Flexible(
            child: SingleChildScrollView(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Text(
                    'This goes to our support team. We add your name, email and mobile number so we can get back to '
                    'you, plus where it happened, the app version and your phone system.',
                    style: AppText.smallMuted,
                  ),
                  const SizedBox(height: 14),
                  Text('Where: ${widget.screen}', style: AppText.label),
                  if (widget.error.isNotEmpty) ...[
                    const SizedBox(height: 4),
                    Text('Error: ${widget.error}', style: AppText.smallMuted),
                  ],
                  const SizedBox(height: 14),
                  const Text('What happened? (optional)', style: AppText.label),
                  const SizedBox(height: 8),
                  TextField(
                    key: const ValueKey('report-problem-note'),
                    controller: _note,
                    minLines: 3,
                    maxLines: 5,
                    maxLength: 1000,
                    autocorrect: false,
                    enableIMEPersonalizedLearning: false,
                    decoration: const InputDecoration(hintText: 'What were you trying to do?', counterText: ''),
                  ),
                  const SizedBox(height: 6),
                  const Text("Please don't include client names or contact details.", style: AppText.caption),
                  if (_problem != null) ...[
                    const SizedBox(height: 10),
                    Text(_problem!, style: const TextStyle(color: AppColors.crisis)),
                  ],
                ],
              ),
            ),
          ),
          Padding(
            padding: EdgeInsets.fromLTRB(20, 8, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
            child: FilledButton(
              key: const ValueKey('report-problem-send'),
              onPressed: _busy ? null : _send,
              child: Text(_busy ? 'Sending…' : 'Send to support'),
            ),
          ),
        ],
      ),
    );
  }
}
