import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api/api_exceptions.dart';
import '../../core/growth/reels.dart' show guideShareMessage;
import '../../core/growth/scripts.dart';
import '../../core/growth/keep_waiting.dart';
import '../../core/widgets/wait_panel.dart';
import '../../core/providers.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/surfaces.dart';
import 'growth_credits_card.dart';
import 'guide_pdf.dart';
import 'share_message.dart';
import 'reels/reel_workspace.dart' show scriptGuideProvider;
import '../../core/support/report_problem.dart';

/// The free guide for an approved script (2 pages, server: app/growth/handouts_api.py). Choose a type, look, angle
/// and language; make it; read and confirm "My take" (your own words); change the look or the booking line; open or
/// share the PDF, drawn each time with your current Brand Kit and booking page.
class FreeGuideCard extends ConsumerStatefulWidget {
  const FreeGuideCard({super.key, required this.script, this.onScript});

  final GrowthScript script;

  /// The script after its keyword was added here (own scripts), so the screen shows it.
  final ValueChanged<GrowthScript>? onScript;

  @override
  ConsumerState<FreeGuideCard> createState() => _FreeGuideCardState();
}

class _FreeGuideCardState extends ConsumerState<FreeGuideCard> {
  GrowthHandout? _guide;
  GuideOptions _options = GuideOptions.fallback;
  String? _type; // null = suggested for this topic
  String _look = 'clean';
  String _angle = 'howto';
  // Owner, 27 Dec 2026: the guide comes in the script's language (a Marathi script, a Marathi guide); English can
  // always be chosen instead.
  late String _language = _guideLanguage(widget.script.language, GuideOptions.fallback);
  bool _loading = true;
  bool _busy = false;
  bool _waiting = false; // the connection dropped; the server is still making the guide
  bool _making = false; // a guide is being made (the journey and cards show)
  String? _error;
  final _keyword = TextEditingController();

  @override
  void dispose() {
    _keyword.dispose();
    super.dispose();
  }

  /// Owner, 26 Dec 2026: an approved own script can't be edited, so its keyword is added right here.
  Future<void> _saveKeyword() async {
    final k = _keyword.text.trim().toUpperCase();
    if (!RegExp(r'^[A-Z]{3,10}$').hasMatch(k)) {
      setState(() => _error = 'The keyword is one word of 3 to 10 letters, e.g. CALM.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final s = await ref.read(growthRepositoryProvider).setOwnKeyword(widget.script.id, k);
      if (!mounted) return;
      setState(() => _busy = false);
      widget.onScript?.call(s);
    } catch (e) {
      if (mounted) {
        setState(() {
          _busy = false;
          _error = _message(e);
        });
      }
    }
  }

  @override
  void initState() {
    super.initState();
    _load();
  }

  /// [wanted] if guides can be made in it, else English.
  static String _guideLanguage(String wanted, GuideOptions options) =>
      options.languages.any((c) => c.id == wanted && c.available) ? wanted : 'en';

  Future<void> _load() async {
    final repo = ref.read(growthRepositoryProvider);
    try {
      final results = await Future.wait([repo.handouts(), repo.handoutOptions()]);
      if (!mounted) return;
      final all = results[0] as List<GrowthHandout>;
      setState(() {
        _options = results[1] as GuideOptions;
        _language = _guideLanguage(widget.script.language, _options);
        _guide = all.where((h) => h.scriptId == widget.script.id).firstOrNull;
        _loading = false;
      });
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  String _message(Object e) => switch (e) {
    IdentifiersDetected() => 'That looks like client details (a name, number or similar). Remove them.',
    _ when isGrowthPayment(e) => 'No free guide PDF or Growth credits left for this. Nothing was charged.',
    BillingRefused(:final message) => message,
    NetworkProblem() => "Couldn't reach YourCounselor. Check your connection and try again.",
    _ => 'Something went wrong. Please try again.',
  };

  Future<void> _run(Future<GrowthHandout?> Function() f, {int cost = 0}) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final g = await f();
      if (mounted && cost > 0) {
        showCreditsUsed(context, ref, cost);
      } else {
        ref.invalidate(growthCreditsProvider);
      }
      if (mounted && g != null) {
        setState(() => _guide = g);
        ref.invalidate(scriptGuideProvider(widget.script.id)); // the Reel workspace's "PDF ready"
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = _message(e);
          _busy = false; // no spinner behind the buy sheet
        });
      }
      if (mounted && isGrowthPayment(e)) await askForGrowthCredits(context, ref, e);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// The first guide and each new version: 1 credit (owner, 26 Dec 2026); a new version asks first.
  Future<void> _make({bool remake = false}) async {
    final cost = ref.read(growthCreditsProvider).value?.costs.guide ?? 1;
    if (remake && !await confirmCredits(context, ref, cost, what: 'A new version')) return;
    if (!mounted) return;
    final repo = ref.read(growthRepositoryProvider);
    final before = _guide?.updatedAt;
    setState(() => _making = true);
    await _run(
      () => keepWaiting<GrowthHandout?>(
        () => repo.handout(
          widget.script.id,
          remake: remake,
          type: _type,
          look: _look,
          angle: _angle,
          language: _language,
        ),
        // The connection dropped: the server may still be making it. Wait for this script's guide (a new version
        // is newer than the one shown).
        check: () async {
          final g = (await repo.handouts()).where((h) => h.scriptId == widget.script.id).firstOrNull;
          if (g == null) return null;
          if (!remake) return g;
          return before != null && g.updatedAt != null && g.updatedAt!.isAfter(before) ? g : null;
        },
        onWaiting: () {
          if (mounted) setState(() => _waiting = true);
        },
      ),
      cost: cost,
    );
    if (mounted) {
      setState(() {
        _waiting = false;
        _making = false;
      });
    }
  }

  Future<void> _open() async {
    final g = _guide!;
    // Asked before the busy spinner starts, so nothing spins behind the note.
    if (!g.responsibilityAgreed && !await confirmResponsibility(context, g)) return;
    if (!mounted) return;
    await _run(() => openGuidePdf(context, ref, g, agreed: true));
  }

  /// Owner, 26 Dec 2026: the PDF goes with a message (the script's keyword reply), changeable for this share.
  Future<void> _share() async {
    final g = _guide!;
    if (!g.responsibilityAgreed && !await confirmResponsibility(context, g)) return;
    if (!mounted) return;
    final booking = ref.read(brandKitProvider).value?.text('booking_url') ?? '';
    final message = await askShareMessage(
      context,
      initial: guideShareMessage(widget.script, bookingUrl: booking),
      what: 'free guide',
    );
    if (message == null || !mounted) return;
    await _run(() => shareGuidePdf(context, ref, g, message: message, agreed: true));
  }

  Future<void> _edit({
    required String title,
    required String initial,
    required int max,
    required String help,
    required Future<GrowthHandout> Function(String) save,
    bool allowEmpty = false,
  }) async {
    final text = await showDialog<String>(
      context: context,
      builder: (_) => _TextDialog(title: title, initial: initial, max: max, help: help),
    );
    if (text == null || (text.isEmpty && !allowEmpty)) return;
    await _run(() => save(text));
  }

  Widget _dropdown(
    String key,
    String label,
    List<GuideChoice> items,
    String? value,
    ValueChanged<String?> onChanged, {
    String? nullLabel,
  }) => DropdownButtonFormField<String?>(
    key: ValueKey(key),
    initialValue: value,
    isExpanded: true,
    decoration: InputDecoration(labelText: label, isDense: true),
    items: [
      if (nullLabel != null) DropdownMenuItem<String?>(value: null, child: Text(nullLabel)),
      for (final c in items)
        DropdownMenuItem<String?>(
          value: c.id,
          enabled: c.available,
          child: Text(
            c.available ? c.name : '${c.name} (coming soon)',
            style: c.available ? null : const TextStyle(color: AppColors.muted),
          ),
        ),
    ],
    onChanged: _busy ? null : onChanged,
  );

  List<Widget> _choices() => [
    _dropdown(
      'fg-type',
      'Guide type',
      _options.types,
      _type,
      (v) => setState(() => _type = v),
      nullLabel: 'Suggested for this topic',
    ),
    const SizedBox(height: 10),
    Row(
      children: [
        Expanded(child: _dropdown('fg-look', 'Look', _options.looks, _look, (v) => setState(() => _look = v!))),
        const SizedBox(width: 10),
        Expanded(
          child: _dropdown(
            'fg-language',
            'Language',
            _languageChoices(),
            _language,
            (v) => setState(() => _language = v!),
          ),
        ),
      ],
    ),
    const SizedBox(height: 10),
    _dropdown('fg-angle', 'How it is told', _options.angles, _angle, (v) => setState(() => _angle = v!)),
  ];

  /// The script's language, English, and the other languages in their Brand Kit (they approve every guide, so it
  /// has to be a language they read), in the server's order.
  List<GuideChoice> _languageChoices() {
    final kit = ref.watch(brandKitProvider).value?.list('languages') ?? const <String>[];
    final keep = {
      widget.script.language,
      'en',
      _language,
      ...(kit.isEmpty ? const ['hi', 'hinglish'] : kit),
    };
    return [
      for (final c in _options.languages)
        if (keep.contains(c.id)) c,
    ];
  }

  String _name(List<GuideChoice> list, String id) => list.where((c) => c.id == id).firstOrNull?.name ?? id;

  @override
  Widget build(BuildContext context) {
    final g = _guide;
    final credits = ref.watch(growthCreditsProvider).value;
    final cost = costSuffix(credits, credits?.costs.guide ?? 1);
    return AppCard(
      key: const ValueKey('fg-card'),
      color: AppColors.lavender,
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
          else if (g == null && widget.script.own && widget.script.keyword.isEmpty)
            // Owner, 26 Dec 2026: own scripts get guides too; the PDF says "you commented KEYWORD", so it needs one.
            Column(
              key: const ValueKey('fg-keyword-first'),
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text(
                  'A free guide goes to people who comment a keyword under your reel. Add one word to make it:',
                  style: AppText.small,
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        key: const ValueKey('fg-keyword'),
                        controller: _keyword,
                        enabled: !_busy,
                        maxLength: 10,
                        textCapitalization: TextCapitalization.characters,
                        inputFormatters: [FilteringTextInputFormatter.allow(RegExp('[A-Za-z]'))],
                        decoration: const InputDecoration(labelText: 'Keyword, e.g. CALM', counterText: ''),
                      ),
                    ),
                    const SizedBox(width: 8),
                    FilledButton(
                      key: const ValueKey('fg-keyword-save'),
                      onPressed: _busy ? null : _saveKeyword,
                      child: const Text('Add'),
                    ),
                  ],
                ),
              ],
            )
          else if (g == null) ...[
            Text(
              widget.script.own
                  ? 'A 2-page guide for people who comment "${widget.script.keyword}": built on the main points of '
                        'your own script, with a tool they can use, your own words and your booking box. Takes about '
                        'a minute.'
                  : 'A 2-page guide for people who comment "${widget.script.keyword}": built on your Reel\'s 4 '
                        'points, with a tool they can use, your own words and your booking box. Takes about a minute.',
              style: AppText.small,
            ),
            // Owner, 25 Dec 2026: one button with the suggested settings; the choices wait under "Change style".
            Material(
              type: MaterialType.transparency,
              child: ExpansionTile(
                key: const ValueKey('fg-style'),
                tilePadding: EdgeInsets.zero,
                maintainState: true,
                title: const Text('Change style (optional)', style: AppText.small),
                childrenPadding: const EdgeInsets.only(bottom: 8),
                children: _choices(),
              ),
            ),
            const SizedBox(height: 4),
            FilledButton.icon(
              key: const ValueKey('fg-make'),
              icon: const Icon(Icons.auto_awesome_rounded, size: 18),
              onPressed: _busy ? null : _make,
              label: Text('Make my free guide$cost'),
            ),
          ] else ...[
            Text(g.title, key: const ValueKey('fg-title'), style: AppText.sectionTitle),
            const SizedBox(height: 2),
            Text(g.promise, style: AppText.smallMuted),
            const SizedBox(height: 6),
            Text(
              '${_name(_options.types, g.type)} · ${_name(_options.languages, g.language)} · ${g.pages} pages'
              '${g.scoreAverage == null ? '' : ' · Score ${g.scoreAverage!.toStringAsFixed(1)}'}',
              style: AppText.caption,
            ),
            const SizedBox(height: 10),
            AppCard(
              key: const ValueKey('fg-take-card'),
              padding: const EdgeInsets.all(12),
              borderColor: AppColors.line,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('My take (in your words; edit it if you like)', style: AppText.caption),
                  const SizedBox(height: 4),
                  Text(g.myTake, key: const ValueKey('fg-take'), style: AppText.small),
                  Wrap(
                    spacing: 4,
                    children: [
                      TextButton(
                        key: const ValueKey('fg-take-edit'),
                        onPressed: _busy
                            ? null
                            : () => _edit(
                                title: 'My take',
                                initial: g.myTake,
                                max: 260,
                                help: 'Your own words on page 2, with your photo. General experience only, never a client.',
                                save: (t) => ref.read(growthRepositoryProvider).setHandoutTake(g.id, t),
                              ),
                        child: const Text('Edit'),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 10),
            const Text('Look', style: AppText.caption),
            Wrap(
              spacing: 6,
              children: [
                for (final l in _options.looks)
                  ChoiceChip(
                    key: ValueKey('fg-look-${l.id}'),
                    label: Text(l.name),
                    selected: g.look == l.id,
                    onSelected: _busy
                        ? null
                        : (_) => _run(() => ref.read(growthRepositoryProvider).setHandoutLook(g.id, l.id)),
                  ),
              ],
            ),
            const SizedBox(height: 8),
            AppCard(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    g.messageEdited ? 'Booking box line (this guide)' : 'Booking box line (your default)',
                    style: AppText.caption,
                  ),
                  const SizedBox(height: 4),
                  Text(
                    g.message.isEmpty ? 'Want to talk it through? I\'m here.' : g.message,
                    key: const ValueKey('fg-message'),
                    style: AppText.small,
                  ),
                  Wrap(
                    spacing: 4,
                    children: [
                      TextButton(
                        key: const ValueKey('fg-message-edit'),
                        onPressed: _busy
                            ? null
                            : () => _edit(
                                title: 'Line in the booking box',
                                initial: g.message,
                                max: 220,
                                help: 'No client details, no promises about results.',
                                save: (t) => ref.read(growthRepositoryProvider).setHandoutMessage(g.id, t),
                              ),
                        child: const Text('Change'),
                      ),
                      if (g.messageEdited)
                        TextButton(
                          key: const ValueKey('fg-message-reset'),
                          onPressed: _busy
                              ? null
                              : () => _run(() => ref.read(growthRepositoryProvider).setHandoutMessage(g.id, '')),
                          child: const Text('Use my default'),
                        ),
                    ],
                  ),
                  const Text(
                    'Your name, details, session offer and booking page come from your Brand Kit and update on every '
                    'guide.',
                    style: AppText.caption,
                  ),
                ],
              ),
            ),
            if (g.references.isNotEmpty) ...[
              const SizedBox(height: 10),
              NoticeBanner(
                key: const ValueKey('fg-references'),
                icon: Icons.fact_check_outlined,
                tone: Tone.check,
                text:
                    'Check each source before you share (AI can get these wrong). If one is wrong, make the guide '
                    'again.\n• ${g.references.join('\n• ')}',
              ),
            ],
            const SizedBox(height: 10),
            FilledButton.icon(
              key: const ValueKey('fg-share'),
              icon: const Icon(Icons.ios_share_rounded, size: 18),
              onPressed: _busy ? null : _share,
              label: const Text('Share PDF with a message'),
            ),
            const SizedBox(height: 6),
            OutlinedButton.icon(
              key: const ValueKey('fg-open'),
              icon: const Icon(Icons.picture_as_pdf_outlined, size: 18),
              onPressed: _busy ? null : _open,
              label: const Text('Open PDF'),
            ),
            const SizedBox(height: 8),
            Material(
              type: MaterialType.transparency,
              child: ExpansionTile(
                key: const ValueKey('fg-remake-panel'),
                tilePadding: EdgeInsets.zero,
                title: Text(
                  cost.isEmpty ? 'Want a different version?' : 'Want a different version? (uses 1 credit)',
                  style: AppText.small,
                ),
                children: [
                  ..._choices(),
                  const SizedBox(height: 10),
                  Align(
                    alignment: Alignment.centerLeft,
                    child: OutlinedButton(
                      key: const ValueKey('fg-remake'),
                      onPressed: _busy ? null : () => _make(remake: true),
                      child: Text('Make a new version$cost'),
                    ),
                  ),
                ],
              ),
            ),
          ],
          if (_busy && _waiting)
            const Padding(
              padding: EdgeInsets.only(top: 10),
              child: Text(
                'Still making your guide. This can take a few minutes. You can leave this screen: the guide will be '
                'here when you come back.',
                key: ValueKey('fg-waiting'),
                style: AppText.caption,
              ),
            ),
          if (_busy && _making)
            Padding(
              padding: const EdgeInsets.only(top: 14),
              child: WaitPanel(
                title: 'MAKING YOUR FREE GUIDE',
                stops: kGuideStops,
                current: 1,
                timeNote: 'Usually about a minute',
                cards: true,
                onUseTopic: (name) => context.push('/growth/own-topic', extra: name),
              ),
            )
          else if (_busy)
            const Padding(padding: EdgeInsets.only(top: 10), child: LinearProgressIndicator()),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(
                _error!,
                key: const ValueKey('fg-error'),
                style: const TextStyle(color: AppColors.crisis),
              ),
            ),
          if (_error != null) ReportProblemLink(screen: 'Free guide', error: _error!),
        ],
      ),
    );
  }
}

class _TextDialog extends StatefulWidget {
  const _TextDialog({required this.title, required this.initial, required this.max, required this.help});

  final String title;
  final String initial;
  final int max;
  final String help;

  @override
  State<_TextDialog> createState() => _TextDialogState();
}

class _TextDialogState extends State<_TextDialog> {
  late final _controller = TextEditingController(text: widget.initial);

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(widget.title),
    content: TextField(
      key: const ValueKey('fg-text-field'),
      controller: _controller,
      maxLines: 4,
      maxLength: widget.max,
      decoration: InputDecoration(helperText: widget.help, helperMaxLines: 2),
    ),
    actions: [
      TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
      FilledButton(
        key: const ValueKey('fg-text-save'),
        onPressed: () => Navigator.pop(context, _controller.text.trim()),
        child: const Text('Save'),
      ),
    ],
  );
}
