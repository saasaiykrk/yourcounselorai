import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api/api_exceptions.dart';
import '../../core/growth/topics.dart';
import '../../core/providers.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/surfaces.dart';

const _whyLabel = {'evergreen': 'Evergreen', 'trending': 'Trending', 'easy_win': 'Easy win'};

/// Growth Studio → Today's topics: "Today's 5" and a search of the topic banks (default: the counsellor's own
/// specialties). Opening a topic shows its 4 points; the counsellor confirms them before using it.
class TopicsScreen extends ConsumerStatefulWidget {
  const TopicsScreen({super.key});

  @override
  ConsumerState<TopicsScreen> createState() => _TopicsScreenState();
}

class _TopicsScreenState extends ConsumerState<TopicsScreen> {
  final _q = TextEditingController();
  Future<TopicPage>? _search;

  @override
  void dispose() {
    _q.dispose();
    super.dispose();
  }

  void _runSearch() {
    final q = _q.text.trim();
    final search = q.isEmpty ? null : ref.read(growthRepositoryProvider).topics(q: q, limit: 30);
    setState(() {
      _search = search;
    });
  }

  Future<void> _open(GrowthTopic t) async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => SafeArea(top: false, child: TopicSheet(topic: t)),
    );
    if (!mounted) return;
    ref.invalidate(todaysTopicsProvider); // a confirmation may have changed
    if (_search != null) _runSearch();
  }

  @override
  Widget build(BuildContext context) {
    final today = ref.watch(todaysTopicsProvider);
    return Scaffold(
      appBar: AppBar(title: const Text("Today's topics")),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
        children: [
          TextField(
            key: const ValueKey('topic-search'),
            controller: _q,
            textInputAction: TextInputAction.search,
            onSubmitted: (_) => _runSearch(),
            decoration: InputDecoration(
              labelText: 'Search topics',
              hintText: 'money fights, exam stress, burnout…',
              suffixIcon: IconButton(icon: const Icon(Icons.search_rounded), onPressed: _runSearch),
            ),
          ),
          const SizedBox(height: 16),
          if (_search != null)
            FutureBuilder<TopicPage>(
              future: _search,
              builder: (context, snap) {
                if (snap.hasError) return const Text("Couldn't search. Try again.", style: AppText.smallMuted);
                if (!snap.hasData) return const Center(child: CircularProgressIndicator());
                final page = snap.data!;
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text('${page.total} topics', style: AppText.label),
                    const SizedBox(height: 8),
                    for (final t in page.topics) _TopicCard(topic: t, onTap: () => _open(t)),
                    if (page.total == 0) const Text('No topic matches. Try other words.', style: AppText.smallMuted),
                  ],
                );
              },
            )
          else ...[
            const Text("Today's 5", style: AppText.sectionTitle),
            const SizedBox(height: 4),
            const Text('Picked for your specialties, a new set every day.', style: AppText.caption),
            const SizedBox(height: 10),
            today.when(
              data: (list) => Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  for (final t in list) _TopicCard(topic: t, onTap: () => _open(t)),
                  if (list.isEmpty)
                    const Text("You've used every topic in your specialties recently.", style: AppText.smallMuted),
                  const _OwnTopicCard(),
                ],
              ),
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (e, _) => Row(
                children: [
                  Expanded(
                    child: Text(
                      e is BillingRefused ? e.message : "Couldn't load today's topics.",
                      style: AppText.smallMuted,
                    ),
                  ),
                  TextButton(onPressed: () => ref.invalidate(todaysTopicsProvider), child: const Text('Retry')),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}

/// The 6th choice (owner, 27 Dec 2026): any topic of the counsellor's own, psychology or general / trending.
class _OwnTopicCard extends StatelessWidget {
  const _OwnTopicCard();

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: InkWell(
      key: const ValueKey('own-topic-card'),
      borderRadius: BorderRadius.circular(16),
      onTap: () => context.push('/growth/own-topic'),
      child: const AppCard(
        color: AppColors.lavender,
        child: Row(
          children: [
            Icon(Icons.lightbulb_outline_rounded, color: AppColors.royalPurple),
            SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Your own topic', style: AppText.label),
                  SizedBox(height: 2),
                  Text(
                    'Type any topic: psychology, news, a trend or something funny. Same 4 points, same script.',
                    style: AppText.caption,
                  ),
                ],
              ),
            ),
            Icon(Icons.chevron_right_rounded),
          ],
        ),
      ),
    ),
  );
}

class _TopicCard extends StatelessWidget {
  const _TopicCard({required this.topic, required this.onTap});

  final GrowthTopic topic;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: InkWell(
      key: ValueKey('topic-${topic.id}'),
      borderRadius: BorderRadius.circular(16),
      onTap: onTap,
      child: AppCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(topic.title, style: AppText.label),
            const SizedBox(height: 4),
            Text(topic.pain, style: AppText.caption),
            const SizedBox(height: 8),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                _Chip(topic.pillar),
                if (topic.why != null) _Chip(_whyLabel[topic.why] ?? topic.why!),
                if (topic.suggestedHookName != null) _Chip('Hook: ${topic.suggestedHookName}'),
                if (topic.sensitive) const _Chip('Sensitive', tone: Tone.check),
                if (topic.confirmed) const _Chip('Confirmed', tone: Tone.brand),
                if (topic.usedRecently) const _Chip('Used'),
              ],
            ),
          ],
        ),
      ),
    ),
  );
}

class _Chip extends StatelessWidget {
  const _Chip(this.text, {this.tone = Tone.neutral});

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

/// A topic's audience, pain and 4 points, the counsellor's confirmation, then "Write reel script".
class TopicSheet extends ConsumerStatefulWidget {
  const TopicSheet({super.key, required this.topic});

  final GrowthTopic topic;

  @override
  ConsumerState<TopicSheet> createState() => _TopicSheetState();
}

class _TopicSheetState extends ConsumerState<TopicSheet> {
  bool _checked = false;
  bool _sensitiveAck = false;
  late bool _confirmed = widget.topic.confirmed;
  bool _busy = false;
  String? _error;

  /// The 4 points shown (the counsellor's own wording once they edited them) and the editing state.
  late List<String> _points = [...widget.topic.points];
  late bool _edited = widget.topic.pointsEdited;
  bool _editing = false;
  late final List<TextEditingController> _fields = [
    for (final p in widget.topic.points) TextEditingController(text: p),
  ];

  static const pointMax = 48;

  GrowthTopic get t => widget.topic;

  List<String> get _original => t.originalPoints ?? t.points;

  @override
  void dispose() {
    for (final c in _fields) {
      c.dispose();
    }
    super.dispose();
  }

  void _startEditing() => setState(() {
    for (final (i, c) in _fields.indexed) {
      c.text = _points[i];
    }
    _editing = true;
    _confirmed = false;
    _checked = false;
  });

  void _backToOriginal() => setState(() {
    for (final (i, c) in _fields.indexed) {
      c.text = _original[i];
    }
  });

  bool get _ready => _checked && (!t.sensitive || _sensitiveAck);

  Future<void> _confirm() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final wanted = _editing ? [for (final c in _fields) c.text.trim()] : null;
      if (wanted != null && wanted.any((p) => p.length < 3 || p.length > pointMax)) {
        setState(() => _error = 'Write all 4 points (each up to $pointMax characters).');
        return;
      }
      final used = await ref
          .read(growthRepositoryProvider)
          .confirmTopic(t.id, sensitiveAck: _sensitiveAck, points: wanted ?? (_edited ? _points : null));
      if (mounted) {
        setState(() {
          _points = used == null || used.length != 4 ? (wanted ?? _points) : used;
          _edited = _points.join('|').toLowerCase() != _original.join('|').toLowerCase();
          _editing = false;
          _confirmed = true;
        });
      }
    } on IdentifiersDetected {
      if (mounted) setState(() => _error = 'Remove client details (names, numbers and similar) from the points.');
    } on BillingRefused catch (e) {
      if (mounted) setState(() => _error = e.message);
    } on ApiException {
      if (mounted) setState(() => _error = "Couldn't save. Check your connection and try again.");
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => SafeArea(
    child: SingleChildScrollView(
      padding: EdgeInsets.fromLTRB(20, 0, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(t.title, style: AppText.sheetTitle),
          const SizedBox(height: 6),
          Text('For: ${t.audience}', style: AppText.caption),
          Text('Their pain: ${t.pain}', style: AppText.caption),
          if (t.sensitive) ...[
            const SizedBox(height: 10),
            const NoticeBanner(
              icon: Icons.health_and_safety_outlined,
              tone: Tone.check,
              text: 'Sensitive topic: your reel and guide will carry the crisis line, and only gentle hooks are used.',
            ),
          ],
          const SizedBox(height: 14),
          Row(
            children: [
              const Expanded(child: Text('The 4 points (the 4th is the free guide)', style: AppText.label)),
              if (!_editing)
                TextButton.icon(
                  key: const ValueKey('topic-edit-points'),
                  onPressed: _busy ? null : _startEditing,
                  icon: const Icon(Icons.edit_outlined, size: 18),
                  label: const Text('Edit points'),
                ),
            ],
          ),
          const SizedBox(height: 6),
          if (_editing) ...[
            for (final (i, c) in _fields.indexed)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: TextField(
                  key: ValueKey('topic-point-$i'),
                  controller: c,
                  maxLength: pointMax,
                  decoration: InputDecoration(labelText: 'Point ${i + 1}${i == 3 ? ' (the free guide)' : ''}'),
                ),
              ),
            const Text(
              "You're responsible for the points you write. Your script and free guide will be built on them.",
              style: AppText.caption,
            ),
            TextButton(
              key: const ValueKey('topic-points-original'),
              onPressed: _backToOriginal,
              child: const Text('Back to the original points'),
            ),
          ] else
            for (final (i, p) in _points.indexed)
              Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    CircleAvatar(
                      radius: 11,
                      backgroundColor: i == 3 ? AppColors.brandPink : AppColors.lavender,
                      child: Text(
                        '${i + 1}',
                        style: TextStyle(fontSize: 11, color: i == 3 ? Colors.white : AppColors.royalPurple),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(child: Text(p, style: AppText.small)),
                  ],
                ),
              ),
          if (_edited && !_editing)
            const Padding(
              padding: EdgeInsets.only(bottom: 4),
              child: Text('Your own wording of the points.', style: AppText.caption),
            ),
          const SizedBox(height: 8),
          if (_confirmed) ...[
            const NoticeBanner(icon: Icons.check_circle_outline, text: "You've confirmed this topic."),
            const SizedBox(height: 10),
            FilledButton.icon(
              key: const ValueKey('topic-write'),
              icon: const Icon(Icons.edit_note_rounded),
              label: const Text('Write reel script'),
              onPressed: () {
                final router = GoRouter.of(context);
                Navigator.of(context).pop();
                router.push(
                  '/growth/scripts/new',
                  extra: t.confirmedCopy(points: _points, pointsEdited: _edited),
                );
              },
            ),
          ] else ...[
            CheckboxListTile(
              key: const ValueKey('topic-check'),
              contentPadding: EdgeInsets.zero,
              value: _checked,
              onChanged: (v) => setState(() => _checked = v ?? false),
              title: Text(
                _editing
                    ? 'These are my 4 points. I am responsible for them, and they are right for my audience.'
                    : "I've read these 4 points and they are accurate and right for my audience.",
                style: AppText.small,
              ),
            ),
            if (t.sensitive)
              CheckboxListTile(
                key: const ValueKey('topic-sensitive-ack'),
                contentPadding: EdgeInsets.zero,
                value: _sensitiveAck,
                onChanged: (v) => setState(() => _sensitiveAck = v ?? false),
                title: const Text(
                  'I understand the crisis line and safe-messaging rules apply to this topic.',
                  style: AppText.small,
                ),
              ),
            if (_error != null) Text(_error!, style: const TextStyle(color: AppColors.crisis)),
            const SizedBox(height: 8),
            FilledButton(
              key: const ValueKey('topic-confirm'),
              onPressed: _busy || !_ready ? null : _confirm,
              child: const Text('Confirm topic'),
            ),
          ],
        ],
      ),
    ),
  );
}
