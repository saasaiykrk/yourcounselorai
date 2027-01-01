import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/widgets/wait_panel.dart';
import '../../core/api/api_exceptions.dart';
import '../../core/growth/topics.dart';
import '../../core/providers.dart';
import '../../core/support/report_problem.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/surfaces.dart';

/// Growth Studio → Your own topic (owner, 27 Dec 2026): any topic, psychology or general / trending, in the same
/// structure as Today's 5. Type it, choose a kind and a style, get 4 points from the AI (free), edit and confirm
/// them, then write the script as for any topic (server: POST /v1/growth/own-topic/points, then /v1/growth/scripts).
class OwnTopicScreen extends ConsumerStatefulWidget {
  const OwnTopicScreen({super.key, this.initialTitle});

  /// From a concept card ("Make a reel on this"): the topic box starts with the concept's name.
  final String? initialTitle;

  @override
  ConsumerState<OwnTopicScreen> createState() => _OwnTopicScreenState();
}

class _OwnTopicScreenState extends ConsumerState<OwnTopicScreen> {
  static const pointMax = 48;

  late final _title = TextEditingController(text: (widget.initialTitle ?? '').trim());
  final _facts = TextEditingController();
  final _view = TextEditingController();
  final _points = [for (var i = 0; i < 4; i++) TextEditingController()];
  List<OwnTopicKind> _kinds = kOwnTopicKinds;
  String _kind = 'psychology';
  String _style = 'insight';
  Map<String, dynamic>? _suggested; // the server's answer: the 4 points and the rest of the topic
  bool _checked = false;
  bool _sensitiveAck = false;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    ref.read(growthRepositoryProvider).ownTopicKinds().then((k) {
      if (mounted && k.isNotEmpty) setState(() => _kinds = k);
    }, onError: (_) {});
  }

  @override
  void dispose() {
    for (final c in [_title, _facts, _view, ..._points]) {
      c.dispose();
    }
    super.dispose();
  }

  OwnTopicKind get _kindInfo => _kinds.firstWhere((k) => k.id == _kind, orElse: () => _kinds.first);

  OwnTopicStyle get _styleInfo =>
      _kindInfo.styles.firstWhere((s) => s.id == _style, orElse: () => _kindInfo.styles.first);

  bool get _general => _kind == 'general';

  bool get _sensitive => _suggested?['sensitive'] == true;

  void _changed() => setState(() {
    _suggested = null; // a new topic or style needs new points
    _checked = false;
    _sensitiveAck = false;
  });

  String? _missing() {
    if (_title.text.trim().length < 3) return 'Type your topic first.';
    if (_styleInfo.needsFacts && _facts.text.trim().length < 20) {
      return "Paste the news facts (a headline and a few lines). The AI doesn't know today's news.";
    }
    if (_styleInfo.needsView && _view.text.trim().length < 10) return 'Write your view in a line or two.';
    return null;
  }

  Future<void> _suggest() async {
    final missing = _missing();
    if (missing != null) {
      setState(() => _error = missing);
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final kit = ref.read(brandKitProvider).value?.list('languages') ?? const <String>[];
      final out = await ref
          .read(growthRepositoryProvider)
          .ownTopicPoints(
            title: _title.text.trim(),
            kind: _kind,
            style: _style,
            facts: _general ? _facts.text.trim() : '',
            view: _view.text.trim(),
            language: kit.isEmpty ? 'en' : kit.first,
          );
      if (!mounted) return;
      final points = [for (final p in out['points'] as List? ?? const []) '$p'];
      setState(() {
        _suggested = out;
        for (final (i, c) in _points.indexed) {
          c.text = i < points.length ? points[i] : '';
        }
        _style = '${out['style'] ?? _style}'; // a sensitive topic is never funny
        _checked = false;
        _sensitiveAck = false;
      });
    } on IdentifiersDetected {
      if (mounted) setState(() => _error = 'Remove client details (names, numbers and similar) and try again.');
    } on BillingRefused catch (e) {
      if (mounted) setState(() => _error = e.message);
    } on NetworkProblem {
      if (mounted) setState(() => _error = "Couldn't reach YourCounselor. Check your connection and try again.");
    } catch (_) {
      if (mounted) setState(() => _error = 'Something went wrong. Please try again.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _write() {
    final s = _suggested!;
    final points = [for (final c in _points) c.text.trim()];
    if (points.any((p) => p.length < 3 || p.length > pointMax)) {
      setState(() => _error = 'Write all 4 points (each up to $pointMax characters).');
      return;
    }
    if (points.map((p) => p.toLowerCase()).toSet().length < 4) {
      setState(() => _error = 'The 4 points must be different.');
      return;
    }
    final own = <String, dynamic>{
      'title': '${s['title']}',
      'kind': _kind,
      'style': _style,
      'facts': '${s['facts'] ?? ''}',
      'view': '${s['view'] ?? ''}',
      'points': points,
      'sensitive': _sensitive,
      'sensitive_ack': _sensitiveAck,
      'audience': '${s['audience'] ?? ''}',
      'pain': '${s['pain'] ?? ''}',
      'tool_type': '${s['tool_type'] ?? ''}',
      'keyword_suggestion': '${s['keyword_suggestion'] ?? ''}',
    };
    final hooks = [for (final h in s['hook_families'] as List? ?? const []) '$h'];
    context.push(
      '/growth/scripts/new',
      extra: GrowthTopic(
        id: 'MINE-000',
        specialtyId: 'own',
        pillar: _kind,
        title: '${s['title']}',
        audience: '${s['audience'] ?? ''}',
        pain: '${s['pain'] ?? ''}',
        points: points,
        toolType: '${s['tool_type'] ?? ''}',
        keyword: '${s['keyword_suggestion'] ?? ''}',
        sensitive: _sensitive,
        hookFamilies: hooks.isEmpty ? const ['retention'] : hooks,
        confirmed: true,
        own: own,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final s = _suggested;
    return Scaffold(
      appBar: AppBar(title: const Text('Your own topic')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
        children: [
          const Text(
            'Any topic, in the same format as Today\'s 5: you get 4 points to check and edit, then the script.',
            style: AppText.caption,
          ),
          const SizedBox(height: 12),
          TextField(
            key: const ValueKey('ot-title'),
            controller: _title,
            maxLength: 80,
            onChanged: (_) => _changed(),
            decoration: const InputDecoration(
              labelText: 'Your topic',
              hintText: 'Gaslighting, Monday blues, exam results, a news story…',
              helperText: 'No client details.',
            ),
          ),
          const SizedBox(height: 8),
          SegmentedButton<String>(
            key: const ValueKey('ot-kind'),
            segments: [for (final k in _kinds) ButtonSegment(value: k.id, label: Text(k.name))],
            selected: {_kind},
            onSelectionChanged: _busy
                ? null
                : (v) => setState(() {
                    _kind = v.first;
                    _style = _kindInfo.styles.first.id;
                    _changed();
                  }),
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            key: ValueKey('ot-style-$_kind'),
            initialValue: _styleInfo.id,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Style'),
            items: [
              for (final st in _kindInfo.styles)
                DropdownMenuItem(value: st.id, child: Text(st.guide ? st.name : '${st.name} (no free guide)')),
            ],
            onChanged: _busy
                ? null
                : (v) => setState(() {
                    _style = v!;
                    _changed();
                  }),
          ),
          if (!_styleInfo.guide)
            const Padding(
              padding: EdgeInsets.only(top: 6),
              child: Text(
                'This style ends with a follow or share line, not a free guide. You can still make one later.',
                key: ValueKey('ot-no-guide'),
                style: AppText.caption,
              ),
            ),
          if (_general) ...[
            const SizedBox(height: 12),
            TextField(
              key: const ValueKey('ot-facts'),
              controller: _facts,
              maxLength: 1500,
              maxLines: 4,
              onChanged: (_) => _changed(),
              decoration: InputDecoration(
                labelText: _styleInfo.needsFacts ? 'The facts (needed)' : 'The facts (optional)',
                hintText: 'Paste the headline and a few lines about the news or trend.',
                helperText:
                    "The AI doesn't know today's news. It uses only what you paste. Check the facts before "
                    'you post.',
                helperMaxLines: 3,
              ),
            ),
          ],
          if (_general || _styleInfo.needsView) ...[
            const SizedBox(height: 8),
            TextField(
              key: const ValueKey('ot-view'),
              controller: _view,
              maxLength: 600,
              maxLines: 3,
              onChanged: (_) => _changed(),
              decoration: InputDecoration(
                labelText: _styleInfo.needsView ? 'Your view (needed)' : 'Your view (optional)',
                hintText: 'What you think, in your own words.',
                helperText: 'The AI never takes a side on politics or controversies. A view comes only from you.',
                helperMaxLines: 2,
              ),
            ),
          ],
          const SizedBox(height: 12),
          if (s == null) ...[
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Text(
                  _error!,
                  key: const ValueKey('ot-error'),
                  style: const TextStyle(color: AppColors.crisis),
                ),
              ),
            if (_error != null) ReportProblemLink(screen: 'Your own topic', error: _error!),
            FilledButton.icon(
              key: const ValueKey('ot-suggest'),
              icon: const Icon(Icons.auto_awesome_rounded),
              onPressed: _busy ? null : _suggest,
              label: Text(_busy ? 'Writing 4 points…' : 'Suggest 4 points (free)'),
            ),
            if (_busy)
              const Padding(
                padding: EdgeInsets.only(top: 14),
                child: WaitPanel(
                  title: 'WRITING 4 POINTS ON YOUR TOPIC',
                  stops: kPointsStops,
                  current: 1,
                  timeNote: 'Usually under a minute',
                ),
              ),
          ] else ...[
            Text('${s['title']}', style: AppText.sectionTitle),
            if (s['style_note'] != null) ...[
              const SizedBox(height: 8),
              NoticeBanner(icon: Icons.info_outline, text: '${s['style_note']}'),
            ],
            if (_sensitive) ...[
              const SizedBox(height: 8),
              const NoticeBanner(
                key: ValueKey('ot-sensitive'),
                icon: Icons.health_and_safety_outlined,
                tone: Tone.check,
                text:
                    'Sensitive topic: your reel and guide will carry the crisis line, and only gentle hooks are used.',
              ),
            ],
            const SizedBox(height: 12),
            Text(
              _styleInfo.guide ? 'The 4 points (the 4th is the free guide)' : 'The 4 points (edit any of them)',
              style: AppText.label,
            ),
            const SizedBox(height: 6),
            for (final (i, c) in _points.indexed)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: TextField(
                  key: ValueKey('ot-point-$i'),
                  controller: c,
                  maxLength: pointMax,
                  onChanged: (_) => setState(() => _checked = false),
                  decoration: InputDecoration(labelText: 'Point ${i + 1}'),
                ),
              ),
            CheckboxListTile(
              key: const ValueKey('ot-check'),
              contentPadding: EdgeInsets.zero,
              value: _checked,
              onChanged: (v) => setState(() => _checked = v ?? false),
              title: const Text(
                'These are my 4 points. I am responsible for them, and they are right for my audience.',
                style: AppText.small,
              ),
            ),
            if (_sensitive)
              CheckboxListTile(
                key: const ValueKey('ot-sensitive-ack'),
                contentPadding: EdgeInsets.zero,
                value: _sensitiveAck,
                onChanged: (v) => setState(() => _sensitiveAck = v ?? false),
                title: const Text(
                  'I understand the crisis line and safe-messaging rules apply to this topic.',
                  style: AppText.small,
                ),
              ),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Text(
                  _error!,
                  key: const ValueKey('ot-error'),
                  style: const TextStyle(color: AppColors.crisis),
                ),
              ),
            FilledButton.icon(
              key: const ValueKey('ot-write'),
              icon: const Icon(Icons.edit_note_rounded),
              onPressed: _checked && (!_sensitive || _sensitiveAck) ? _write : null,
              label: const Text('Next: write reel script'),
            ),
            TextButton(
              key: const ValueKey('ot-again'),
              onPressed: _busy ? null : _suggest,
              child: const Text('Suggest other points'),
            ),
          ],
        ],
      ),
    );
  }
}
