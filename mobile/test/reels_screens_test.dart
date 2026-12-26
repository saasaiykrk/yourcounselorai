// Reel recording screens with a fake camera, player, share menu and permissions: the workspace statuses come from
// saved data; the teleprompter asks for permission just in time (denied, blocked, allowed), refuses an empty script,
// counts down, records with a timer, speeds up and slows down, and hands the take to review; review saves (after
// confirming a replace), shares through the share menu (cancelled or failed keeps the video), and confirms before
// discarding an unsaved take.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/growth/brand_kit.dart';
import 'package:your_counselor/core/growth/credits.dart';
import 'package:your_counselor/core/growth/post_kit.dart';
import 'package:your_counselor/core/growth/reels.dart';
import 'package:your_counselor/core/growth/scripts.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/core/growth/reel_studio.dart';
import 'package:your_counselor/features/growth/reels/reel_review_screen.dart';
import 'package:your_counselor/features/growth/reels/reel_studio_screen.dart';
import 'package:your_counselor/features/growth/reels/reel_workspace.dart';
import 'package:your_counselor/features/growth/reels/teleprompter_screen.dart';

class FakeStore implements ReelVideoStore {
  FakeStore({this.supported = true});
  @override
  final bool supported;
  final videos = <String, ReelVideo>{};
  final discarded = <String>[];
  bool failSave = false;
  PrompterPrefs saved = const PrompterPrefs();

  @override
  Future<ReelVideo?> video(String scriptId) async => videos[scriptId];
  @override
  Future<ReelVideo> save(String scriptId, String recordingPath, {Duration? duration, Size? size}) async {
    if (failSave) throw const ReelStorageError("Couldn't save the video. Free up some space on your phone.");
    return videos[scriptId] = ReelVideo(
      scriptId: scriptId,
      path: '/private/reels/$scriptId.mp4',
      createdAt: DateTime(2026, 12, 14, 10, 30),
      durationMs: duration?.inMilliseconds,
      bytes: 4 << 20,
    );
  }

  @override
  Future<void> delete(String scriptId) async => videos.remove(scriptId);
  @override
  Future<void> discard(String recordingPath) async => discarded.add(recordingPath);
  @override
  Future<int?> fileSize(String path) async => 3 << 20;
  @override
  Future<PrompterPrefs> prefs() async => saved;
  @override
  Future<void> savePrefs(PrompterPrefs prefs) async => saved = prefs;
}

class FakePermissions implements ReelPermissions {
  FakePermissions(this.state, {this.answer});
  MediaPermission state;
  MediaPermission? answer;
  int settingsOpened = 0;
  @override
  Future<MediaPermission> status() async => state;
  @override
  Future<MediaPermission> request() async => state = answer ?? state;
  @override
  Future<bool> openSettings() async {
    settingsOpened++;
    return true;
  }
}

class FakeRecorder implements ReelRecorder {
  final opened = <String>[];
  final calls = <String>[];
  bool _open = false;
  bool failOpen = false;
  List<ReelCamera> cams = const [ReelCamera(id: 'back', front: false), ReelCamera(id: 'front', front: true)];
  Set<String> broken = {}; // cameras that throw a plain error (not a ReelCameraError)
  @override
  Future<List<ReelCamera>> cameras() async => cams;
  @override
  Future<void> open(ReelCamera camera) async {
    if (failOpen) throw const ReelCameraError("The camera couldn't start. Close other camera apps and try again.");
    if (broken.contains(camera.id)) throw StateError('busy');
    opened.add(camera.id);
    _open = true;
  }

  @override
  bool get isOpen => _open;
  @override
  Widget preview() => const ColoredBox(key: ValueKey('fake-preview'), color: Colors.blueGrey);
  @override
  bool get canPause => true;
  @override
  Future<void> start() async => calls.add('start');
  @override
  Future<void> pause() async => calls.add('pause');
  @override
  Future<void> resume() async => calls.add('resume');
  @override
  Future<RecordedTake> stop() async {
    calls.add('stop');
    return const RecordedTake(path: '/cache/REC_1.mp4', duration: Duration(seconds: 5));
  }

  @override
  Future<void> close() async => _open = false;
}

class FakePlayer implements ReelPlayer {
  final _n = ChangeNotifier();
  bool playing = false;
  @override
  Future<void> open(String path) async {}
  @override
  Duration get duration => const Duration(seconds: 42);
  @override
  Size get size => const Size(1080, 1920);
  @override
  bool get isPlaying => playing;
  @override
  Listenable get changes => _n;
  @override
  Widget view() => const SizedBox(key: ValueKey('fake-video'), width: 90, height: 160);
  @override
  Future<void> play() async => playing = true;
  @override
  Future<void> pause() async => playing = false;
  @override
  Future<void> seekToStart() async {}
  @override
  Future<void> close() async {}
}

class FakeSharer implements ReelSharer {
  ShareOutcome outcome = ShareOutcome.chosen;
  bool fail = false;
  final shared = <(String, String)>[];
  @override
  Future<ShareOutcome> shareVideo(String path, {required String text, required String subject}) async {
    if (fail) throw Exception('boom');
    shared.add((path, text));
    return outcome;
  }
}

class FakeGallery implements ReelPoster {
  bool fail = false;
  final saved = <(String, bool)>[];
  @override
  bool get canSave => true;
  @override
  Future<String> fetch(String url, String name) async => '/tmp/$name';
  @override
  Future<void> save(String path, {required bool video}) async {
    if (fail) throw Exception('no access');
    saved.add((path, video));
  }

  @override
  Future<ShareOutcome> share(String path, {required String text}) async => ShareOutcome.chosen;
}

class _CreditsRepo extends PreviewGrowthRepository {
  GrowthCredits status = const GrowthCredits();
  @override
  Future<GrowthCredits> credits() async => status;
}

class FakeAwake implements ScreenAwake {
  final calls = <bool>[];
  @override
  Future<void> keep(bool on) async => calls.add(on);
}

class Fakes {
  Fakes({MediaPermission permission = MediaPermission.granted, MediaPermission? answer, bool supported = true})
    : store = FakeStore(supported: supported),
      permissions = FakePermissions(permission, answer: answer);
  final FakeStore store;
  final FakePermissions permissions;
  final recorder = FakeRecorder();
  final sharer = FakeSharer();
  final awake = FakeAwake();
  final gallery = FakeGallery();
  final repo = _CreditsRepo();
  List<Override> extra = const [];

  List<Override> get overrides => [
    ...extra,
    reelVideoStoreProvider.overrideWithValue(store),
    reelPermissionsProvider.overrideWithValue(permissions),
    reelRecorderFactoryProvider.overrideWithValue(() => recorder),
    reelPlayerFactoryProvider.overrideWithValue(FakePlayer.new),
    reelSharerProvider.overrideWithValue(sharer),
    screenAwakeProvider.overrideWithValue(awake),
    reelPosterProvider.overrideWithValue(gallery),
    growthRepositoryProvider.overrideWithValue(repo),
  ];
}

GrowthScript _script({String status = 'approved', bool noBeats = false}) {
  final j = previewScriptJson('s1', 'REL-001', status: status);
  if (noBeats) j['script'] = {...(j['script'] as Map), 'beats': <Object>[]};
  return GrowthScript.fromJson(j);
}

Future<void> _pump(WidgetTester tester, Fakes f, Widget home, {Size size = const Size(430, 900)}) async {
  tester.view.physicalSize = size * 3;
  tester.view.devicePixelRatio = 3;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    ProviderScope(
      key: UniqueKey(),
      overrides: f.overrides,
      child: MaterialApp(home: home),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  group('Reel workspace', () {
    testWidgets('statuses come from saved data and actions follow them', (tester) async {
      final f = Fakes();
      await _pump(
        tester,
        f,
        Scaffold(
          body: SingleChildScrollView(
            child: ReelWorkspaceCard(script: _script(), onEditScript: () {}),
          ),
        ),
      );
      expect(find.text('Script ready'), findsOneWidget);
      expect(find.text('PDF not ready'), findsOneWidget);
      expect(find.text('DM reply ready'), findsOneWidget);
      expect(find.text('No video yet'), findsOneWidget);
      expect(tester.widget<OutlinedButton>(find.byKey(const ValueKey('rw-share'))).onPressed, isNull);
      expect(tester.widget<FilledButton>(find.byKey(const ValueKey('rw-record'))).onPressed, isNotNull);

      await tester.tap(find.byKey(const ValueKey('rw-pdf')));
      await tester.pump();
      expect(find.text('Make your free guide first (below).'), findsOneWidget);

      f.store.videos['s1'] = ReelVideo(
        scriptId: 's1',
        path: '/private/reels/s1.mp4',
        createdAt: DateTime(2026, 12, 14),
        durationMs: 38000,
        bytes: 5 << 20,
      );
      final guide = await f.repo.handout('s1');
      await f.repo.setHandoutTake(guide.id, 'My own words.');
      final container = ProviderScope.containerOf(tester.element(find.byType(ReelWorkspaceCard)));
      container.invalidate(reelVideoProvider('s1'));
      container.invalidate(scriptGuideProvider('s1'));
      await tester.pumpAndSettle();
      expect(find.text('Video recorded'), findsOneWidget);
      expect(find.text('PDF ready'), findsOneWidget);
      expect(find.textContaining('0:38 · 5.0 MB'), findsOneWidget);
      expect(find.text('Record again'), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('rw-share')));
      await tester.pumpAndSettle();
      // Owner, 26 Dec 2026: the message comes first, filled with the caption; it can be changed for this share.
      expect(find.byKey(const ValueKey('share-message-sheet')), findsOneWidget);
      expect(
        tester.widget<TextField>(find.byKey(const ValueKey('share-message'))).controller!.text,
        _script().captionText,
      );
      await tester.tap(find.byKey(const ValueKey('share-message-go')));
      await tester.pumpAndSettle();
      expect(f.sharer.shared.single.$1, '/private/reels/s1.mp4');
      expect(f.sharer.shared.single.$2, _script().captionText);
    });

    testWidgets('the web panel: any video goes to the AI editor with the approved script', (tester) async {
      final web = Fakes(supported: false)
        ..extra = [reelCreditsProvider.overrideWith((ref) async => const ReelCredits())];
      await _pump(
        tester,
        web,
        Scaffold(
          body: SingleChildScrollView(
            child: ReelWorkspaceCard(script: _script(), onEditScript: () {}),
          ),
        ),
      );
      await tester.ensureVisible(find.byKey(const ValueKey('rw-ai-edit')));
      await tester.tap(find.byKey(const ValueKey('rw-ai-edit')));
      await tester.pumpAndSettle();
      final studio = tester.widget<ReelStudioScreen>(find.byType(ReelStudioScreen));
      expect(studio.script?.id, 's1');
      expect(studio.initialPath, isNull, reason: 'they choose the video');
    });

    testWidgets('a draft shows a compact workspace; the web panel explains recording is in the app', (tester) async {
      final f = Fakes(supported: false);
      var editCalled = false;
      await _pump(
        tester,
        f,
        Scaffold(
          body: SingleChildScrollView(
            child: Column(
              children: [
                ReelWorkspaceCard(
                  script: _script(status: 'draft'),
                  onEditScript: () => editCalled = true,
                ),
              ],
            ),
          ),
        ),
      );
      expect(find.text('Script: draft'), findsOneWidget);
      expect(find.byKey(const ValueKey('rw-record')), findsNothing, reason: 'a draft: compact, record after approval');
      expect(find.text('Approve the script below to record it with the teleprompter.'), findsOneWidget);
      expect(editCalled, isFalse);

      final web = Fakes(supported: false);
      await _pump(
        tester,
        web,
        Scaffold(
          body: SingleChildScrollView(
            child: ReelWorkspaceCard(script: _script(), onEditScript: () {}),
          ),
        ),
      );
      expect(tester.widget<FilledButton>(find.byKey(const ValueKey('rw-record'))).onPressed, isNull);
      expect(
        find.textContaining('Recording with the teleprompter is in the YourCounselor Android app.'),
        findsOneWidget,
      );
      // Owner, 25 Dec 2026: always shown; when AI Reel Studio is off the tap says why instead of hiding it.
      await tester.tap(find.byKey(const ValueKey('rw-ai-edit')));
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('reel-blocked')), findsOneWidget);
      expect(find.textContaining("AI video editing isn't open for your account yet"), findsOneWidget);
      await tester.tap(find.text('OK'));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('rw-edit')));
      await tester.pumpAndSettle();
      expect(find.text('This script is approved'), findsOneWidget, reason: 'approved words are locked');
    });
  });

  group('Teleprompter', () {
    testWidgets('asks for camera and microphone just in time, then shows the camera', (tester) async {
      final f = Fakes(permission: MediaPermission.denied, answer: MediaPermission.granted);
      await _pump(tester, f, TeleprompterScreen(script: _script()));
      expect(find.text('Record with teleprompter'), findsOneWidget);
      expect(find.textContaining('the video stays on your phone'), findsOneWidget);
      expect(f.recorder.opened, isEmpty, reason: 'no camera before the user agrees');
      await tester.tap(find.byKey(const ValueKey('tp-action')));
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('fake-preview')), findsOneWidget);
      expect(f.recorder.opened, ['front'], reason: 'front camera first');
      expect(f.awake.calls, [true]);
    });

    testWidgets('denied and permanently denied', (tester) async {
      final f = Fakes(permission: MediaPermission.denied, answer: MediaPermission.denied);
      await _pump(tester, f, TeleprompterScreen(script: _script()));
      await tester.tap(find.byKey(const ValueKey('tp-action')));
      await tester.pumpAndSettle();
      expect(find.text('Camera and microphone needed'), findsOneWidget);
      f.permissions.answer = MediaPermission.permanentlyDenied;
      await tester.tap(find.byKey(const ValueKey('tp-action')));
      await tester.pumpAndSettle();
      expect(find.text('Camera or microphone is blocked'), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('tp-action')));
      expect(f.permissions.settingsOpened, 1);
      f.permissions.state = MediaPermission.granted;
      await tester.tap(find.byKey(const ValueKey('tp-recheck')));
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('fake-preview')), findsOneWidget);
    });

    testWidgets('an empty script and a camera that fails to start', (tester) async {
      final f = Fakes();
      await _pump(tester, f, TeleprompterScreen(script: _script(noBeats: true)));
      expect(find.text('Nothing to read yet'), findsOneWidget);
      expect(f.recorder.opened, isEmpty);

      final g = Fakes()..recorder.failOpen = true;
      await _pump(tester, g, TeleprompterScreen(script: _script()));
      expect(find.text("Camera didn't start"), findsOneWidget);
      g.recorder.failOpen = false;
      await tester.tap(find.byKey(const ValueKey('tp-action')));
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('fake-preview')), findsOneWidget);
    });

    testWidgets('a PC with two webcams: a busy first one falls back to the other, and switch reaches both', (
      tester,
    ) async {
      // Owner, 26 Dec 2026: on a PC with its own webcam and a Logitech C922 the browser showed "Camera didn't start"
      // and there was no way to pick the C922 (both are "front", so switching found no other camera).
      final f = Fakes();
      f.recorder
        ..cams = const [ReelCamera(id: 'pc', front: true), ReelCamera(id: 'c922', front: true)]
        ..broken = {'pc'};
      await _pump(tester, f, TeleprompterScreen(script: _script()));
      expect(find.byKey(const ValueKey('fake-preview')), findsOneWidget, reason: 'the second webcam opened');
      expect(f.recorder.opened, ['c922']);

      f.recorder.broken = {};
      await tester.tap(find.byKey(const ValueKey('tp-switch')));
      await tester.pumpAndSettle();
      expect(f.recorder.opened, ['c922', 'pc'], reason: 'switch goes to the next camera, whatever way it faces');
      await tester.tap(find.byKey(const ValueKey('tp-switch')));
      await tester.pumpAndSettle();
      expect(f.recorder.opened, ['c922', 'pc', 'c922']);
    });

    testWidgets('the camera chosen last opens first next time', (tester) async {
      final f = Fakes();
      f.recorder.cams = const [ReelCamera(id: 'pc', front: true), ReelCamera(id: 'c922', front: true)];
      await _pump(tester, f, TeleprompterScreen(script: _script()));
      expect(f.recorder.opened, ['pc']);
      await tester.tap(find.byKey(const ValueKey('tp-switch')));
      await tester.pumpAndSettle();
      expect((await f.store.prefs()).camera, 'c922', reason: 'remembered');

      final g = Fakes()..store.saved = await f.store.prefs();
      g.recorder.cams = f.recorder.cams;
      await _pump(tester, g, TeleprompterScreen(script: _script()));
      expect(g.recorder.opened, ['c922']);
    });

    testWidgets('when every camera fails, the error offers another camera', (tester) async {
      final f = Fakes();
      f.recorder
        ..cams = const [ReelCamera(id: 'pc', front: true), ReelCamera(id: 'c922', front: true)]
        ..broken = {'pc', 'c922'};
      await _pump(tester, f, TeleprompterScreen(script: _script()));
      expect(find.text("Camera didn't start"), findsOneWidget);
      expect(find.textContaining('other app'), findsOneWidget, reason: 'says what to check');
      f.recorder.broken = {'pc'};
      await tester.tap(find.byKey(const ValueKey('tp-other-camera')));
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('fake-preview')), findsOneWidget);
      expect(f.recorder.opened.last, 'c922');
    });

    testWidgets('countdown, recording with timer and speed buttons, pause, stop, then save', (tester) async {
      final f = Fakes();
      await _pump(tester, f, TeleprompterScreen(script: _script()));
      expect(find.byKey(const ValueKey('tp-text')), findsOneWidget);
      expect(find.text('Speed 4'), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('tp-faster')));
      await tester.pump();
      expect(find.text('Speed 5'), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('tp-slower')));
      await tester.tap(find.byKey(const ValueKey('tp-slower')));
      await tester.pump();
      expect(find.text('Speed 3'), findsOneWidget);

      await tester.tap(find.byKey(const ValueKey('tp-switch')));
      await tester.pumpAndSettle();
      expect(f.recorder.opened, ['front', 'back']);

      await tester.tap(find.byKey(const ValueKey('tp-record')));
      await tester.pump();
      expect(find.byKey(const ValueKey('tp-countdown')), findsOneWidget);
      expect(find.text('3'), findsOneWidget);
      expect(f.recorder.calls, isEmpty, reason: 'not recording during the countdown');
      await tester.pump(const Duration(seconds: 1));
      await tester.pump(const Duration(seconds: 1));
      await tester.pump(const Duration(seconds: 1));
      await tester.pump(const Duration(milliseconds: 100));
      expect(f.recorder.calls, ['start']);
      expect(find.byKey(const ValueKey('tp-rec')), findsOneWidget);
      await tester.pump(const Duration(seconds: 2));
      expect(find.text('REC 0:02'), findsOneWidget);
      expect(
        tester.widget<InkWell>(find.byKey(const ValueKey('tp-switch'))).onTap,
        isNull,
        reason: "the camera can't be switched while recording",
      );

      await tester.tap(find.byKey(const ValueKey('tp-pause')));
      await tester.pump();
      expect(find.textContaining('Paused'), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('tp-pause')));
      await tester.pump();
      expect(f.recorder.calls, ['start', 'pause', 'resume']);

      await tester.tap(find.byKey(const ValueKey('tp-stop')));
      await tester.pumpAndSettle();
      expect(find.text('Review your take'), findsOneWidget);
      expect(f.recorder.isOpen, isFalse, reason: 'owner: the camera goes off as soon as the take ends');
      expect(find.textContaining('0:42 · 1080×1920 · 3.0 MB'), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('rv-save')));
      await tester.pumpAndSettle();
      expect(f.store.videos['s1'], isNotNull);
      expect(find.text('Saved on this phone, linked to this Reel.'), findsOneWidget);
      expect(f.store.saved.speed, 30, reason: 'speed remembered');
    });

    testWidgets('the countdown can be cancelled and practice scrolls without recording', (tester) async {
      final f = Fakes();
      await _pump(tester, f, TeleprompterScreen(script: _script()));
      await tester.tap(find.byKey(const ValueKey('tp-practice')));
      await tester.pump(const Duration(milliseconds: 500));
      expect(f.recorder.calls, isEmpty);
      await tester.tap(find.byKey(const ValueKey('tp-practice')));
      await tester.tap(find.byKey(const ValueKey('tp-record')));
      await tester.pump();
      await tester.tap(find.byKey(const ValueKey('tp-cancel')));
      await tester.pump(const Duration(seconds: 4));
      expect(f.recorder.calls, isEmpty);
      expect(find.byKey(const ValueKey('tp-record')), findsOneWidget);
    });

    testWidgets('settings: text size, darkness, position and mirror; landscape fits', (tester) async {
      final f = Fakes();
      await _pump(tester, f, TeleprompterScreen(script: _script()), size: const Size(900, 430));
      expect(find.byKey(const ValueKey('tp-record')), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('tp-settings')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Bottom'));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.byKey(const ValueKey('tp-mirror')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('tp-mirror')));
      await tester.pumpAndSettle();
      expect(tester.widget<SwitchListTile>(find.byKey(const ValueKey('tp-mirror'))).value, isTrue);
      expect(tester.takeException(), isNull);
    });
  });

  group('Review', () {
    Future<Fakes> openTake(WidgetTester tester, {bool aiEditor = false, GrowthCredits? credits}) async {
      final f = Fakes();
      if (credits != null) f.repo.status = credits;
      if (aiEditor) f.extra = [reelCreditsProvider.overrideWith((ref) async => const ReelCredits())];
      await _pump(
        tester,
        f,
        Builder(
          builder: (context) => Scaffold(
            body: Center(
              child: TextButton(
                onPressed: () async {
                  final r = await Navigator.of(context).push<ReviewResult>(
                    MaterialPageRoute(
                      builder: (_) => ReelReviewScreen(
                        script: _script(),
                        take: const RecordedTake(path: '/cache/R.mp4'),
                      ),
                    ),
                  );
                  if (context.mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('result: ${r?.name}')));
                  }
                },
                child: const Text('open'),
              ),
            ),
          ),
        ),
      );
      await tester.tap(find.text('open'));
      await tester.pumpAndSettle();
      return f;
    }

    testWidgets('discarding an unsaved take asks first', (tester) async {
      final f = await openTake(tester);
      await tester.tap(find.byKey(const ValueKey('rv-retake')));
      await tester.pumpAndSettle();
      expect(find.text('Discard this take?'), findsOneWidget);
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(f.store.discarded, isEmpty);
      await tester.tap(find.byKey(const ValueKey('rv-back')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('rv-confirm')));
      await tester.pumpAndSettle();
      expect(f.store.discarded, ['/cache/R.mp4']);
      expect(find.text('result: backToReel'), findsOneWidget);
    });

    testWidgets('Edit with AI hands the video and its approved script to the AI editor', (tester) async {
      final f = await openTake(tester, aiEditor: true);
      await tester.ensureVisible(find.byKey(const ValueKey('rv-ai-edit')));
      await tester.tap(find.byKey(const ValueKey('rv-ai-edit')));
      await tester.pumpAndSettle();
      expect(f.store.videos['s1'], isNotNull, reason: 'saved first');
      final studio = tester.widget<ReelStudioScreen>(find.byType(ReelStudioScreen));
      expect(studio.initialPath, '/private/reels/s1.mp4');
      expect(studio.script?.id, 's1', reason: 'caption, pinned comment and keyword reply reach the Post kit');
      expect(studio.script?.captionText, contains('Comment LISTEN'));
    });

    testWidgets('share saves first; cancelled or failed sharing keeps the video', (tester) async {
      final f = await openTake(tester);
      f.sharer.outcome = ShareOutcome.dismissed;
      await tester.tap(find.byKey(const ValueKey('rv-share')));
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const ValueKey('share-message')), 'My own message for this share.');
      await tester.tap(find.byKey(const ValueKey('share-message-go')));
      await tester.pumpAndSettle();
      expect(f.store.videos['s1'], isNotNull, reason: 'saved before sharing');
      expect(f.sharer.shared.single.$2, 'My own message for this share.', reason: 'the changed message goes');
      expect(f.sharer.shared.single.$1, '/private/reels/s1.mp4');
      expect(find.text('Share cancelled. Your video stays saved here.'), findsOneWidget);
      f.sharer.fail = true;
      await tester.tap(find.byKey(const ValueKey('rv-share')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('share-message-go')));
      await tester.pumpAndSettle();
      expect(find.textContaining("Couldn't share the video"), findsOneWidget);
      final before = f.sharer.shared.length;
      await tester.tap(find.byKey(const ValueKey('rv-share')));
      await tester.pumpAndSettle();
      Navigator.of(tester.element(find.byKey(const ValueKey('share-message-sheet')))).pop();
      await tester.pumpAndSettle();
      expect(f.sharer.shared.length, before, reason: 'closing the message box shares nothing');
      expect(f.store.videos['s1'], isNotNull);
    });

    testWidgets('the raw video downloads to the gallery without editing (saved first)', (tester) async {
      final f = await openTake(tester);
      await tester.ensureVisible(find.byKey(const ValueKey('rv-gallery')));
      await tester.tap(find.byKey(const ValueKey('rv-gallery')));
      await tester.pumpAndSettle();
      expect(f.store.videos['s1'], isNotNull, reason: 'saved in the app first');
      expect(f.gallery.saved.single, ('/private/reels/s1.mp4', true));
      expect(find.textContaining('Saved to your gallery'), findsOneWidget);
      f.gallery.fail = true;
      await tester.tap(find.byKey(const ValueKey('rv-gallery')));
      await tester.pumpAndSettle();
      expect(find.textContaining("Couldn't save to the gallery"), findsOneWidget);
    });

    testWidgets('no Scale, BYOK or credits: download and share are closed', (tester) async {
      final f = await openTake(tester, credits: const GrowthCredits(pricing: true, own: false));
      await tester.ensureVisible(find.byKey(const ValueKey('rv-gallery')));
      await tester.tap(find.byKey(const ValueKey('rv-gallery')));
      await tester.pumpAndSettle();
      expect(f.gallery.saved, isEmpty);
      expect(find.text('In Scale, or with credits'), findsOneWidget);
      await tester.tapAt(const Offset(10, 10));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('rv-share')));
      await tester.pumpAndSettle();
      expect(f.sharer.shared, isEmpty);
    });

    testWidgets('a storage failure keeps the take, and replacing a saved video asks first', (tester) async {
      final f = await openTake(tester);
      f.store.failSave = true;
      await tester.tap(find.byKey(const ValueKey('rv-save')));
      await tester.pumpAndSettle();
      expect(find.textContaining('Free up some space'), findsOneWidget);
      expect(f.store.discarded, isEmpty);
      f.store.failSave = false;
      f.store.videos['s1'] = ReelVideo(
        scriptId: 's1',
        path: '/private/reels/old.mp4',
        createdAt: DateTime(2026, 12, 1),
      );
      await tester.tap(find.byKey(const ValueKey('rv-save')));
      await tester.pumpAndSettle();
      expect(find.text('Replace your saved video?'), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('rv-confirm')));
      await tester.pumpAndSettle();
      expect(f.store.videos['s1']!.path, '/private/reels/s1.mp4');
    });
  });
}
