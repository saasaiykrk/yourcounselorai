import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:image_picker/image_picker.dart';
import 'package:your_counselor/core/api/api_exceptions.dart';
import 'package:your_counselor/core/growth/credits.dart';
import 'package:your_counselor/core/growth/post_kit.dart';
import 'package:your_counselor/core/growth/reel_studio.dart';
import 'package:your_counselor/core/growth/reels.dart' show ShareOutcome;
import 'package:your_counselor/core/growth/scripts.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/growth/reels/reel_studio_screen.dart';

class FakeReels implements ReelStudioRepository {
  FakeReels({this.pay = false, this.failUpload = false, this.maxSeconds = 600, this.have = 20});

  final bool pay;

  /// Credits the counsellor has (today's free ones included).
  final int have;
  double? sentSeconds;
  final int maxSeconds;
  final bool failUpload;
  final List<String> discarded = [];
  ReelOptions? created;
  bool uploaded = false;
  Map<String, String>? fixes;
  bool deleted = false;
  final List<ReelJob> script = [const ReelJob(id: 'j1', status: 'awaiting_review', step: 'review')];

  @override
  Future<ReelCredits> credits() async => ReelCredits(
    pricing: true,
    credits: have,
    offers: const [GrowthPackOffer(price: 3900, credits: 4, days: 365, plan: 'reel_pack', maxQuantity: 5)],
    maxSeconds: maxSeconds,
    maxBytes: maxSeconds > 600 ? 3 * 1024 * 1024 * 1024 : reelMaxBytes,
  );

  @override
  Future<ReelJob> create(ReelOptions options, {required String contentType, required int size, double? seconds}) async {
    created = options;
    sentSeconds = seconds;
    return const ReelJob(id: 'j1', status: 'awaiting_upload', uploadUrl: 'https://upload.test/x');
  }

  @override
  Future<void> upload(ReelJob job, XFile file, {void Function(double progress)? onProgress}) async {
    if (failUpload) {
      throw DioException(
        requestOptions: RequestOptions(path: '/x'),
        response: Response<void>(requestOptions: RequestOptions(path: '/x'), statusCode: 403),
      );
    }
    uploaded = true;
    onProgress?.call(1);
  }

  @override
  Future<ReelJob> start(String id) async {
    if (pay) throw const PaymentRequired(message: 'pay');
    return const ReelJob(
      id: 'j1',
      status: 'running',
      steps: ['Writing down every word'],
      stepLabel: 'Writing down every word',
    );
  }

  @override
  Future<ReelJob> job(String id) async => script.isNotEmpty ? script.removeAt(0) : _done;

  @override
  Future<List<ReelLine>> transcript(String id) async => const [
    ReelLine(0, 1, 0.1, 'Hi meera.'),
    ReelLine(2, 4, 65, 'Write with a pain.'),
  ];

  @override
  Future<ReelJob> fixTranscript(String id, Map<String, String> lines) async {
    fixes = lines;
    return const ReelJob(id: 'j1', status: 'queued');
  }

  @override
  Future<void> done(String id) async => deleted = true;

  @override
  Future<void> discard(String id) async => discarded.add(id);

  Map<String, Object?>? coverAsked;
  String? coverRefusal;

  @override
  Future<ReelJob> makeCover(
    String id, {
    int? frame,
    XFile? picture,
    String headline = '',
    bool firstFrame = false,
  }) async {
    if (coverRefusal != null) throw BillingRefused(code: 'cover_headline', message: coverRefusal!, status: 422);
    coverAsked = {'frame': frame, 'picture': picture?.name, 'headline': headline, 'first': firstFrame};
    script.add(withCover(pending: false, version: 2, headline: headline, frame: frame, first: firstFrame));
    return withCover(pending: true, headline: headline, frame: frame, first: firstFrame);
  }

  static ReelJob withCover({
    bool pending = false,
    int version = 1,
    String headline = 'Small steps help',
    int? frame = 1,
    bool first = false,
  }) => ReelJob(
    id: 'j1',
    status: 'done',
    downloads: const {
      'reel_1080': 'https://x/1',
      'cover': 'https://x/3',
      'cover_youtube': 'https://x/4',
      'cand_00': 'https://x/c0',
      'cand_01': 'https://x/c1',
      'cand_02': 'https://x/c2',
    },
    cover: ReelCover(
      headline: headline,
      source: 'design',
      frame: frame,
      firstFrame: first,
      version: version,
      moments: const [1.2, 9.5, 20.0],
      pending: pending,
    ),
  );

  static const _done = ReelJob(
    id: 'j1',
    status: 'done',
    downloads: {'reel_1080': 'https://x/1', 'reel_1080_nomusic': 'https://x/2', 'cover': 'https://x/3'},
    postCaption: 'Notice the thought.',
  );
}

Future<String> _video() async {
  final f = File('${Directory.systemTemp.createTempSync('reel').path}/take.mp4')..writeAsBytesSync([1, 2, 3]);
  return f.path;
}

void _tall(WidgetTester tester) {
  tester.view.physicalSize = const Size(1200, 4000);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
}

class FakePoster implements ReelPoster {
  FakePoster({this.canSave = true});

  @override
  final bool canSave;
  final List<(String, bool)> saved = [];
  final List<(String, String)> shared = [];

  @override
  Future<String> fetch(String url, String name) async => '/tmp/$name';

  @override
  Future<void> save(String path, {required bool video}) async => saved.add((path, video));

  @override
  Future<ShareOutcome> share(String path, {required String text}) async {
    shared.add((path, text));
    return ShareOutcome.chosen;
  }
}

Widget _app(
  FakeReels fake,
  String path, {
  GrowthScript? script,
  FakePoster? poster,
  List<String>? planAsked,
  double? seconds,
}) => ProviderScope(
  overrides: [
    videoSecondsProvider.overrideWithValue((p) async => seconds),
    scriptEditPlanProvider.overrideWithValue((id) async {
      planAsked?.add(id);
      return 'Never sleep|TEXT|"RACING MIND" in plain white|||2';
    }),
    reelStudioRepositoryProvider.overrideWithValue(fake),
    reelCreditsProvider.overrideWith((ref) => fake.credits()),
    reelPosterProvider.overrideWithValue(poster ?? FakePoster()),
  ],
  child: MaterialApp(
    home: ReelStudioScreen(initialPath: path, script: script, pollEvery: const Duration(milliseconds: 20)),
  ),
);

/// From the setup screen straight to a finished reel (no spelling check).
Future<void> _toResult(WidgetTester tester) async {
  await _ensureFormat(tester);
  await tester.tap(find.byKey(const ValueKey('rs-no-client')));
  await tester.pump();
  await tester.ensureVisible(find.byKey(const ValueKey('rs-make')));
  await tester.tap(find.byKey(const ValueKey('rs-make')));
  await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
  await tester.pump(const Duration(milliseconds: 30));
  await tester.pump();
}

/// Picks Full screen if no format is chosen yet (owner, 25 Dec 2026: asked every time before "Make my reel").
Future<void> _ensureFormat(WidgetTester tester, [String kind = 'full']) async {
  if (find.byKey(const ValueKey('rs-need-format')).evaluate().isEmpty) return;
  final f = find.byKey(ValueKey('rs-format-$kind'));
  await tester.ensureVisible(f);
  await tester.tap(f);
  await tester.pump();
}

/// Opens "More options" (and "Advanced" for the edit list): owner, 25 Dec 2026, a first-time counsellor sees only
/// the video and "Make my reel".
Future<void> _more(WidgetTester tester, {bool advanced = false}) async {
  await _ensureFormat(tester);
  await tester.ensureVisible(find.text('More options'));
  await tester.tap(find.text('More options'));
  await tester.pumpAndSettle();
  if (advanced) {
    await tester.ensureVisible(find.text('Advanced: your own edit list'));
    await tester.tap(find.text('Advanced: your own edit list'));
    await tester.pumpAndSettle();
  }
}

void main() {
  test('video edits use credits, 2 a minute; today\'s free ones count', () {
    // Owner, 26 Dec 2026: one wallet; the credits number already includes today's free ones.
    final c = ReelCredits.fromJson({
      'pricing': true, 'credits': 4, 'daily': true, 'daily_total': 4, 'daily_left': 4, 'per_minute': 2, //
      'grace_seconds': 10, 'max_seconds': 600, 'max_bytes': 3221225472, 'max_covers': 5,
      'offers': [
        {'plan': 'reel_pack', 'quantity': 1, 'max_quantity': 5, 'credits': 4, 'price': 3900, 'days': 365},
      ],
    });
    expect((c.daily, c.dailyLeft, c.canEdit, c.maxSeconds, c.maxCovers), (true, 4, true, 600, 5));
    expect((c.needed(50), c.needed(70), c.needed(71), c.needed(160), c.needed(null)), (2, 2, 4, 6, 2));
    expect(c.offer!.topUp, isTrue);
    expect(ReelCredits.fromJson({'pricing': true, 'credits': 1}).canEdit, isFalse, reason: 'under a minute\'s worth');
  });

  testWidgets('before editing, the format, look and caption style are asked; Make waits for a format', (tester) async {
    _tall(tester);
    final fake = FakeReels();
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.pumpAndSettle();
    for (final k in ['rs-format-full', 'rs-format-stage', 'rs-format-original', 'rs-vibes', 'rs-cap-bold']) {
      expect(find.byKey(ValueKey(k)), findsOneWidget, reason: '$k is on the main screen, not hidden');
    }
    expect(find.byKey(const ValueKey('rs-edit-list')), findsNothing);
    expect(find.text('More options'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const ValueKey('rs-no-client')));
    await tester.tap(find.byKey(const ValueKey('rs-no-client')));
    await tester.pump();
    final make = find.byKey(const ValueKey('rs-make'));
    expect(tester.widget<ButtonStyleButton>(make).onPressed, isNull, reason: 'no format chosen yet');
    expect(find.byKey(const ValueKey('rs-need-format')), findsOneWidget);
    // Full screen shows three real moments of each look; half and half one.
    final strip = find.descendant(
      of: find.byKey(const ValueKey('rs-vibe-clean_explainer')),
      matching: find.byType(Image),
    );
    expect(strip, findsNWidgets(3));
    await tester.ensureVisible(find.byKey(const ValueKey('rs-format-stage')));
    await tester.tap(find.byKey(const ValueKey('rs-format-stage')));
    await tester.pump();
    expect(strip, findsOneWidget);
    expect(find.byKey(const ValueKey('rs-need-format')), findsNothing);
    expect(tester.widget<ButtonStyleButton>(make).onPressed, isNotNull);
    await tester.ensureVisible(make);
    await tester.tap(make);
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pump();
    expect((fake.created!.shape, fake.created!.layout), ('9:16', 'stage'));
  });

  testWidgets('captions can show every word or key words only', (tester) async {
    _tall(tester);
    final fake = FakeReels();
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.pumpAndSettle();
    expect(const ReelOptions().toJson().containsKey('caption_words'), isFalse, reason: 'every word by default');
    await tester.ensureVisible(find.byKey(const ValueKey('rs-words-key')));
    await tester.tap(find.byKey(const ValueKey('rs-words-key')));
    await tester.pump();
    expect(find.textContaining('Only the keywords show'), findsOneWidget);
    await _toResult(tester);
    expect(fake.created!.toJson()['caption_words'], 'key');
  });

  testWidgets('the credits a video needs are shown before upload; over 10 minutes it is stopped', (tester) async {
    // Owner, 26 Dec 2026: never stopped by length up to 10 minutes; charged 2 credits a minute, shown first.
    _tall(tester);
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(FakeReels(), path!, seconds: 160));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pumpAndSettle();
    expect(find.textContaining('2:40 · '), findsOneWidget);
    expect(find.text('Uses 6 credits to edit · you have 20'), findsOneWidget);
    expect(find.byKey(const ValueKey('rs-shorts-note')), findsNothing, reason: 'under 3 minutes');
    await tester.pumpWidget(KeyedSubtree(key: UniqueKey(), child: _app(FakeReels(), path, seconds: 200)));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pumpAndSettle();
    expect(find.textContaining('Instagram Reels and YouTube Shorts allow up to 3 minutes'), findsOneWidget);
    final fake = FakeReels();
    await tester.pumpWidget(KeyedSubtree(key: UniqueKey(), child: _app(fake, path, seconds: 612)));
    await tester.pumpAndSettle();
    expect(find.textContaining('10:12 long: videos can be up to 10 minutes'), findsOneWidget);
    await _ensureFormat(tester);
    await tester.tap(find.byKey(const ValueKey('rs-no-client')));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const ValueKey('rs-make')));
    expect(tester.widget<FilledButton>(find.byKey(const ValueKey('rs-make'))).onPressed, isNull);
    expect(fake.created, isNull, reason: 'nothing uploaded');
  });

  testWidgets('Caption position: its own option after Caption style; the choice is sent', (tester) async {
    _tall(tester);
    final fake = FakeReels();
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.pumpAndSettle();
    expect(const ReelOptions().toJson().containsKey('caption_place'), isFalse, reason: 'auto by default');
    expect(find.text('Caption position'), findsOneWidget);
    expect(
      tester.getTopLeft(find.text('Caption position')).dy,
      greaterThan(tester.getTopLeft(find.text('Caption style')).dy),
      reason: 'right after Caption style',
    );
    for (final p in ['auto', 'top', 'middle', 'bottom']) {
      expect(find.byKey(ValueKey('rs-place-$p')), findsOneWidget);
    }
    await tester.ensureVisible(find.byKey(const ValueKey('rs-place-bottom')));
    await tester.tap(find.byKey(const ValueKey('rs-place-bottom')));
    await tester.pump();
    expect(find.textContaining("just above Instagram's name"), findsOneWidget);
    await _toResult(tester);
    expect(fake.created!.toJson()['caption_place'], 'bottom');
  });

  testWidgets('captions in another language: Tamil is sent, and keywords only is for the core languages', (
    tester,
  ) async {
    _tall(tester);
    final fake = FakeReels();
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('rs-words-key')), findsOneWidget);
    await _more(tester);
    await tester.ensureVisible(find.byKey(const ValueKey('rs-lang-other')));
    await tester.tap(find.byKey(const ValueKey('rs-lang-other')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Tamil · தமிழ்').last);
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('rs-words-key')), findsNothing, reason: 'keywords need word lists: en, hi');
    await _toResult(tester);
    expect(fake.created!.toJson()['language'], 'ta');
  });

  testWidgets('"As recorded" keeps the video\'s shape in full view', (tester) async {
    _tall(tester);
    final fake = FakeReels();
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.pumpAndSettle();
    await _ensureFormat(tester, 'original');
    await _toResult(tester);
    expect((fake.created!.shape, fake.created!.layout), ('original', 'full'));
  });

  testWidgets('sizes are named by platform with their pixels; the choice is sent and explained', (tester) async {
    _tall(tester);
    final fake = FakeReels();
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.pumpAndSettle();
    await _ensureFormat(tester, 'original');
    await _more(tester);

    expect(find.text('Reel / Short · 1080×1920'), findsOneWidget);
    expect(find.text('YouTube video · 1920×1080'), findsOneWidget);
    expect(find.textContaining('keeps the shape it was recorded in'), findsOneWidget);
    final yt = find.byKey(const ValueKey('rs-shape-16:9'));
    await tester.ensureVisible(yt);
    await tester.tap(yt);
    await tester.pump();
    expect(find.textContaining('normal YouTube video'), findsOneWidget);

    await _ensureFormat(tester);
    await tester.tap(find.byKey(const ValueKey('rs-no-client')));
    await tester.pump();
    final make = find.byKey(const ValueKey('rs-make'));
    await tester.ensureVisible(make);
    await tester.tap(make);
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pump();
    expect(fake.created!.shape, '16:9');
  });

  testWidgets('no-client tick required; words checked; both downloads offered; Done deletes', (tester) async {
    _tall(tester);
    final fake = FakeReels();
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.pumpAndSettle();
    await _ensureFormat(tester, 'original');

    final make = find.byKey(const ValueKey('rs-make'));
    await tester.ensureVisible(make);
    expect(tester.widget<FilledButton>(make).onPressed, isNull, reason: 'the no-client tick comes first');
    await _ensureFormat(tester);
    await tester.tap(find.byKey(const ValueKey('rs-no-client')));
    await tester.pump();
    await tester.ensureVisible(make);
    await tester.tap(make);
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pump();
    expect(fake.uploaded, isTrue);
    expect(fake.created!.shape, 'original', reason: 'the recording keeps its shape unless asked');

    await tester.pump(const Duration(milliseconds: 30));
    await tester.pump();
    expect(find.text('Quick spelling check'), findsOneWidget);
    expect(find.text('1:05'), findsOneWidget, reason: 'each sentence shows its time');
    await tester.tap(find.byKey(const ValueKey('rs-line-2-4')));
    await tester.pump();
    await tester.enterText(find.byKey(const ValueKey('rs-line-edit-2-4')), 'Write with a pen.');
    await tester.tap(find.byKey(const ValueKey('rs-words-ok')));
    await tester.pump();
    expect(fake.fixes, {'2-4': 'Write with a pen.'});

    await tester.pump(const Duration(milliseconds: 30));
    await tester.pump();
    expect(find.text('Fresh out of the edit room'), findsOneWidget);
    expect(find.byKey(const ValueKey('rs-save')), findsOneWidget);
    expect(find.byKey(const ValueKey('rs-save-nomusic')), findsOneWidget, reason: 'music-free copy for Instagram');
    await tester.ensureVisible(find.byKey(const ValueKey('rs-done')));
    await tester.tap(find.byKey(const ValueKey('rs-done')));
    await tester.pump();
    expect(fake.deleted, isTrue);
  });

  testWidgets('not enough credits: told before uploading, with top-ups of 4 to buy', (tester) async {
    _tall(tester);
    final fake = FakeReels(have: 2);
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!, seconds: 160));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pumpAndSettle();
    await _ensureFormat(tester);
    await tester.tap(find.byKey(const ValueKey('rs-no-client')));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const ValueKey('rs-make')));
    expect(find.text('Make my reel · 6 credits'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('rs-make')));
    await tester.pump();
    expect(find.textContaining('This video needs 6 credits. You have 2.'), findsOneWidget);
    expect(fake.created, isNull, reason: 'nothing uploaded');
    await tester.ensureVisible(find.byKey(const ValueKey('rs-qty-plus')));
    await tester.tap(find.byKey(const ValueKey('rs-qty-plus')));
    await tester.pump();
    expect(find.text('Buy 8 credits · ₹78'), findsOneWidget, reason: '2 top-ups of 4 credits');
    await tester.enterText(find.byKey(const ValueKey('rs-qty')), '9');
    await tester.pump();
    expect(find.text('Buy 20 credits · ₹195'), findsOneWidget, reason: 'up to 5 top-ups');
  });

  testWidgets('the server refuses for credits: a clear message, nothing kept', (tester) async {
    _tall(tester);
    final fake = FakeReels(pay: true);
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!, seconds: 40));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pumpAndSettle();
    await _ensureFormat(tester);
    await tester.tap(find.byKey(const ValueKey('rs-no-client')));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const ValueKey('rs-make')));
    await tester.tap(find.byKey(const ValueKey('rs-make')));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pump();
    expect(find.textContaining('needs more credits than you have'), findsOneWidget);
    expect(fake.sentSeconds, 40, reason: 'the length the phone read goes to the server');
    expect(fake.discarded, ['j1']);
  });

  testWidgets('the size and limit are shown; a refused upload says why and is removed', (tester) async {
    _tall(tester);
    final fake = FakeReels(failUpload: true);
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pumpAndSettle();
    expect(find.textContaining('1 KB'), findsOneWidget, reason: 'size of the chosen video');
    expect(find.textContaining('max 3072.0 MB'), findsOneWidget);
    await _ensureFormat(tester);
    await tester.tap(find.byKey(const ValueKey('rs-no-client')));
    await tester.pump();
    await tester.tap(find.byKey(const ValueKey('rs-make')));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pump();
    expect(find.textContaining('refused (403)'), findsOneWidget);
    expect(fake.discarded, ['j1'], reason: 'the attempt stops counting as in progress');
  });

  testWidgets('vibes are picture cards; caption style, language and extras reach the request', (tester) async {
    _tall(tester);
    final fake = FakeReels();
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.pumpAndSettle();
    await _more(tester);
    expect(find.text('Suggested'), findsOneWidget);
    final noor = find.byKey(const ValueKey('rs-vibe-noor'));
    await tester.ensureVisible(find.byKey(const ValueKey('rs-vibes')));
    await tester.dragUntilVisible(noor, find.byKey(const ValueKey('rs-vibes')), const Offset(-300, 0));
    await tester.ensureVisible(noor);
    await tester.pumpAndSettle();
    await tester.tap(noor);
    await tester.ensureVisible(find.byKey(const ValueKey('rs-cap-one_word')));
    await tester.tap(find.byKey(const ValueKey('rs-cap-one_word')));
    await tester.ensureVisible(find.byKey(const ValueKey('rs-lang-hinglish')));
    await tester.tap(find.byKey(const ValueKey('rs-lang-hinglish')));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const ValueKey('rs-spellings')));
    await tester.enterText(find.byKey(const ValueKey('rs-spellings')), 'Meera, pen');
    await tester.enterText(find.byKey(const ValueKey('rs-notes')), 'Show a pen when I say write');
    await tester.tap(find.byKey(const ValueKey('rs-voice')));
    await tester.ensureVisible(find.byKey(const ValueKey('rs-track')));
    await tester.tap(find.byKey(const ValueKey('rs-track')));
    await tester.pumpAndSettle();
    await tester.tap(find.text(reelTracks['soft_piano']!).last);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('rs-music-level-low')));
    await tester.tap(find.byKey(const ValueKey('rs-music-level-low')));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const ValueKey('rs-check-words')));
    await tester.tap(find.byKey(const ValueKey('rs-check-words')));
    await tester.ensureVisible(find.byKey(const ValueKey('rs-no-client')));
    await _ensureFormat(tester);
    await tester.tap(find.byKey(const ValueKey('rs-no-client')));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const ValueKey('rs-make')));
    await tester.tap(find.byKey(const ValueKey('rs-make')));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pump();
    final j = fake.created!.toJson();
    expect(j['preset'], 'noor');
    expect(j['caption_style'], 'one_word');
    expect(j['language'], 'hinglish');
    expect(j['spellings'], ['Meera', 'pen']);
    expect(j['notes'], 'Show a pen when I say write');
    expect(j['studio_voice'], false);
    expect(j['check_words'], true);
    expect((j['music'], j['music_level']), ('soft_piano', 'low'));
    expect(const ReelOptions().toJson().containsKey('music_level'), isFalse, reason: 'medium is the default');
    expect(reelTracks.length, 50);
    expect(const ReelOptions().music, 'auto', reason: 'the editor chooses unless the counsellor picks');
    expect(const ReelOptions().toJson()['check_words'], false, reason: 'off unless the counsellor chooses it');
  });

  testWidgets('an edit list is pasted, counted and sent; it does not lift the 10-minute limit', (tester) async {
    _tall(tester);
    final fake = FakeReels();
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pumpAndSettle();
    await _more(tester, advanced: true);
    expect(
      find.textContaining('Up to 10 minutes').evaluate().isNotEmpty ||
          find.textContaining('max 3072.0 MB').evaluate().isNotEmpty,
      isTrue,
    );
    const list =
        '# spoken | type | what | search | backup | seconds\n'
        'Main psychologist hoon|TEXT|Small name strip, lower left: your name, Psychologist|None|None|4\n'
        'Do baatein aur|FACE|Face only. No music, no effects|None|None|9\n'
        'not a row at all';
    await tester.ensureVisible(find.byKey(const ValueKey('rs-edit-list')));
    await tester.enterText(find.byKey(const ValueKey('rs-edit-list')), list);
    await tester.pump();
    expect(find.text('2 lines read'), findsOneWidget);
    // The limit line sits near the top; scroll back up to it (the options above the list grew).
    await tester.dragUntilVisible(
      find.textContaining('up to 10 minutes, max 3072.0 MB'),
      find.byType(Scrollable).first,
      const Offset(0, 300),
    );
    expect(find.textContaining('up to 10 minutes, max 3072.0 MB'), findsOneWidget, reason: 'owner: 10 minutes');
    await tester.ensureVisible(find.byKey(const ValueKey('rs-no-client')));
    await _ensureFormat(tester);
    await tester.tap(find.byKey(const ValueKey('rs-no-client')));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const ValueKey('rs-make')));
    await tester.tap(find.byKey(const ValueKey('rs-make')));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pump();
    expect(fake.created!.toJson()['edit_list'], startsWith('# spoken'));
    expect(const ReelOptions().toJson().containsKey('edit_list'), isFalse);
  });

  testWidgets('the edit plan from my script is used only when chosen', (tester) async {
    _tall(tester);
    final fake = FakeReels();
    final asked = <String>[];
    final path = await tester.runAsync(_video);
    final script = GrowthScript.fromJson(previewScriptJson('s1', 'REL-001', status: 'approved'));
    await tester.pumpWidget(_app(fake, path!, script: script, planAsked: asked));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pumpAndSettle();
    await _more(tester, advanced: true);
    expect(asked, isEmpty, reason: 'nothing changes unless the counsellor asks');
    expect(find.textContaining('ready to send (up to 10 minutes'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const ValueKey('rs-list-script')));
    await tester.tap(find.byKey(const ValueKey('rs-list-script')));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
    await tester.pump();
    expect(asked, ['s1']);
    expect(find.text('1 lines read'), findsOneWidget);
    expect(find.byKey(const ValueKey('rs-list-script')), findsNothing);
  });

  testWidgets('admins may send videos up to 15 minutes', (tester) async {
    _tall(tester);
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(FakeReels(maxSeconds: 900), path!));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pumpAndSettle();
    expect(find.textContaining('up to 15 minutes, max 3072.0 MB'), findsOneWidget);
    expect(ReelCredits.fromJson({'max_seconds': 900}).maxSeconds, 900);
    expect(ReelCredits.fromJson({}).maxSeconds, 600, reason: 'counsellors: 10 minutes');
  });

  test('the edit-list report is read from the result', () {
    final j = ReelJob.fromJson({
      'id': 'j1',
      'status': 'done',
      'result': {
        'edit_list': {
          'rows': 60,
          'done': 40,
          'later': {'chart': 8, 'stock': 10, 'image': 1, 'draw': 1},
          'not_found': [7, 9],
          'helpline_parts_removed': 1,
        },
      },
    });
    expect((j.editList!.done, j.editList!.rows, j.editList!.later['stock']), (40, 60, 10));
    expect(j.editList!.notFound, [7, 9]);
    expect(reelEditListRows('a|TEXT|b\nc|WRONG|d\n#x|FACE|y'), 1);
  });

  testWidgets('cover: pick a moment, edit the headline, first frame; then it is made and both sizes saved', (
    tester,
  ) async {
    _tall(tester);
    final fake = FakeReels();
    fake.script
      ..clear()
      ..add(FakeReels.withCover());
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.pumpAndSettle();
    await _ensureFormat(tester);
    await tester.tap(find.byKey(const ValueKey('rs-no-client')));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const ValueKey('rs-make')));
    await tester.tap(find.byKey(const ValueKey('rs-make')));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pump(const Duration(milliseconds: 30));
    await tester.pump();
    expect(find.byKey(const ValueKey('rs-cover-card')), findsOneWidget);
    expect(find.byKey(const ValueKey('rs-cover-yt')), findsOneWidget, reason: 'a YouTube thumbnail too');
    expect(find.byKey(const ValueKey('rs-save-cover')), findsOneWidget);
    expect(find.byKey(const ValueKey('rs-save-cover-yt')), findsOneWidget);
    expect(find.text('✓ 0:10'), findsOneWidget, reason: 'the chosen moment is ticked');
    expect(
      tester.widget<TextField>(find.byKey(const ValueKey('rs-cover-headline'))).controller!.text,
      'Small steps help',
      reason: "the script's headline to start with",
    );

    await tester.ensureVisible(find.byKey(const ValueKey('rs-moment-2')));
    await tester.tap(find.byKey(const ValueKey('rs-moment-2')));
    await tester.enterText(
      find.byKey(const ValueKey('rs-cover-headline')),
      'one two three four five six seven eight nine ten',
    );
    await tester.pump();
    expect(find.textContaining('Too long: 10 words'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const ValueKey('rs-cover-make')));
    expect(tester.widget<FilledButton>(find.byKey(const ValueKey('rs-cover-make'))).onPressed, isNull);
    await tester.enterText(find.byKey(const ValueKey('rs-cover-headline')), 'Sleep better tonight');
    await tester.pump();
    expect(find.textContaining('3 words · 4 or 5 read best'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const ValueKey('rs-cover-first')));
    await tester.tap(find.byKey(const ValueKey('rs-cover-first')));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const ValueKey('rs-cover-make')));
    await tester.tap(find.byKey(const ValueKey('rs-cover-make')));
    await tester.pump();
    expect(fake.coverAsked, {'frame': 2, 'picture': null, 'headline': 'Sleep better tonight', 'first': true});
    expect(find.byKey(const ValueKey('rs-cover-pending')), findsOneWidget);
    await tester.pump(const Duration(milliseconds: 30));
    await tester.pump();
    expect(find.byKey(const ValueKey('rs-cover-pending')), findsNothing, reason: 'polled until made');
    expect(find.byKey(const ValueKey('rs-cover-v2')), findsOneWidget, reason: 'the new cover is shown');
  });

  testWidgets("cover: the Ethics Guard's message is shown; an upload needs the no-client tick", (tester) async {
    _tall(tester);
    final fake = FakeReels()..coverRefusal = 'No guarantees or cure claims. Describe what you offer.';
    fake.script
      ..clear()
      ..add(FakeReels.withCover());
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.pumpAndSettle();
    await _ensureFormat(tester);
    await tester.tap(find.byKey(const ValueKey('rs-no-client')));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const ValueKey('rs-make')));
    await tester.tap(find.byKey(const ValueKey('rs-make')));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pump(const Duration(milliseconds: 30));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const ValueKey('rs-cover-make')));
    await tester.tap(find.byKey(const ValueKey('rs-cover-make')));
    await tester.pump();
    expect(find.text('No guarantees or cure claims. Describe what you offer.'), findsOneWidget);
  });

  testWidgets("post kit: the approved script's caption, pinned comment and keyword reply; one tap saves and shares", (
    tester,
  ) async {
    _tall(tester);
    final fake = FakeReels();
    fake.script
      ..clear()
      ..add(FakeReels.withCover());
    final poster = FakePoster();
    final script = GrowthScript.fromJson(previewScriptJson('s1', 'REL-001', status: 'approved'));
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!, script: script, poster: poster));
    await tester.pumpAndSettle();
    expect(fake.created, isNull);
    await _toResult(tester);
    expect(fake.created!.script, contains('Never argue again'), reason: "the script's words are compared");
    expect(find.text('From your approved script.'), findsOneWidget);
    expect(find.text(script.captionText), findsOneWidget);
    expect(find.text("Comment LISTEN and I'll send you the checklist."), findsOneWidget);
    expect(find.text('Reply to people who comment LISTEN'), findsOneWidget);
    expect(find.text('Why your partner stops listening mid-fight'), findsOneWidget, reason: 'YouTube title');

    await tester.ensureVisible(find.byKey(const ValueKey('rs-post-ig')));
    await tester.tap(find.byKey(const ValueKey('rs-post-ig')));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pumpAndSettle();
    expect(poster.saved, [
      ('/tmp/reel-1080p.mp4', true),
      ('/tmp/cover-instagram.jpg', false),
    ], reason: 'the reel and cover go to the gallery');
    expect(poster.shared.single, ('/tmp/reel-1080p.mp4', script.captionText));
    expect(find.textContaining('Edit cover'), findsOneWidget);
    expect(find.textContaining('pin this comment'), findsOneWidget);
  });

  test('post kit: without a script, the editor caption; YouTube adds #Shorts to vertical reels', () {
    const job = ReelJob(id: 'a', status: 'done', postCaption: 'Notice the thought.', outputSize: '1080x1920');
    final k = PostKit.of(job, null);
    expect((k.caption, k.fromScript, k.pinnedComment), ('Notice the thought.', false, ''));
    expect(k.youtubeDescription, 'Notice the thought.\n\n#Shorts');
    const wide = ReelJob(id: 'b', status: 'done', postCaption: 'Hi', outputSize: '1920x1080');
    expect(PostKit.of(wide, null).youtubeDescription, 'Hi', reason: 'a wide video is not a Short');
  });

  test('job JSON: the cover', () {
    final j = ReelJob.fromJson({
      'id': 'a',
      'status': 'done',
      'result': {
        'cover': {
          'headline': 'Small steps',
          'source': 'frame',
          'frame': 3,
          'first_frame': true,
          'version': 4,
          'moments': [1.2, 3],
          'pending': true,
          'error': null,
        },
      },
    });
    final c = j.cover!;
    expect(
      (c.headline, c.source, c.frame, c.firstFrame, c.version, c.pending),
      ('Small steps', 'frame', 3, true, 4, true),
    );
    expect(c.moments, [1.2, 3.0]);
    expect(ReelJob.fromJson({'id': 'b', 'status': 'done'}).cover, isNull, reason: 'older reels');
    expect(reelImageType('ME.PNG'), 'image/png');
    expect(reelImageType('me.jpg'), 'image/jpeg');
  });

  test('job JSON: the spoken-words check', () {
    ReelJob job(Object? check) => ReelJob.fromJson({
      'id': 'a',
      'status': 'done',
      'result': {'word_check': check},
    });
    expect(job(null).wordCheck, isNull, reason: 'not chosen');
    expect(job(<Object>[]).wordCheck, isEmpty, reason: 'checked, nothing found');
    final f = job([
      {'message': 'No guarantees or cure claims.', 'fix': 'Describe what you offer.', 'phrase': 'cure'},
    ]).wordCheck!.single;
    expect((f.message, f.phrase), ('No guarantees or cure claims.', 'cure'));
  });

  test('job JSON: downloads, caption and warnings', () {
    final j = ReelJob.fromJson({
      'id': 'a',
      'status': 'done',
      'steps': ['x'],
      'downloads': {'reel_1080': 'u'},
      'result': {
        'post_caption': 'c',
        'warnings': ['w'],
        'to_review': 2,
      },
    });
    expect((j.downloads['reel_1080'], j.postCaption, j.toReview), ('u', 'c', 2));
    expect(j.warnings, ['w']);
    expect(const ReelOptions(script: 'Hi').toJson()['script'], 'Hi');
    expect(const ReelOptions().toJson().containsKey('caption_style'), isFalse, reason: "the vibe's own style");
    expect(reelSpellings('a, b\n${'x' * 41}, c'), ['a', 'b', 'c']);
    expect(reelClock(65.4), '1:05');
    expect(reelContentType('A.MOV'), 'video/quicktime');
  });
}
