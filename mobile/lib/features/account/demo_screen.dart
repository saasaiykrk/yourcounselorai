// Demo videos (owner, 28 Dec 2026): how YourCounselor works. Always in Account → Watch the demo, and offered once
// after the Brand Kit is first finished. India: English or Hindi; outside India: the international video. The admin
// sets the links (web admin → Registrations → Demo videos); a video opens in the phone's video app or browser.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:go_router/go_router.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/api/api_models.dart';
import '../../core/providers.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/layout.dart';
import '../../core/widgets/surfaces.dart';

/// Opens a demo link outside the app (YouTube app or browser). Replaced in tests.
final demoOpenerProvider = Provider<Future<bool> Function(String url)>(
  (ref) =>
      (url) => launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication, webOnlyWindowName: '_blank'),
);

/// Remembers, on this phone, that the "Watch the demo" prompt after the Brand Kit was shown (it shows once).
abstract class DemoPromptStore {
  Future<bool> shown();
  Future<void> markShown();
}

class SecureDemoPromptStore implements DemoPromptStore {
  static const _storage = FlutterSecureStorage();
  static const _key = 'demo_prompt_shown';

  @override
  Future<bool> shown() async {
    try {
      return await _storage.read(key: _key) == '1';
    } on Object {
      return false;
    }
  }

  @override
  Future<void> markShown() async {
    try {
      await _storage.write(key: _key, value: '1');
    } on Object {
      // Not saved: at worst it is offered once more.
    }
  }
}

final demoPromptStoreProvider = Provider<DemoPromptStore>((ref) => SecureDemoPromptStore());

String _length(List<DemoVideo> videos) {
  final m = videos.map((v) => v.minutes).whereType<int>().toList();
  if (m.isEmpty) return '';
  m.sort();
  return m.first == m.last ? ', in ${m.first} minutes' : ', in ${m.first} to ${m.last} minutes';
}

/// The card at the top of Account. Nothing when there is no demo link yet.
class WatchDemoCard extends ConsumerWidget {
  const WatchDemoCard({super.key, required this.videos});

  final List<DemoVideo> videos;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (videos.isEmpty) return const SizedBox.shrink();
    final langs = videos.length > 1 ? ' ${videos.map((v) => v.label).join(' or ')}.' : '';
    return Semantics(
      button: true,
      child: InkWell(
        key: const ValueKey('watch-demo'),
        borderRadius: BorderRadius.circular(18),
        onTap: () => context.push('/demo'),
        child: AppCard(
          child: Row(
            children: [
              Container(
                width: 84,
                height: 56,
                decoration: BoxDecoration(color: AppColors.royalPurple, borderRadius: BorderRadius.circular(10)),
                child: const Icon(Icons.play_arrow_rounded, color: Colors.white, size: 34),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Watch the demo', style: AppText.label),
                    const SizedBox(height: 2),
                    Text('How YourCounselor works${_length(videos)}.$langs', style: AppText.caption),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Account → Watch the demo: one button per video.
class DemoScreen extends ConsumerWidget {
  const DemoScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final videos = ref.watch(meProvider).value?.demoVideos ?? const <DemoVideo>[];
    return Scaffold(
      appBar: AppBar(title: const Text('Watch the demo')),
      body: PageBody(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 20),
        gap: 14,
        children: [
          const Text(
            'How YourCounselor works: your Brand Kit, a reel in your own voice, and the free guide for the people '
            'who comment. The video opens in your video app or browser.',
            style: AppText.body,
          ),
          if (videos.isEmpty) const Text('The demo video is not available yet.', style: AppText.smallMuted),
          for (final v in videos)
            FilledButton.icon(
              key: ValueKey('demo-play-${v.key}'),
              onPressed: () => _open(context, ref, v.url),
              icon: const Icon(Icons.play_arrow_rounded),
              label: Text(
                videos.length > 1
                    ? 'Watch in ${v.label}${v.minutes != null ? ' (${v.minutes} min)' : ''}'
                    : 'Watch the demo${v.minutes != null ? ' (${v.minutes} min)' : ''}',
              ),
            ),
        ],
      ),
    );
  }

  Future<void> _open(BuildContext context, WidgetRef ref, String url) async {
    var ok = false;
    try {
      ok = await ref.read(demoOpenerProvider)(url);
    } on Object {
      ok = false;
    }
    if (!ok && context.mounted) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text("Couldn't open the video. Check your connection and try again.")));
    }
  }
}

/// Once, after the Brand Kit is first finished: "Watch the demo" or "Skip for now". Returns true for Watch.
/// Nothing (false) when there is no demo link or it was already offered on this phone.
Future<bool> offerDemoOnce(BuildContext context, WidgetRef ref) async {
  final videos = ref.read(meProvider).value?.demoVideos ?? const <DemoVideo>[];
  if (videos.isEmpty) return false;
  final store = ref.read(demoPromptStoreProvider);
  if (await store.shown()) return false;
  await store.markShown();
  if (!context.mounted) return false;
  final watch = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      icon: const Icon(Icons.play_circle_fill_rounded, color: AppColors.royalPurple, size: 44),
      title: const Text('Your Brand Kit is ready'),
      content: Text(
        'Watch a short demo of how to make your first reel and free guide${_length(videos)}? '
        'You can always find it later in Account, under Watch the demo.',
      ),
      actions: [
        TextButton(
          key: const ValueKey('demo-skip'),
          onPressed: () => Navigator.of(ctx).pop(false),
          child: const Text('Skip for now'),
        ),
        FilledButton(
          key: const ValueKey('demo-watch'),
          onPressed: () => Navigator.of(ctx).pop(true),
          child: const Text('Watch the demo'),
        ),
      ],
    ),
  );
  return watch == true;
}
