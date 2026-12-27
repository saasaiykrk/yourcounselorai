import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/api/api_exceptions.dart';
import '../../core/growth/scripts.dart';
import '../../core/providers.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/surfaces.dart';
import 'growth_credits_card.dart';
import '../../core/support/report_problem.dart';

/// "Post texts" of the counsellor's own script, also after approval (owner, 26 Dec 2026): the caption, pinned
/// comment and keyword reply that go with the shared video and guide. Written by hand (free), or with AI (1 credit,
/// optional). The spoken words never change.
class PostTextsCard extends ConsumerStatefulWidget {
  const PostTextsCard({super.key, required this.script, required this.onScript});

  final GrowthScript script;
  final ValueChanged<GrowthScript> onScript;

  @override
  ConsumerState<PostTextsCard> createState() => _PostTextsCardState();
}

class _PostTextsCardState extends ConsumerState<PostTextsCard> {
  late final _caption = TextEditingController(text: widget.script.captionText);
  late final _pinned = TextEditingController(text: '${widget.script.script['pinned_comment'] ?? ''}');
  late final _dm = TextEditingController(text: '${widget.script.script['dm_reply'] ?? ''}');
  String? _busy; // 'ai' or 'save'
  String? _error;
  String? _done;

  @override
  void dispose() {
    for (final c in [_caption, _pinned, _dm]) {
      c.dispose();
    }
    super.dispose();
  }

  String _errorText(Object e) => switch (e) {
    _ when isGrowthPayment(e) => 'No credits left for the AI text. Nothing was charged.',
    IdentifiersDetected() => 'This looks like it has client details (a name, number or similar). Remove them.',
    BillingRefused(:final message) => message,
    NetworkProblem() => "Couldn't reach YourCounselor. Check your connection and try again.",
    _ => 'Something went wrong. Please try again.',
  };

  Future<void> _suggest() async {
    setState(() {
      _busy = 'ai';
      _error = null;
      _done = null;
    });
    try {
      final s = widget.script;
      final words = [for (final b in s.beats) '${b['spoken'] ?? ''}'.trim()].where((t) => t.isNotEmpty).join('\n\n');
      final out = await ref.read(growthRepositoryProvider).suggestOwnPost(title: s.title, text: words);
      if (!mounted) return;
      showCreditsUsed(context, ref, 1);
      setState(() {
        _caption.text = out.caption;
        _pinned.text = out.pinnedComment;
        _dm.text = out.dmReply;
        _done = 'Written with AI. Check them, change anything, then Save.';
      });
    } catch (e) {
      if (mounted) setState(() => _error = _errorText(e));
      if (mounted && isGrowthPayment(e)) await askForGrowthCredits(context, ref, e);
    } finally {
      if (mounted) setState(() => _busy = null);
    }
  }

  Future<void> _save() async {
    setState(() {
      _busy = 'save';
      _error = null;
      _done = null;
    });
    try {
      final s = await ref
          .read(growthRepositoryProvider)
          .setOwnPostTexts(widget.script.id, caption: _caption.text, pinnedComment: _pinned.text, dmReply: _dm.text);
      if (!mounted) return;
      setState(() => _done = 'Saved. They go with your video and guide when you share.');
      widget.onScript(s);
    } catch (e) {
      if (mounted) setState(() => _error = _errorText(e));
    } finally {
      if (mounted) setState(() => _busy = null);
    }
  }

  Widget _box(String key, TextEditingController c, String label, {int lines = 1, required int max}) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: TextField(
      key: ValueKey('pt-$key'),
      controller: c,
      enabled: _busy == null,
      minLines: lines,
      maxLines: lines + 5,
      maxLength: max,
      textCapitalization: TextCapitalization.sentences,
      decoration: InputDecoration(labelText: label, alignLabelWithHint: lines > 1),
    ),
  );

  @override
  Widget build(BuildContext context) => AppCard(
    key: const ValueKey('post-texts'),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Text('Post texts', style: AppText.label),
        const SizedBox(height: 4),
        const Text(
          'The words that go with your reel and guide: write them yourself, free. Your spoken words stay as they are.',
          style: AppText.caption,
        ),
        const SizedBox(height: 10),
        _box('caption', _caption, 'Caption', lines: 3, max: 2200),
        _box('pinned', _pinned, 'Pinned comment', max: 500),
        _box('dm', _dm, 'Reply to people who comment the keyword (also sent with the guide)', lines: 2, max: 1000),
        FilledButton(
          key: const ValueKey('pt-save'),
          onPressed: _busy == null ? _save : null,
          child: Text(_busy == 'save' ? 'Saving…' : 'Save'),
        ),
        const SizedBox(height: 6),
        TextButton.icon(
          key: const ValueKey('pt-ai'),
          icon: const Icon(Icons.auto_awesome_rounded, size: 18),
          onPressed: _busy == null ? _suggest : null,
          label: Text('Or write these with AI${costSuffix(ref.watch(growthCreditsProvider).value, 1)} (optional)'),
        ),
        if (_busy != null) const LinearProgressIndicator(),
        if (_done != null) Text(_done!, key: const ValueKey('pt-done'), style: AppText.caption),
        if (_error != null)
          Text(
            _error!,
            key: const ValueKey('pt-error'),
            style: const TextStyle(color: AppColors.crisis),
          ),
        if (_error != null) ReportProblemLink(screen: 'Caption and comments', error: _error!),
      ],
    ),
  );
}
