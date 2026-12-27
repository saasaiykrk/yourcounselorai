import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api/api_exceptions.dart';
import '../../core/growth/credits.dart';
import '../../core/growth/reel_studio.dart' show ReelCredits, reelClock;
import '../../core/growth/scripts.dart';
import '../../core/providers.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/surfaces.dart';
import 'growth_credits_card.dart';
import '../../core/support/report_problem.dart';

/// Growth Studio → Paste my own script (owner, 24 December 2026). The counsellor's own words, for Reels or any
/// other channel: free, no AI unless they ask for the post text (1 credit). The Ethics Guard only warns; client
/// details are still refused. Saved as a draft, then approved like any script (teleprompter, AI editor, Post kit).
class OwnScriptScreen extends ConsumerStatefulWidget {
  const OwnScriptScreen({super.key, this.script});

  /// A draft of the counsellor's own to change; null = a new one.
  final GrowthScript? script;

  static const maxText = 8000;

  @override
  ConsumerState<OwnScriptScreen> createState() => _OwnScriptScreenState();
}

class _OwnScriptScreenState extends ConsumerState<OwnScriptScreen> {
  late final _title = TextEditingController(text: widget.script?.title ?? '');
  late final _text = TextEditingController(text: widget.script == null ? '' : ownScriptText(widget.script!));
  late final _caption = TextEditingController(text: widget.script?.captionText ?? '');
  late final _keyword = TextEditingController(text: widget.script?.keyword ?? '');
  late final _pinned = TextEditingController(text: '${widget.script?.script['pinned_comment'] ?? ''}');
  late final _dm = TextEditingController(text: '${widget.script?.script['dm_reply'] ?? ''}');
  String? _busy;
  String? _error;

  @override
  void dispose() {
    for (final c in [_title, _text, _caption, _keyword, _pinned, _dm]) {
      c.dispose();
    }
    super.dispose();
  }

  String? get _problem {
    if (_title.text.trim().isEmpty) return 'Give your script a title.';
    if (_text.text.trim().isEmpty) return 'Paste your script.';
    final k = _keyword.text.trim();
    if (k.isNotEmpty && !RegExp(r'^[A-Za-z]{3,10}$').hasMatch(k)) {
      return 'The keyword is one word of 3 to 10 letters, e.g. CALM (or leave it empty).';
    }
    return null;
  }

  String _errorText(Object e) => switch (e) {
    _ when isGrowthPayment(e) => 'No Growth credits left for the AI text. Nothing was charged.',
    IdentifiersDetected() =>
      'This looks like it has client details (a name, number or similar). Remove them and try again.',
    BillingRefused(:final message) => message,
    NetworkProblem() => "Couldn't reach YourCounselor. Check your connection and try again.",
    _ => 'Something went wrong. Please try again.',
  };

  Future<void> _suggest() async {
    if (_title.text.trim().isEmpty || _text.text.trim().isEmpty) {
      setState(() => _error = 'Add a title and paste your script first.');
      return;
    }
    setState(() {
      _busy = 'ai';
      _error = null;
    });
    try {
      final s = await ref.read(growthRepositoryProvider).suggestOwnPost(title: _title.text, text: _text.text);
      if (!mounted) return;
      showCreditsUsed(context, ref, 1);
      setState(() {
        _caption.text = s.caption;
        _keyword.text = s.keyword;
        _pinned.text = s.pinnedComment;
        _dm.text = s.dmReply;
      });
    } catch (e) {
      if (mounted) setState(() => _error = _errorText(e));
      if (mounted && isGrowthPayment(e)) await askForGrowthCredits(context, ref, e);
    } finally {
      if (mounted) setState(() => _busy = null);
    }
  }

  Future<void> _save() async {
    final problem = _problem;
    if (problem != null) {
      setState(() => _error = problem);
      return;
    }
    if (!await ownFeaturesOpen(context, ref) || !mounted) return;
    setState(() {
      _busy = 'save';
      _error = null;
    });
    try {
      final s = await ref
          .read(growthRepositoryProvider)
          .saveOwnScript(
            id: widget.script?.id,
            title: _title.text,
            text: _text.text,
            caption: _caption.text,
            keyword: _keyword.text,
            pinnedComment: _pinned.text,
            dmReply: _dm.text,
          );
      if (!mounted) return;
      if (widget.script != null) {
        Navigator.of(context).pop(s);
      } else {
        context.pushReplacement('/growth/scripts/${s.id}');
      }
    } catch (e) {
      if (mounted) setState(() => _error = _errorText(e));
      if (mounted && isGrowthPayment(e)) await askForGrowthCredits(context, ref, e);
    } finally {
      if (mounted) setState(() => _busy = null);
    }
  }

  Widget _box(String key, TextEditingController c, String label, {int lines = 1, int? max, String? hint}) => Padding(
    padding: const EdgeInsets.only(bottom: 12),
    child: TextField(
      key: ValueKey('own-$key'),
      controller: c,
      enabled: _busy == null,
      minLines: lines,
      maxLines: lines == 1 ? 1 : lines + 6,
      maxLength: max,
      inputFormatters: key == 'keyword' ? [FilteringTextInputFormatter.allow(RegExp('[A-Za-z]'))] : null,
      textCapitalization: key == 'keyword' ? TextCapitalization.characters : TextCapitalization.sentences,
      decoration: InputDecoration(labelText: label, hintText: hint, alignLabelWithHint: lines > 1),
      onChanged: (_) => setState(() {}),
    ),
  );

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(widget.script == null ? 'Paste my own script' : 'Edit my script')),
    body: ListView(
      padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
      children: [
        const Text(
          'Your own words, for Reels or any other channel. Leave a blank line between parts: each part scrolls as '
          'one block on the teleprompter. Free.',
          style: AppText.small,
        ),
        const SizedBox(height: 16),
        _box('title', _title, 'Title', max: 120),
        _box('text', _text, 'Your script', lines: 8, max: OwnScriptScreen.maxText, hint: 'Paste or type it here'),
        if (_text.text.trim().isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: Text(
              ownScriptEstimate(_text.text, ref.watch(reelCreditsProvider).asData?.value),
              key: const ValueKey('own-estimate'),
              style: AppText.caption,
            ),
          ),
        // Owner, 26 Dec 2026: the keyword stays in view; a free guide needs it.
        _box('keyword', _keyword, 'Keyword people comment, e.g. CALM (needed for a free guide)', max: 10),
        // Owner, 25 Dec 2026: two boxes to start; the post's texts wait here, filled by hand or with AI.
        Material(
          type: MaterialType.transparency,
          child: ExpansionTile(
            key: const ValueKey('own-post'),
            tilePadding: EdgeInsets.zero,
            maintainState: true,
            initiallyExpanded: [_caption, _pinned, _dm].any((c) => c.text.trim().isNotEmpty),
            title: const Text('Add caption and comment reply (optional)', style: AppText.label),
            expandedCrossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              OutlinedButton.icon(
                key: const ValueKey('own-ai'),
                icon: _busy == 'ai'
                    ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                    : const Icon(Icons.auto_awesome_rounded, size: 18),
                onPressed: _busy == null ? _suggest : null,
                label: Text('Write these with AI${costSuffix(ref.watch(growthCreditsProvider).value, 1)}'),
              ),
              const SizedBox(height: 12),
              _box('caption', _caption, 'Caption', lines: 3, max: 2200),
              _box('pinned', _pinned, 'Pinned comment', lines: 1, max: 500),
              _box('dm', _dm, 'Reply to people who comment the keyword', lines: 2, max: 1000),
            ],
          ),
        ),
        const NoticeBanner(
          icon: Icons.info_outline_rounded,
          tone: Tone.neutral,
          text:
              'The Ethics Guard reads your words and shows tips; it never stops you. Client names, numbers or '
              'details are never allowed.',
        ),
        if (_error != null)
          Padding(
            padding: const EdgeInsets.only(top: 12),
            child: Text(
              _error!,
              key: const ValueKey('own-error'),
              style: const TextStyle(color: AppColors.crisis),
            ),
          ),
        if (_error != null) ReportProblemLink(screen: 'Own script', error: _error!),
        const SizedBox(height: 16),
        FilledButton(
          key: const ValueKey('own-save'),
          onPressed: _busy == null ? _save : null,
          child: _busy == 'save'
              ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2.4))
              : Text(widget.script == null ? 'Save script' : 'Save changes'),
        ),
      ],
    ),
  );
}

/// About how long the script takes to say (about 130 words a minute) and what an AI edit of that video would use.
/// Owner, 26 Dec 2026: own scripts are never stopped by length.
String ownScriptEstimate(String text, ReelCredits? credits) {
  final words = text.trim().split(RegExp(r'\s+')).where((w) => w.isNotEmpty).length;
  final seconds = (words / 130 * 60).roundToDouble();
  final time = 'About ${reelClock(seconds < 1 ? 1 : seconds)} to say';
  if (credits == null || !credits.pricing) return '$time.';
  return '$time · an AI edit of that video uses about ${creditsText(credits.needed(seconds))}.';
}
