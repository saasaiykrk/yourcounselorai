// Demo videos (owner, 28 Dec 2026): how YourCounselor works. Always in Account → Watch the demo, and offered once
// after the Brand Kit is first finished. India: English or Hindi; outside India: the international video. The admin
// sets the links (web admin → Registrations → Demo videos). A YouTube video plays inside the app; any other link
// opens in the browser.
import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:go_router/go_router.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:webview_flutter/webview_flutter.dart';
import 'package:webview_flutter_android/webview_flutter_android.dart';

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

/// The YouTube video id in a youtu.be / youtube.com link, or null (another kind of link opens outside the app).
String? youtubeId(String url) {
  final u = Uri.tryParse(url);
  if (u == null) return null;
  final host = u.host.toLowerCase().replaceFirst(RegExp(r'^(www\.|m\.)'), '');
  String? id;
  if (host == 'youtu.be') {
    id = u.pathSegments.isNotEmpty ? u.pathSegments.first : null;
  } else if (host == 'youtube.com' || host == 'youtube-nocookie.com') {
    if (u.pathSegments.length >= 2 && const {'embed', 'shorts', 'live'}.contains(u.pathSegments.first)) {
      id = u.pathSegments[1];
    } else {
      id = u.queryParameters['v'];
    }
  }
  return id != null && RegExp(r'^[A-Za-z0-9_-]{11}$').hasMatch(id) ? id : null;
}

/// The in-app player for a YouTube video id. Replaced in tests (a WebView cannot run there).
final demoPlayerProvider = Provider<Widget Function(String videoId)>(
  (ref) =>
      (id) => kIsWeb ? const SizedBox.shrink() : _YouTubePlayer(key: ValueKey(id), videoId: id),
);

/// Account → Watch the demo: the video plays here, in the app (owner, 28 Dec 2026). India chooses English or
/// Hindi above the player. "Open in YouTube" stays below it, in case a phone will not play it inside the app.
class DemoScreen extends ConsumerStatefulWidget {
  const DemoScreen({super.key});

  @override
  ConsumerState<DemoScreen> createState() => _DemoScreenState();
}

class _DemoScreenState extends ConsumerState<DemoScreen> {
  String? _key;

  @override
  Widget build(BuildContext context) {
    final videos = ref.watch(meProvider).value?.demoVideos ?? const <DemoVideo>[];
    final v = videos.where((x) => x.key == _key).firstOrNull ?? videos.firstOrNull;
    final id = v == null || kIsWeb ? null : youtubeId(v.url);
    return Scaffold(
      appBar: AppBar(title: const Text('Watch the demo')),
      body: PageBody(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 20),
        gap: 14,
        children: [
          const Text(
            'How YourCounselor works: your Brand Kit, a reel in your own voice, and the free guide for the people '
            'who comment.',
            style: AppText.body,
          ),
          if (v == null) const Text('The demo video is not available yet.', style: AppText.smallMuted),
          if (videos.length > 1)
            SegmentedButton<String>(
              key: const ValueKey('demo-language'),
              segments: [
                for (final x in videos)
                  ButtonSegment(
                    value: x.key,
                    label: Text(x.minutes != null ? '${x.label} · ${x.minutes} min' : x.label),
                  ),
              ],
              selected: {v!.key},
              showSelectedIcon: false,
              onSelectionChanged: (s) => setState(() => _key = s.first),
            ),
          if (v != null && id != null) ...[
            ClipRRect(
              borderRadius: BorderRadius.circular(14),
              child: AspectRatio(
                aspectRatio: 16 / 9,
                child: ColoredBox(
                  color: Colors.black,
                  child: KeyedSubtree(key: ValueKey('demo-player-${v.key}'), child: ref.watch(demoPlayerProvider)(id)),
                ),
              ),
            ),
            const Text(
              'For full screen, tap the square button at the bottom right of the video.',
              style: AppText.smallMuted,
            ),
            TextButton.icon(
              key: ValueKey('demo-youtube-${v.key}'),
              onPressed: () => _open(v.url),
              icon: const Icon(Icons.open_in_new_rounded),
              label: const Text("Not playing? Open in YouTube"),
            ),
          ] else if (v != null)
            // Not a YouTube link (or the web panel): it opens in the browser.
            FilledButton.icon(
              key: ValueKey('demo-play-${v.key}'),
              onPressed: () => _open(v.url),
              icon: const Icon(Icons.play_arrow_rounded),
              label: Text('Watch the demo${v.minutes != null ? ' (${v.minutes} min)' : ''}'),
            ),
        ],
      ),
    );
  }

  Future<void> _open(String url) async {
    var ok = false;
    try {
      ok = await ref.read(demoOpenerProvider)(url);
    } on Object {
      ok = false;
    }
    if (!ok && mounted) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text("Couldn't open the video. Check your connection and try again.")));
    }
  }
}

/// YouTube's own embedded player in a WebView. Only the player is loaded: any other page opens outside the app.
class _YouTubePlayer extends StatefulWidget {
  const _YouTubePlayer({super.key, required this.videoId});

  final String videoId;

  @override
  State<_YouTubePlayer> createState() => _YouTubePlayerState();
}

class _YouTubePlayerState extends State<_YouTubePlayer> {
  late final WebViewController _web;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    final embed = 'https://www.youtube-nocookie.com/embed/${widget.videoId}?playsinline=1&rel=0&modestbranding=1';
    _web = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setBackgroundColor(Colors.black)
      ..setNavigationDelegate(
        NavigationDelegate(
          onNavigationRequest: (r) {
            final u = Uri.tryParse(r.url);
            if (!r.isMainFrame || r.url.startsWith(_base) || r.url == 'about:blank') {
              return NavigationDecision.navigate;
            }
            // The YouTube logo or a link inside the player: open it in YouTube, never inside the app.
            if (u != null && (u.scheme == 'https' || u.scheme == 'http')) {
              launchUrl(u, mode: LaunchMode.externalApplication).ignore();
            }
            return NavigationDecision.prevent;
          },
          onPageFinished: (_) {
            if (mounted) setState(() => _loading = false);
          },
        ),
      )
      ..loadHtmlString(_page(embed), baseUrl: _base);
    final android = _web.platform;
    if (android is AndroidWebViewController) {
      android.setMediaPlaybackRequiresUserGesture(true);
      // The player's full-screen button: a full-screen page that may turn sideways, back to portrait after.
      android.setCustomWidgetCallbacks(
        onShowCustomWidget: (widget, onHidden) {
          Navigator.of(context, rootNavigator: true).push(
            MaterialPageRoute<void>(
              fullscreenDialog: true,
              builder: (_) => _FullScreenVideo(onClosed: onHidden, child: widget),
            ),
          );
        },
        onHideCustomWidget: () {
          final nav = Navigator.of(context, rootNavigator: true);
          if (nav.canPop()) nav.pop();
        },
      );
    }
  }

  @override
  void dispose() {
    _web.loadRequest(Uri.parse('about:blank')).ignore(); // stop the sound when leaving the screen
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Stack(
    children: [
      WebViewWidget(controller: _web),
      if (_loading) const Center(child: CircularProgressIndicator(color: Colors.white)),
    ],
  );
}

/// The page that holds the player. The base address tells YouTube which site the player is on.
const _base = 'https://yourcounselor.in/';

String _page(String embed) =>
    '<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">'
    '<style>html,body{margin:0;height:100%;background:#000}iframe{position:absolute;inset:0;width:100%;'
    'height:100%;border:0}</style></head><body><iframe src="$embed" title="YourCounselor demo" '
    'allow="encrypted-media; picture-in-picture; fullscreen" allowfullscreen '
    'referrerpolicy="strict-origin-when-cross-origin"></iframe></body></html>';

class _FullScreenVideo extends StatefulWidget {
  const _FullScreenVideo({required this.onClosed, required this.child});

  final VoidCallback onClosed;
  final Widget child;

  @override
  State<_FullScreenVideo> createState() => _FullScreenVideoState();
}

class _FullScreenVideoState extends State<_FullScreenVideo> {
  @override
  void initState() {
    super.initState();
    SystemChrome.setPreferredOrientations(DeviceOrientation.values);
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky);
  }

  @override
  void dispose() {
    SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp]);
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.manual, overlays: SystemUiOverlay.values);
    widget.onClosed();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(backgroundColor: Colors.black, body: widget.child);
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
