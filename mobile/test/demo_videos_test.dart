// Demo videos (owner, 28 Dec 2026): the Account card, the Demo screen (India English or Hindi, outside India the
// international video), and the prompt offered once after the Brand Kit is first finished.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:your_counselor/core/api/api_models.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/account/demo_screen.dart';

const _india = [
  {'key': 'india_en', 'label': 'English', 'url': 'https://youtu.be/FaMpKtNlRbQ', 'minutes': 8},
  {'key': 'india_hi', 'label': 'Hindi', 'url': 'https://youtu.be/94W_gsgHyH8', 'minutes': 10},
];
const _abroad = [
  {'key': 'intl', 'label': 'English', 'url': 'https://www.youtube.com/watch?v=bVWhYYa3Tic', 'minutes': 8},
];
const _page = [
  {'key': 'intl', 'label': 'English', 'url': 'https://yourcounselor.in/app-tour', 'minutes': 8},
];

Me _me(List<Map<String, Object>> videos) => Me.fromJson({
  'verification_status': 'verified',
  'level': 'L2',
  'role': 'psychologist',
  'features': {'consultation': true, 'unlocked': <String>[]},
  'demo_videos': videos,
});

class _Store implements DemoPromptStore {
  var done = false;
  @override
  Future<bool> shown() async => done;
  @override
  Future<void> markShown() async => done = true;
}

Future<List<String>> _pump(WidgetTester tester, Widget home, Me me, {_Store? store, String start = '/'}) async {
  final opened = <String>[];
  final router = GoRouter(
    initialLocation: start,
    routes: [
      GoRoute(
        path: '/',
        builder: (_, _) => Scaffold(body: home),
      ),
      GoRoute(path: '/demo', builder: (_, _) => const DemoScreen()),
    ],
  );
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        meProvider.overrideWith((_) async => me),
        demoOpenerProvider.overrideWithValue((url) async {
          opened.add(url);
          return true;
        }),
        demoPromptStoreProvider.overrideWithValue(store ?? _Store()),
        demoPlayerProvider.overrideWithValue((id) => Text('player $id')),
      ],
      child: MaterialApp.router(routerConfig: router),
    ),
  );
  await tester.pumpAndSettle();
  return opened;
}

/// Reads meProvider first (as the app has by then), then a button that offers the demo like the Brand Kit does.
class _Offer extends ConsumerWidget {
  const _Offer();
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    ref.watch(meProvider);
    return TextButton(
      onPressed: () async {
        if (await offerDemoOnce(context, ref) && context.mounted) context.push('/demo');
      },
      child: const Text('finish'),
    );
  }
}

void main() {
  testWidgets('Account card: shown with a link, opens the Demo screen; nothing without a link', (tester) async {
    await _pump(tester, WatchDemoCard(videos: _me(_india).demoVideos), _me(_india));
    expect(find.text('Watch the demo'), findsOneWidget);
    expect(find.text('How YourCounselor works, in 8 to 10 minutes. English or Hindi.'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('watch-demo')));
    await tester.pumpAndSettle();
    expect(find.text('player FaMpKtNlRbQ'), findsOneWidget);

    await _pump(tester, WatchDemoCard(videos: _me(const []).demoVideos), _me(const []));
    expect(find.byKey(const ValueKey('watch-demo')), findsNothing);
  });

  testWidgets('India: the video plays in the app; English or Hindi switches it', (tester) async {
    final opened = await _pump(tester, const SizedBox(), _me(_india), start: '/demo');
    expect(find.text('player FaMpKtNlRbQ'), findsOneWidget, reason: 'English first');
    expect(find.text('Hindi · 10 min'), findsOneWidget);
    await tester.tap(find.text('Hindi · 10 min'));
    await tester.pumpAndSettle();
    expect(find.text('player 94W_gsgHyH8'), findsOneWidget);
    expect(find.text('player FaMpKtNlRbQ'), findsNothing);
    expect(opened, isEmpty, reason: 'nothing opens outside the app');
    await tester.ensureVisible(find.byKey(const ValueKey('demo-youtube-india_hi')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('demo-youtube-india_hi')));
    await tester.pumpAndSettle();
    expect(opened, ['https://youtu.be/94W_gsgHyH8'], reason: 'Open in YouTube, if it will not play');
  });

  testWidgets('outside India: only the international video, no language choice', (tester) async {
    await _pump(tester, const SizedBox(), _me(_abroad), start: '/demo');
    expect(find.text('player bVWhYYa3Tic'), findsOneWidget);
    expect(find.byKey(const ValueKey('demo-language')), findsNothing);
  });

  testWidgets('a link that is not YouTube opens in the browser', (tester) async {
    final opened = await _pump(tester, const SizedBox(), _me(_page), start: '/demo');
    expect(find.textContaining('player'), findsNothing);
    await tester.tap(find.byKey(const ValueKey('demo-play-intl')));
    await tester.pumpAndSettle();
    expect(opened, ['https://yourcounselor.in/app-tour']);
  });

  test('YouTube links of every usual shape give the video id; anything else none', () {
    for (final u in [
      'https://youtu.be/FaMpKtNlRbQ',
      'https://youtu.be/FaMpKtNlRbQ?si=abc',
      'https://www.youtube.com/watch?v=FaMpKtNlRbQ&t=5',
      'https://m.youtube.com/watch?v=FaMpKtNlRbQ',
      'https://www.youtube.com/embed/FaMpKtNlRbQ',
      'https://youtube.com/shorts/FaMpKtNlRbQ',
    ]) {
      expect(youtubeId(u), 'FaMpKtNlRbQ', reason: u);
    }
    for (final u in ['https://yourcounselor.in/x', 'https://youtu.be/', 'https://youtu.be/bad"id<x>', 'nonsense']) {
      expect(youtubeId(u), isNull, reason: u);
    }
  });

  testWidgets('after the Brand Kit: offered once; Watch opens the demo, Skip does not', (tester) async {
    final store = _Store();
    await _pump(tester, const _Offer(), _me(_india), store: store);
    await tester.tap(find.text('finish'));
    await tester.pumpAndSettle();
    expect(find.text('Your Brand Kit is ready'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('demo-watch')));
    await tester.pumpAndSettle();
    expect(find.text('player FaMpKtNlRbQ'), findsOneWidget);

    // A second time: not offered again.
    await _pump(tester, const _Offer(), _me(_india), store: store);
    await tester.tap(find.text('finish'));
    await tester.pumpAndSettle();
    expect(find.text('Your Brand Kit is ready'), findsNothing);
  });

  testWidgets('Skip for now stays where you are', (tester) async {
    await _pump(tester, const _Offer(), _me(_india));
    await tester.tap(find.text('finish'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('demo-skip')));
    await tester.pumpAndSettle();
    expect(find.text('finish'), findsOneWidget);
    expect(find.textContaining('player'), findsNothing);
  });

  testWidgets('no prompt when there is no demo link yet', (tester) async {
    final store = _Store();
    await _pump(tester, const _Offer(), _me(const []), store: store);
    await tester.tap(find.text('finish'));
    await tester.pumpAndSettle();
    expect(find.text('Your Brand Kit is ready'), findsNothing);
    expect(store.done, isFalse, reason: 'still offered once a link is added');
  });
}
