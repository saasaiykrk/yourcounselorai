import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/widgets/wait_panel.dart';
import '../../core/api/api_exceptions.dart';
import '../../core/growth/brand_kit.dart';
import '../../core/growth/keep_waiting.dart';
import '../../core/growth/languages.dart';
import '../../core/growth/scripts.dart';
import '../../core/growth/topics.dart';
import '../../core/providers.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/surfaces.dart';
import 'growth_credits_card.dart';
import 'free_guide_card.dart';
import 'post_texts_card.dart';
import 'guard_banner.dart';
import 'own_script_screen.dart';
import 'reels/reel_workspace.dart';
import '../../core/support/report_problem.dart';

const hookNames = {
  'trending_news': 'Trending news',
  'storytelling': 'Storytelling',
  'retention': 'Retention',
  'challenge': 'Challenge',
  'shocking': 'Shocking',
  'shock_curiosity': 'Shock + curiosity',
  'hppc': 'HPPC',
};

String _errorText(Object e) => switch (e) {
  _ when isGrowthPayment(e) => "No free script or Growth credits left. Nothing was charged.",
  IdentifiersDetected() =>
    'Your line looks like it has client details (a name, number or similar). Remove them and try again.',
  BillingRefused(:final message) => message,
  NetworkProblem() => "Couldn't reach YourCounselor. Check your connection and try again.",
  _ => "Something went wrong. Please try again.",
};

/// Write a script for a confirmed topic: language, hook style, an optional personal line, length.
class ScriptSetupScreen extends ConsumerStatefulWidget {
  const ScriptSetupScreen({super.key, required this.topic});

  final GrowthTopic topic;

  @override
  ConsumerState<ScriptSetupScreen> createState() => _ScriptSetupScreenState();
}

class _ScriptSetupScreenState extends ConsumerState<ScriptSetupScreen> {
  final _line = TextEditingController();
  String? _language;
  late String _hook = widget.topic.suggestedHook ?? widget.topic.hookFamilies.first;
  double _length = 40;
  bool _busy = false;
  bool _waiting = false; // the connection dropped; the server is still writing the script
  String? _error;

  @override
  void dispose() {
    _line.dispose();
    super.dispose();
  }

  Future<void> _write(List<String> languages) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final repo = ref.read(growthRepositoryProvider);
      final own = widget.topic.own;
      // If the connection drops while it's being written, the server goes on and saves it: wait for it.
      final known = await repo.scripts().then((l) => {for (final s in l) s.id}, onError: (_) => <String>{});
      final started = DateTime.now().subtract(const Duration(minutes: 2));
      final s = await keepWaiting<GrowthScript>(
        () => _start(repo, own, languages),
        check: () async => (await repo.scripts())
            .where(
              (s) =>
                  !known.contains(s.id) &&
                  s.topicId == widget.topic.id &&
                  (s.createdAt == null || s.createdAt!.isAfter(started)),
            )
            .firstOrNull,
        onWaiting: () {
          if (mounted) setState(() => _waiting = true);
        },
      );
      if (!mounted) return;
      showCreditsUsed(context, ref, 1);
      context.pushReplacement('/growth/scripts/${s.id}');
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = _errorText(e);
          _busy = false; // no spinner behind the buy sheet
          _waiting = false;
        });
      }
      if (mounted && isGrowthPayment(e)) await askForGrowthCredits(context, ref, e);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<GrowthScript> _start(GrowthRepository repo, Map<String, dynamic>? own, List<String> languages) => own != null
      ? repo.createOwnTopicScript(
          ownTopic: own,
          language: _language ?? languages.first,
          hookFamily: _hook,
          personalLine: _line.text,
          lengthSeconds: _length.round(),
        )
      : repo.createScript(
          topicId: widget.topic.id,
          language: _language ?? languages.first,
          hookFamily: _hook,
          personalLine: _line.text,
          lengthSeconds: _length.round(),
        );

  @override
  Widget build(BuildContext context) {
    final kit = ref.watch(brandKitProvider).value;
    final mine = kit?.list('languages') ?? const <String>[];
    final topicLanguages = widget.topic.languages.isEmpty ? const ['en'] : widget.topic.languages;
    // Owner, 25 Dec 2026: all 16 languages, the Brand Kit's own first (the default), then the topic's, then the rest.
    final all = [for (final l in scriptLanguages) l.id];
    final languages = <String>{
      for (final l in mine)
        if (all.contains(l)) l,
      ...topicLanguages,
      ...all,
    }.toList();
    final t = widget.topic;
    return Scaffold(
      appBar: AppBar(title: const Text('Write a reel script')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
        children: [
          Text(t.title, style: AppText.sectionTitle),
          const SizedBox(height: 14),
          const Text('Language', style: AppText.label),
          const SizedBox(height: 2),
          const Text(
            "Your Brand Kit's language is chosen first. You can pick another one for this script.",
            style: AppText.caption,
          ),
          const SizedBox(height: 6),
          DropdownButtonFormField<String>(
            key: const ValueKey('script-lang'),
            initialValue: _language ?? languages.first,
            isExpanded: true,
            items: [
              for (final l in languages)
                DropdownMenuItem(value: l, key: ValueKey('script-lang-$l'), child: Text(languageLabel(l))),
            ],
            onChanged: _busy ? null : (l) => setState(() => _language = l),
          ),
          if (!coreLanguages.contains(_language ?? languages.first))
            const Padding(
              padding: EdgeInsets.only(top: 6),
              child: Text(
                'Captions and the free guide come in this language too. "Keywords only" captions stay in '
                'English, Hindi or Hinglish for now.',
                key: ValueKey('script-lang-note'),
                style: AppText.caption,
              ),
            ),
          const SizedBox(height: 14),
          const Text('Hook style', style: AppText.label),
          const SizedBox(height: 6),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final h in t.hookFamilies)
                ChoiceChip(
                  key: ValueKey('script-hook-$h'),
                  label: Text(hookNames[h] ?? h),
                  selected: _hook == h,
                  onSelected: (_) => setState(() => _hook = h),
                ),
            ],
          ),
          const SizedBox(height: 14),
          TextField(
            key: const ValueKey('script-line'),
            controller: _line,
            maxLength: 300,
            maxLines: 3,
            decoration: InputDecoration(
              labelText: t.askPersonalLine ? 'Your own line (recommended)' : 'Your own line (optional)',
              hintText: 'In one line: what do you most often see about this in your work?',
              helperText: 'No client details. It makes the reel sound like you.',
            ),
          ),
          const SizedBox(height: 8),
          Text('Length: about ${_length.round()} seconds', style: AppText.label),
          Slider(
            value: _length,
            min: 30,
            max: 50,
            divisions: 4,
            label: '${_length.round()} s',
            onChanged: _busy ? null : (v) => setState(() => _length = v),
          ),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text(
                _error!,
                key: const ValueKey('script-error'),
                style: const TextStyle(color: AppColors.crisis),
              ),
            ),
          if (_error != null) ReportProblemLink(screen: 'AI scripts: write', error: _error!),
          FilledButton(
            key: const ValueKey('script-write'),
            onPressed: _busy || languages.isEmpty ? null : () => _write(languages),
            child: Text(
              _busy
                  ? 'Writing… this can take a minute'
                  : 'Write script${costSuffix(ref.watch(growthCreditsProvider).value, 1)}',
            ),
          ),
          if (_busy && _waiting)
            const Padding(
              padding: EdgeInsets.only(top: 12),
              child: Text(
                'Still writing your script. This can take a few minutes. You can leave this screen: it will be in '
                'My scripts when it is ready.',
                key: ValueKey('script-waiting'),
                style: AppText.caption,
              ),
            ),
          if (_busy)
            Padding(
              padding: const EdgeInsets.only(top: 14),
              child: WaitPanel(
                title: 'WRITING YOUR SCRIPT',
                stops: kScriptStops,
                current: 1,
                timeNote: 'Usually under a minute',
                onUseTopic: (name) => context.push('/growth/own-topic', extra: name),
              ),
            ),
        ],
      ),
    );
  }
}

/// One script: choose the hook, edit the lines, copy the caption, approve.
class ScriptScreen extends ConsumerStatefulWidget {
  const ScriptScreen({super.key, required this.id});

  final String id;

  @override
  ConsumerState<ScriptScreen> createState() => _ScriptScreenState();
}

class _ScriptScreenState extends ConsumerState<ScriptScreen> {
  final _sayKey = GlobalKey();
  GrowthScript? _s;
  bool _guideAnyway = false;
  Object? _loadError;
  bool _busy = false;
  String? _error;
  int _hook = 0;
  final Map<String, TextEditingController> _c = {};
  final Set<String> _dismissed = {};
  bool _dirty = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    for (final c in _c.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _load() async {
    try {
      _set(await ref.read(growthRepositoryProvider).script(widget.id));
    } catch (e) {
      if (mounted) setState(() => _loadError = e);
    }
  }

  void _set(GrowthScript s) {
    if (!mounted) return;
    for (final c in _c.values) {
      c.dispose();
    }
    _c
      ..clear()
      ..addAll({
        for (final (i, b) in s.beats.indexed)
          'beat$i': TextEditingController(text: pointsOnNewLines('${b['spoken'] ?? ''}')),
        'first_line': TextEditingController(text: '${s.caption['first_line'] ?? ''}'),
        'body': TextEditingController(text: '${s.caption['body'] ?? ''}'),
        'pinned_comment': TextEditingController(text: '${s.script['pinned_comment'] ?? ''}'),
        'dm_reply': TextEditingController(text: '${s.script['dm_reply'] ?? ''}'),
        'end_card': TextEditingController(text: '${s.script['end_card'] ?? ''}'),
      });
    for (final c in _c.values) {
      c.addListener(() {
        if (!_dirty) setState(() => _dirty = true);
      });
    }
    setState(() {
      _s = s;
      _hook = 0;
      _dirty = false;
    });
  }

  Map<String, dynamic> _edits() {
    final s = _s!;
    final hooks = [...s.hooks];
    if (_hook > 0 && _hook < hooks.length) hooks.insert(0, hooks.removeAt(_hook));
    return {
      'hooks': hooks,
      'beats': [
        for (final (i, _) in s.beats.indexed) {'spoken': i == 0 && _hook > 0 ? hooks.first : _c['beat$i']!.text},
      ],
      'caption': {'first_line': _c['first_line']!.text, 'body': _c['body']!.text},
      'pinned_comment': _c['pinned_comment']!.text,
      'dm_reply': _c['dm_reply']!.text,
      'end_card': _c['end_card']!.text,
    };
  }

  Future<void> _act(Future<GrowthScript> Function() action, {bool replace = false, int cost = 0}) async {
    if (cost > 0 && !await confirmCredits(context, ref, cost, what: 'A remake')) return;
    if (!mounted) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final s = await action();
      if (!mounted) return;
      if (cost > 0) {
        showCreditsUsed(context, ref, cost);
      } else {
        ref.invalidate(growthCreditsProvider);
      }
      if (replace && s.id != widget.id) {
        context.pushReplacement('/growth/scripts/${s.id}');
        return;
      }
      _set(s);
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = _errorText(e);
          _busy = false; // no spinner behind the buy sheet
        });
      }
      if (mounted && isGrowthPayment(e)) await askForGrowthCredits(context, ref, e);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _copy(String text, String what) {
    Clipboard.setData(ClipboardData(text: text));
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$what copied')));
  }

  Widget _field(String key, String label, {int maxLines = 3, bool copy = false}) => Padding(
    padding: const EdgeInsets.only(bottom: 12),
    child: TextField(
      key: ValueKey('sc-$key'),
      controller: _c[key],
      enabled: !_s!.approved && !_busy,
      minLines: 1,
      maxLines: maxLines,
      decoration: InputDecoration(
        labelText: label,
        suffixIcon: copy
            ? IconButton(
                icon: const Icon(Icons.copy_rounded, size: 18),
                tooltip: 'Copy',
                onPressed: () => _copy(_c[key]!.text, label),
              )
            : null,
      ),
    ),
  );

  List<Widget> _hookPart(GrowthScript s) => [
    const Text('Hook (first 2 seconds)', style: AppText.label),
    if (s.approved)
      Padding(
        padding: const EdgeInsets.symmetric(vertical: 8),
        child: Text(
          s.hooks.isEmpty ? '' : s.hooks[_hook.clamp(0, s.hooks.length - 1)],
          key: const ValueKey('sc-hook-chosen'),
          style: AppText.small,
        ),
      )
    else
      RadioGroup<int>(
        groupValue: _hook,
        onChanged: (v) => setState(() {
          _hook = v ?? 0;
          _dirty = true;
        }),
        child: Column(
          children: [
            for (final (i, h) in s.hooks.indexed)
              RadioListTile<int>(
                key: ValueKey('sc-hook-$i'),
                contentPadding: EdgeInsets.zero,
                value: i,
                title: Text(h, style: AppText.small),
                subtitle: i == 0 ? const Text('Recommended', style: AppText.caption) : null,
              ),
          ],
        ),
      ),
    const SizedBox(height: 8),
  ];

  List<Widget> _sayPart(GrowthScript s) => [
    Text('What you say', key: _sayKey, style: AppText.label),
    const SizedBox(height: 8),
    for (final (i, b) in s.beats.indexed) ...[
      Text(
        '${const {'H': 'Hook', 'P1': 'Proof', 'P2': 'The 4 points', 'C': 'Call to action'}[b['beat']] ?? b['beat']}'
        ' · ${b['seconds'] ?? ''} · on screen: ${b['onscreen'] ?? ''}',
        style: AppText.caption,
      ),
      const SizedBox(height: 4),
      _field('beat$i', 'Spoken', maxLines: 5),
    ],
  ];

  List<Widget> _postPart(GrowthScript s) => [
    const Text('Caption', style: AppText.label),
    const SizedBox(height: 8),
    _field('first_line', 'First line (with the keyword)', maxLines: 2),
    _field('body', 'Body', maxLines: 5),
    Align(
      alignment: Alignment.centerLeft,
      child: TextButton.icon(
        key: const ValueKey('sc-copy-caption'),
        icon: const Icon(Icons.copy_rounded, size: 18),
        label: const Text('Copy whole caption'),
        onPressed: () => _copy(s.captionText, 'Caption'),
      ),
    ),
    _field('pinned_comment', 'Pinned comment', copy: true),
    _field('dm_reply', 'Reply to people who comment the keyword', maxLines: 4, copy: true),
    _field('end_card', 'End card', maxLines: 2),
  ];

  @override
  Widget build(BuildContext context) {
    final s = _s;
    final credits = ref.watch(growthCreditsProvider).value;
    if (s == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('Reel script')),
        body: Center(
          child: _loadError == null
              ? const CircularProgressIndicator()
              : TextButton(onPressed: _load, child: Text("${_errorText(_loadError!)} Retry")),
        ),
      );
    }
    if (s.own) return _ownScaffold(s);
    return Scaffold(
      appBar: AppBar(title: Text(s.approved ? 'Approved script' : 'Reel script')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
        children: [
          Text(s.title, style: AppText.sectionTitle),
          const SizedBox(height: 8),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              _Pill(hookNames[s.hookFamily] ?? s.hookFamily),
              _Pill(languageNames[s.language] ?? s.language),
              _Pill('~${s.estimatedSeconds} s'),
              _Pill('Keyword: ${s.keyword}', tone: Tone.brand),
              if (s.scoreAverage != null)
                _Pill('Score ${s.scoreAverage!.toStringAsFixed(1)}', tone: s.scorePass ? Tone.brand : Tone.check),
            ],
          ),
          const SizedBox(height: 12),
          if (s.meaningEn.isNotEmpty) ...[
            Card(
              margin: EdgeInsets.zero,
              child: ExpansionTile(
                key: const ValueKey('script-meaning'),
                title: const Text('English meaning'),
                subtitle: const Text('What this script says, to check it'),
                childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                children: [Text(s.meaningEn)],
              ),
            ),
            const SizedBox(height: 12),
          ],
          ReelWorkspaceCard(
            script: s,
            onEditScript: () {
              final c = _sayKey.currentContext;
              if (c != null) Scrollable.ensureVisible(c, duration: const Duration(milliseconds: 300));
            },
          ),
          const SizedBox(height: 12),
          GuardBanner(result: s.guard, dismissed: _dismissed, onDismiss: (w) => setState(() => _dismissed.add(w.rule))),
          if (s.approved) ...[
            if (s.guideOffered || _guideAnyway)
              FreeGuideCard(script: s, onScript: _set)
            else
              AppCard(
                key: const ValueKey('no-guide-style'),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const Text('No free guide for this style', style: AppText.label),
                    const SizedBox(height: 4),
                    const Text(
                      'Funny, trend and story-time reels end with a follow or share line, not a free guide.',
                      style: AppText.caption,
                    ),
                    Align(
                      alignment: Alignment.centerLeft,
                      child: TextButton(
                        key: const ValueKey('guide-anyway'),
                        onPressed: () => setState(() => _guideAnyway = true),
                        child: const Text('Make a guide anyway'),
                      ),
                    ),
                  ],
                ),
              ),
            if (s.own) ...[const SizedBox(height: 4), PostTextsCard(script: s, onScript: _set)],
            const SizedBox(height: 4),
            // Owner, 25 Dec 2026: once approved, the words are done: they fold away (read-only), with only the
            // chosen hook, so the screen shows what is left to do.
            _Fold(
              key: const ValueKey('sc-fold-script'),
              title: 'View script',
              children: [..._hookPart(s), ..._sayPart(s)],
            ),
            _Fold(key: const ValueKey('sc-fold-post'), title: 'Caption and comments', children: _postPart(s)),
            const SizedBox(height: 12),
          ] else ...[
            const SizedBox(height: 8),
            ..._hookPart(s),
            ..._sayPart(s),
            ..._postPart(s),
          ],
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text(
                _error!,
                key: const ValueKey('sc-error'),
                style: const TextStyle(color: AppColors.crisis),
              ),
            ),
          if (_error != null) ReportProblemLink(screen: 'AI scripts: script', error: _error!),
          if (!s.approved) ...[
            if (_dirty)
              OutlinedButton(
                key: const ValueKey('sc-save'),
                onPressed: _busy
                    ? null
                    : () => _act(() => ref.read(growthRepositoryProvider).editScript(s.id, _edits())),
                child: const Text('Save my edits'),
              ),
            const SizedBox(height: 8),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton(
                    key: const ValueKey('sc-new-hooks'),
                    onPressed: _busy
                        ? null
                        : () => _act(
                            () => ref.read(growthRepositoryProvider).regenerateScript(s.id, 'hooks'),
                            replace: true,
                            cost: credits?.costs.remake ?? 1,
                          ),
                    child: Text('New hooks${costSuffix(credits, credits?.costs.remake ?? 1)}'),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: OutlinedButton(
                    key: const ValueKey('sc-new-script'),
                    onPressed: _busy
                        ? null
                        : () => _act(
                            () => ref.read(growthRepositoryProvider).regenerateScript(s.id, 'all'),
                            replace: true,
                            cost: credits?.costs.remake ?? 1,
                          ),
                    child: Text('New script${costSuffix(credits, credits?.costs.remake ?? 1)}'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            FilledButton(
              key: const ValueKey('sc-approve'),
              onPressed: _busy || _dirty || s.guard.blocked
                  ? null
                  : () => _act(() => ref.read(growthRepositoryProvider).approveScript(s.id)),
              child: Text(_dirty ? 'Save your edits first' : 'Approve script'),
            ),
            if (_busy) const Padding(padding: EdgeInsets.only(top: 12), child: LinearProgressIndicator()),
          ],
        ],
      ),
    );
  }

  /// The counsellor's own pasted script: their words as written (read only here; "Edit my script" to change a
  /// draft), the Ethics Guard's tips, then approve. No hooks, score or free guide.
  Widget _ownScaffold(GrowthScript s) {
    Widget copyRow(String key, String label, String text) => text.trim().isEmpty
        ? const SizedBox.shrink()
        : Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(label, style: AppText.caption),
                      SelectableText(text, key: ValueKey('own-view-$key'), style: AppText.small),
                    ],
                  ),
                ),
                IconButton(
                  key: ValueKey('own-copy-$key'),
                  icon: const Icon(Icons.copy_rounded, size: 18),
                  tooltip: 'Copy',
                  onPressed: () => _copy(text, label),
                ),
              ],
            ),
          );
    Future<void> edit() async {
      final changed = await Navigator.of(context)
          .push<GrowthScript>(MaterialPageRoute(builder: (_) => OwnScriptScreen(script: s)));
      if (changed != null) _set(changed);
    }

    return Scaffold(
      appBar: AppBar(title: Text(s.approved ? 'Approved script' : 'My own script')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
        children: [
          Text(s.title, style: AppText.sectionTitle),
          const SizedBox(height: 8),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              const _Pill('My own script', tone: Tone.brand),
              _Pill(languageNames[s.language] ?? s.language),
              _Pill('~${s.estimatedSeconds} s'),
              if (s.keyword.isNotEmpty) _Pill('Keyword: ${s.keyword}', tone: Tone.brand),
            ],
          ),
          const SizedBox(height: 12),
          ReelWorkspaceCard(script: s, onEditScript: edit),
          const SizedBox(height: 12),
          GuardBanner(result: s.guard, dismissed: _dismissed, onDismiss: (w) => setState(() => _dismissed.add(w.rule))),
          ...(() {
            final say = [
              Text('What you say', key: _sayKey, style: AppText.label),
              const SizedBox(height: 8),
              for (final (i, b) in s.beats.indexed)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: SelectableText('${b['spoken'] ?? ''}', key: ValueKey('own-part-$i'), style: AppText.small),
                ),
            ];
            final post = [
              copyRow('caption', 'Caption', s.captionText),
              copyRow('pinned', 'Pinned comment', '${s.script['pinned_comment'] ?? ''}'),
              copyRow('dm', 'Reply to people who comment the keyword', '${s.script['dm_reply'] ?? ''}'),
            ];
            final hasPost =
                s.captionText.trim().isNotEmpty ||
                '${s.script['pinned_comment'] ?? ''}${s.script['dm_reply'] ?? ''}'.trim().isNotEmpty;
            if (!s.approved) return [...say, const SizedBox(height: 4), ...post];
            return [
              _Fold(key: const ValueKey('sc-fold-script'), title: 'View script', children: say),
              if (hasPost) _Fold(key: const ValueKey('sc-fold-post'), title: 'Caption and comments', children: post),
              const SizedBox(height: 12),
            ];
          })(),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text(
                _error!,
                key: const ValueKey('sc-error'),
                style: const TextStyle(color: AppColors.crisis),
              ),
            ),
          if (_error != null) ReportProblemLink(screen: 'AI scripts: script', error: _error!),
          if (!s.approved) ...[
            OutlinedButton.icon(
              key: const ValueKey('own-edit'),
              icon: const Icon(Icons.edit_outlined, size: 18),
              onPressed: _busy ? null : edit,
              label: const Text('Edit my script'),
            ),
            const SizedBox(height: 8),
            FilledButton(
              key: const ValueKey('sc-approve'),
              onPressed: _busy ? null : () => _act(() => ref.read(growthRepositoryProvider).approveScript(s.id)),
              child: const Text('Approve script'),
            ),
            if (_busy) const Padding(padding: EdgeInsets.only(top: 12), child: LinearProgressIndicator()),
          ],
        ],
      ),
    );
  }
}

/// A closed section the counsellor can open (finished parts of a script).
class _Fold extends StatelessWidget {
  const _Fold({super.key, required this.title, required this.children});

  final String title;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Card(
    margin: const EdgeInsets.only(top: 8),
    elevation: 0,
    shape: RoundedRectangleBorder(
      side: const BorderSide(color: AppColors.line),
      borderRadius: BorderRadius.circular(14),
    ),
    clipBehavior: Clip.antiAlias,
    child: ExpansionTile(
      title: Text(title, style: AppText.label),
      childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
      expandedCrossAxisAlignment: CrossAxisAlignment.start,
      children: children,
    ),
  );
}

class _Pill extends StatelessWidget {
  const _Pill(this.text, {this.tone = Tone.neutral});

  final String text;
  final Tone tone;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
    decoration: BoxDecoration(color: tone.background, borderRadius: BorderRadius.circular(20)),
    child: Text(
      text,
      style: TextStyle(fontSize: 12, color: tone.foreground, fontWeight: FontWeight.w600),
    ),
  );
}

/// Growth Studio → My scripts. Filter chips (Today, This week, This month, All) and the date and time on each.
class ScriptsListScreen extends ConsumerStatefulWidget {
  const ScriptsListScreen({super.key});

  @override
  ConsumerState<ScriptsListScreen> createState() => _ScriptsListScreenState();
}

class _ScriptsListScreenState extends ConsumerState<ScriptsListScreen> {
  late final Future<List<GrowthScript>> _scripts = ref.read(growthRepositoryProvider).scripts();
  ScriptPeriod _period = ScriptPeriod.all;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('My scripts')),
    floatingActionButton: FloatingActionButton.extended(
      key: const ValueKey('scripts-paste'),
      icon: const Icon(Icons.content_paste_rounded),
      label: const Text('Paste my own script'),
      onPressed: () => context.push('/growth/scripts/own'),
    ),
    body: FutureBuilder<List<GrowthScript>>(
      future: _scripts,
      builder: (context, snap) {
        if (snap.hasError) return Center(child: Text(_errorText(snap.error!), style: AppText.smallMuted));
        if (!snap.hasData) return const Center(child: CircularProgressIndicator());
        final all = snap.data!;
        if (all.isEmpty) {
          return const Center(
            child: Padding(
              padding: EdgeInsets.all(24),
              child: Text(
                "No scripts yet. Pick one of Today's topics to write your first, or paste your own.",
                style: AppText.bodyMuted,
              ),
            ),
          );
        }
        final now = DateTime.now();
        final list = [
          for (final s in all)
            if (inScriptPeriod(s.createdAt, _period, now)) s,
        ];
        return ListView(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 96),
          children: [
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final p in ScriptPeriod.values)
                  ChoiceChip(
                    key: ValueKey('scripts-period-${p.name}'),
                    label: Text(scriptPeriodLabels[p]!),
                    selected: _period == p,
                    onSelected: (_) => setState(() => _period = p),
                  ),
              ],
            ),
            const SizedBox(height: 8),
            if (list.isEmpty)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 24),
                child: Text(
                  'No scripts ${scriptPeriodLabels[_period]!.toLowerCase()}. Choose All to see every script.',
                  key: const ValueKey('scripts-none-in-period'),
                  style: AppText.bodyMuted,
                ),
              ),
            for (final s in list)
              ListTile(
                key: ValueKey('script-${s.id}'),
                contentPadding: EdgeInsets.zero,
                title: Text(s.title, style: AppText.label),
                subtitle: Text(
                  [
                    if (s.createdAt != null) scriptWhen(s.createdAt, now: now),
                    s.approved ? 'Approved' : 'Draft',
                    if (s.own) 'My own',
                    if (s.keyword.isNotEmpty) s.keyword,
                    languageNames[s.language] ?? s.language,
                  ].join(' · '),
                  style: AppText.caption,
                ),
                trailing: const Icon(Icons.chevron_right_rounded),
                onTap: () => context.push('/growth/scripts/${s.id}'),
              ),
          ],
        );
      },
    ),
  );
}
