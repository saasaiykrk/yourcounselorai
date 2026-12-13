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
      builder: (_) => TopicSheet(topic: t),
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

  GrowthTopic get t => widget.topic;

  bool get _ready => _checked && (!t.sensitive || _sensitiveAck);

  Future<void> _confirm() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(growthRepositoryProvider).confirmTopic(t.id, sensitiveAck: _sensitiveAck);
      if (mounted) setState(() => _confirmed = true);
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
          const Text('The 4 points (the 4th is the free guide)', style: AppText.label),
          const SizedBox(height: 6),
          for (final (i, p) in t.points.indexed)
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
                router.push('/growth/scripts/new', extra: t.confirmed ? t : t.confirmedCopy());
              },
            ),
          ] else ...[
            CheckboxListTile(
              key: const ValueKey('topic-check'),
              contentPadding: EdgeInsets.zero,
              value: _checked,
              onChanged: (v) => setState(() => _checked = v ?? false),
              title: const Text(
                "I've read these 4 points and they are accurate and right for my audience.",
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
