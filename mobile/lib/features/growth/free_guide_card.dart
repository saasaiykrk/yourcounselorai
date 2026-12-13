import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/api/api_exceptions.dart';
import '../../core/growth/scripts.dart';
import '../../core/providers.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/surfaces.dart';
import '../consult/report_pdf.dart' show reportPdfExporterProvider;

/// The free guide ("Mind Manual", 3 pages) for an approved script: make it, check its references, open or share the
/// PDF, or make it again. The PDF is drawn by the server each time, in YourCounselor colours.
class FreeGuideCard extends ConsumerStatefulWidget {
  const FreeGuideCard({super.key, required this.script});

  final GrowthScript script;

  @override
  ConsumerState<FreeGuideCard> createState() => _FreeGuideCardState();
}

class _FreeGuideCardState extends ConsumerState<FreeGuideCard> {
  GrowthHandout? _guide;
  bool _loading = true;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final all = await ref.read(growthRepositoryProvider).handouts();
      if (!mounted) return;
      setState(() {
        _guide = all.where((h) => h.scriptId == widget.script.id).firstOrNull;
        _loading = false;
      });
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  String _message(Object e) => switch (e) {
    IdentifiersDetected() => 'Your message looks like it has client details (a name, number or similar). Remove them.',
    BillingRefused(:final message) => message,
    NetworkProblem() => "Couldn't reach YourCounselor. Check your connection and try again.",
    _ => 'Something went wrong. Please try again.',
  };

  Future<void> _make({bool remake = false}) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final g = await ref.read(growthRepositoryProvider).handout(widget.script.id, remake: remake);
      if (mounted) setState(() => _guide = g);
    } catch (e) {
      if (mounted) setState(() => _error = _message(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _open() async {
    final g = _guide!;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final bytes = await ref.read(growthRepositoryProvider).handoutPdf(g.id);
      await ref.read(reportPdfExporterProvider)(bytes, '${g.keyword}-free-guide.pdf');
    } catch (e) {
      if (mounted) setState(() => _error = _message(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _saveMessage(String text) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final g = await ref.read(growthRepositoryProvider).setHandoutMessage(_guide!.id, text);
      if (mounted) setState(() => _guide = g);
    } catch (e) {
      if (mounted) setState(() => _error = _message(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _editMessage() async {
    final text = await showDialog<String>(
      context: context,
      builder: (_) => _MessageDialog(initial: _guide!.message),
    );
    if (text != null && text.isNotEmpty) await _saveMessage(text);
  }

  @override
  Widget build(BuildContext context) {
    final g = _guide;
    return AppCard(
      key: const ValueKey('fg-card'),
      color: AppColors.lavender,
      borderColor: AppColors.line,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(Icons.menu_book_rounded, color: AppColors.deepPurple),
              SizedBox(width: 8),
              Text('Free guide', style: AppText.label),
            ],
          ),
          const SizedBox(height: 6),
          if (_loading)
            const LinearProgressIndicator()
          else if (g == null) ...[
            Text(
              'A 3-page guide for people who comment "${widget.script.keyword}": the 4 points from your Reel, '
              'the science, a tool to use and your next-step links. Takes about a minute.',
              style: AppText.small,
            ),
            const SizedBox(height: 10),
            FilledButton.icon(
              key: const ValueKey('fg-make'),
              icon: const Icon(Icons.auto_awesome_rounded, size: 18),
              onPressed: _busy ? null : _make,
              label: const Text('Make my free guide'),
            ),
          ] else ...[
            Text(g.title, key: const ValueKey('fg-title'), style: AppText.sectionTitle),
            const SizedBox(height: 2),
            Text(g.promise, style: AppText.smallMuted),
            const SizedBox(height: 6),
            Text(
              '${g.pages} pages${g.scoreAverage == null ? '' : ' · Score ${g.scoreAverage!.toStringAsFixed(1)}'}',
              style: AppText.caption,
            ),
            if (g.references.isNotEmpty) ...[
              const SizedBox(height: 10),
              NoticeBanner(
                key: const ValueKey('fg-references'),
                icon: Icons.fact_check_outlined,
                tone: Tone.check,
                text:
                    'Check each research reference before you share (AI can get these wrong). '
                    'If one is wrong, make the guide again.\n• ${g.references.join('\n• ')}',
              ),
            ],
            const SizedBox(height: 10),
            AppCard(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    g.messageEdited ? 'Your message on this guide' : 'Your message (your default)',
                    style: AppText.caption,
                  ),
                  const SizedBox(height: 4),
                  Text(g.message, key: const ValueKey('fg-message'), style: AppText.small),
                  Wrap(
                    spacing: 4,
                    children: [
                      TextButton(
                        key: const ValueKey('fg-message-edit'),
                        onPressed: _busy ? null : _editMessage,
                        child: const Text('Change'),
                      ),
                      if (g.messageEdited)
                        TextButton(
                          key: const ValueKey('fg-message-reset'),
                          onPressed: _busy ? null : () => _saveMessage(''),
                          child: const Text('Use my default'),
                        ),
                    ],
                  ),
                  const Text(
                    'Your name, WhatsApp number and links come from your Brand Kit and update on every guide.',
                    style: AppText.caption,
                  ),
                ],
              ),
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: FilledButton.icon(
                    key: const ValueKey('fg-open'),
                    icon: const Icon(Icons.picture_as_pdf_outlined, size: 18),
                    onPressed: _busy ? null : _open,
                    label: const Text('Open or share PDF'),
                  ),
                ),
                const SizedBox(width: 8),
                OutlinedButton(
                  key: const ValueKey('fg-remake'),
                  onPressed: _busy ? null : () => _make(remake: true),
                  child: const Text('Make again'),
                ),
              ],
            ),
          ],
          if (_busy) const Padding(padding: EdgeInsets.only(top: 10), child: LinearProgressIndicator()),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(
                _error!,
                key: const ValueKey('fg-error'),
                style: const TextStyle(color: AppColors.crisis),
              ),
            ),
        ],
      ),
    );
  }
}

class _MessageDialog extends StatefulWidget {
  const _MessageDialog({required this.initial});

  final String initial;

  @override
  State<_MessageDialog> createState() => _MessageDialogState();
}

class _MessageDialogState extends State<_MessageDialog> {
  late final _controller = TextEditingController(text: widget.initial);

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Your message on this guide'),
    content: TextField(
      key: const ValueKey('fg-message-field'),
      controller: _controller,
      maxLines: 4,
      maxLength: 220,
      decoration: const InputDecoration(
        helperText: 'Printed in "Your next step". No client details, no promises about results.',
        helperMaxLines: 2,
      ),
    ),
    actions: [
      TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
      FilledButton(
        key: const ValueKey('fg-message-save'),
        onPressed: () => Navigator.pop(context, _controller.text.trim()),
        child: const Text('Save'),
      ),
    ],
  );
}
