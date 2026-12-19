import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:image_picker/image_picker.dart';
import 'package:your_counselor/core/api/api_exceptions.dart';
import 'package:your_counselor/core/growth/reel_studio.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/growth/reels/reel_studio_screen.dart';

class FakeReels implements ReelStudioRepository {
  FakeReels({this.pay = false, this.failUpload = false});

  final bool pay;
  final bool failUpload;
  final List<String> discarded = [];
  ReelOptions? created;
  bool uploaded = false;
  Map<String, String>? fixes;
  bool deleted = false;
  final List<ReelJob> script = [const ReelJob(id: 'j1', status: 'awaiting_review', step: 'review')];

  @override
  Future<ReelCredits> credits() async => const ReelCredits(pricing: true, credits: 0, offer: ReelOffer(price: 3900));

  @override
  Future<ReelJob> create(ReelOptions options, {required String contentType, required int size}) async {
    created = options;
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

Widget _app(FakeReels fake, String path) => ProviderScope(
  overrides: [
    reelStudioRepositoryProvider.overrideWithValue(fake),
    reelCreditsProvider.overrideWith((ref) => fake.credits()),
  ],
  child: MaterialApp(
    home: ReelStudioScreen(initialPath: path, pollEvery: const Duration(milliseconds: 20)),
  ),
);

void main() {
  testWidgets('no-client tick required; words checked; both downloads offered; Done deletes', (tester) async {
    _tall(tester);
    final fake = FakeReels();
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.pumpAndSettle();

    final make = find.byKey(const ValueKey('rs-make'));
    await tester.ensureVisible(make);
    expect(tester.widget<FilledButton>(make).onPressed, isNull, reason: 'the no-client tick comes first');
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

  testWidgets('no credit: a clear message and Complete reels to buy in any number', (tester) async {
    _tall(tester);
    final fake = FakeReels(pay: true);
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('rs-no-client')));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const ValueKey('rs-make')));
    await tester.tap(find.byKey(const ValueKey('rs-make')));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pump();
    expect(find.textContaining('You need a Complete reel credit'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const ValueKey('rs-qty-plus')));
    await tester.tap(find.byKey(const ValueKey('rs-qty-plus')));
    await tester.tap(find.byKey(const ValueKey('rs-qty-plus')));
    await tester.pump();
    expect(find.text('Buy · ₹117'), findsOneWidget, reason: '3 × ₹39');
  });

  testWidgets('the size and limit are shown; a refused upload says why and is removed', (tester) async {
    _tall(tester);
    final fake = FakeReels(failUpload: true);
    final path = await tester.runAsync(_video);
    await tester.pumpWidget(_app(fake, path!));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pumpAndSettle();
    expect(find.textContaining('1 KB'), findsOneWidget, reason: 'size of the chosen video');
    expect(find.textContaining('max 600.0 MB'), findsOneWidget);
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
    expect(find.text('Suggested'), findsOneWidget);
    final noor = find.byKey(const ValueKey('rs-vibe-noor'));
    await tester.scrollUntilVisible(
      noor,
      200,
      scrollable: find.descendant(of: find.byKey(const ValueKey('rs-vibes')), matching: find.byType(Scrollable)),
    );
    await tester.tap(noor);
    await tester.tap(find.byKey(const ValueKey('rs-cap-one_word')));
    await tester.tap(find.byKey(const ValueKey('rs-lang-hinglish')));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const ValueKey('rs-spellings')));
    await tester.enterText(find.byKey(const ValueKey('rs-spellings')), 'Meera, pen');
    await tester.enterText(find.byKey(const ValueKey('rs-notes')), 'Show a pen when I say write');
    await tester.tap(find.byKey(const ValueKey('rs-voice')));
    await tester.ensureVisible(find.byKey(const ValueKey('rs-check-words')));
    await tester.tap(find.byKey(const ValueKey('rs-check-words')));
    await tester.ensureVisible(find.byKey(const ValueKey('rs-no-client')));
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
    expect(const ReelOptions().toJson()['check_words'], false, reason: 'off unless the counsellor chooses it');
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
