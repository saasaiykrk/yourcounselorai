// Reel recording: the teleprompter's scroll and speed logic, and the on-phone video store (real files in a temp
// folder): a save copies the recording into private storage and only then replaces the old take; nothing outside
// the reels folder is ever deleted; a damaged index loses no video.
import 'dart:convert';
import 'dart:io';

import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/growth/languages.dart';
import 'package:your_counselor/core/growth/reels.dart';
import 'package:your_counselor/core/growth/reels_io.dart';
import 'package:your_counselor/core/growth/scripts.dart';

void main() {
  group('PrompterController', () {
    test('Slower and Faster change the speed within limits', () {
      final p = PrompterController(prefs: const PrompterPrefs(speed: 40));
      expect(p.speedLevel, 4);
      p.faster();
      expect(p.prefs.speed, 50);
      for (var i = 0; i < 30; i++) {
        p.faster();
      }
      expect((p.prefs.speed, p.canGoFaster), (PrompterController.maxSpeed, false));
      for (var i = 0; i < 30; i++) {
        p.slower();
      }
      expect((p.prefs.speed, p.canGoSlower, p.speedLevel), (PrompterController.minSpeed, false, 1));
    });

    test('the text scrolls only while recording or practising, at the chosen speed, and stops at the end', () {
      final p = PrompterController(prefs: const PrompterPrefs(speed: 50))..setMaxOffset(100);
      p.tick(const Duration(seconds: 1));
      expect(p.offset, 0, reason: 'idle: no movement');
      p.toggleRehearsal();
      p.tick(const Duration(seconds: 1));
      expect(p.offset, 50);
      p.tick(const Duration(seconds: 2));
      expect((p.offset, p.atEnd, p.rehearsing), (100, true, false), reason: 'practice stops at the end');
      p.restart();
      expect(p.offset, 0);
      p.recordingStarted();
      p.tick(const Duration(milliseconds: 500));
      expect((p.offset, p.elapsed), (25, const Duration(milliseconds: 500)));
      p.pausedRecording();
      p.tick(const Duration(seconds: 1));
      expect(p.offset, 25, reason: 'paused: the text waits');
      p.resumedRecording();
      p.scrollBy(-100);
      expect(p.offset, 0, reason: 'manual scroll is clamped');
      p.scrollBy(500);
      expect(p.offset, 100);
      p.reset();
      expect((p.phase, p.offset, p.elapsed), (PrompterPhase.idle, 0, Duration.zero));
    });

    test('the countdown counts 3, 2, 1 and can be cancelled', () async {
      final p = PrompterController();
      final seen = <int>[];
      p.addListener(() => seen.add(p.countdown));
      await p.runCountdown(wait: (_) async {});
      expect(p.phase, PrompterPhase.countdown);
      expect(seen.where((s) => s > 0).toList(), [3, 2, 1]);
      p.recordingStarted();
      expect(p.recording, isTrue);
      p.stopped();

      final q = PrompterController();
      await q.runCountdown(
        wait: (_) async {
          q.cancelCountdown();
        },
      );
      expect((q.phase, q.countdown), (PrompterPhase.idle, 0));
    });

    test('text size, panel and mirror settings, and their saved form', () {
      final p = PrompterController()
        ..largerText()
        ..setOpacity(0.05)
        ..setPosition(PanelPosition.bottom)
        ..setMirror(true);
      expect(p.prefs.fontSize, 30);
      expect(p.prefs.opacity, PrompterController.minOpacity);
      final back = PrompterPrefs.fromJson(jsonDecode(jsonEncode(p.prefs.toJson())) as Map<String, dynamic>);
      expect((back.fontSize, back.position, back.mirror, back.opacity), (30.0, PanelPosition.bottom, true, 0.2));
      final wild = PrompterPrefs.fromJson({'font_size': 900, 'speed': -3, 'position': 'nowhere'});
      expect(
        (wild.fontSize, wild.speed, wild.position),
        (PrompterController.maxFont, PrompterController.minSpeed, PanelPosition.top),
      );
    });
  });

  test('the teleprompter shows one sentence per line, a gap before each point and between parts', () {
    GrowthScript script(List<String> spoken) => GrowthScript.fromJson({
      ...previewScriptJson('s3', 'REL-001'),
      'script': {
        ...(previewScriptJson('s3', 'REL-001')['script'] as Map),
        'beats': [
          for (final t in spoken) {'beat': 'x', 'spoken': t},
        ],
      },
    });
    final en = prompterText(
      script([
        'Stop doubting yourself. It might be gaslighting.',
        "Here are 4 signs. First, you say sorry all the time. Second, you feel confused. "
            "And fourth, the most important one, is in my guide. Ask Dr. Mehta.",
      ]),
    );
    expect(
      en,
      'Stop doubting yourself.\nIt might be gaslighting.\n\n'
      'Here are 4 signs.\n\nFirst, you say sorry all the time.\n\nSecond, you feel confused.\n\n'
      'And fourth, the most important one, is in my guide.\nAsk Dr. Mehta.',
    );
    final hi = prompterText(
      script(['मैं आपको 4 संकेत बताऊँगी। पहला, आप माफ़ी माँगते हैं। दूसरा, आप उलझन में रहते हैं।']),
    );
    expect(hi, 'मैं आपको 4 संकेत बताऊँगी।\n\nपहला, आप माफ़ी माँगते हैं।\n\nदूसरा, आप उलझन में रहते हैं।');
    final hinglish = prompterText(
      script(['Main 4 cheezein bataungi. Pehli, ek time fix karo. Roz. Doosri, break lo.']),
    );
    expect(hinglish, 'Main 4 cheezein bataungi.\n\nPehli, ek time fix karo.\nRoz.\n\nDoosri, break lo.');
    expect(prompterText(script(['It takes 2.5 hours.'])), 'It takes 2.5 hours.');
  });

  test('16 languages: labels, right-to-left text and the English meaning', () {
    expect(scriptLanguages.length, 16);
    expect(languageLabel('ta'), 'Tamil · தமிழ்');
    expect(languageLabel('en'), 'English');
    expect(textDirectionOf('رات کو نیند نہیں'), TextDirection.rtl);
    expect(textDirectionOf('இரவில் தூக்கம்'), TextDirection.ltr);
    final ta = GrowthScript.fromJson({
      ...previewScriptJson('s4', 'REL-001'),
      'language': 'ta',
      'script': {...(previewScriptJson('s4', 'REL-001')['script'] as Map), 'meaning_en': ' Can\'t sleep? '},
    });
    expect(ta.meaningEn, "Can't sleep?");
    expect(GrowthScript.fromJson(previewScriptJson('s5', 'REL-001')).meaningEn, '');
  });

  test('the teleprompter reads the beats in order, and the share text is the caption', () {
    final s = GrowthScript.fromJson(previewScriptJson('s1', 'REL-001', status: 'approved'));
    final text = teleprompterText(s);
    expect(text.split('\n\n'), [for (final b in s.beats) '${b['spoken']}'.trim()]);
    expect(shareCaption(s), s.captionText);
    // An own script with no caption and no keyword: no broken "Comment  for my free guide."
    final bare = GrowthScript.fromJson({
      ...previewScriptJson('s9', 'OWN-000'),
      'own': true,
      'keyword': '',
      'script': {
        ...(previewScriptJson('s9', 'OWN-000')['script'] as Map),
        'caption': <String, Object>{},
        'dm_reply': '',
      },
    });
    expect(shareCaption(bare), '');
    expect(guideShareMessage(bare), 'Thank you for your comment. Here is the free guide.');
    final withReply = GrowthScript.fromJson({
      ...previewScriptJson('s8', 'OWN-000'),
      'script': {...(previewScriptJson('s8', 'OWN-000')['script'] as Map), 'dm_reply': 'Thanks! Here it is.'},
    });
    expect(guideShareMessage(withReply), 'Thanks! Here it is.');
    // AI replies carry link placeholders: filled, or their sentence left out; never sent raw.
    final ai = GrowthScript.fromJson(previewScriptJson('s1', 'REL-001'));
    expect(
      guideShareMessage(ai, bookingUrl: 'https://app.yourcounselor.in/asha'),
      'Thank you! Here is your guide (attached). Book a call: https://app.yourcounselor.in/asha',
    );
    expect(guideShareMessage(ai), 'Thank you! Here is your guide (attached).');
    expect(
      fillLinks('Hi. Guide: {GUIDE_LINK}. Book: {BOOKING_LINK}', guide: 'https://g.example/x'),
      'Hi. Guide: https://g.example/x.',
    );
    final empty = GrowthScript.fromJson({
      ...previewScriptJson('s2', 'REL-001'),
      'script': {...(previewScriptJson('s2', 'REL-001')['script'] as Map), 'beats': <Object>[]},
    });
    expect(teleprompterText(empty), '');
  });

  group('FileReelVideoStore', () {
    late Directory root;
    late FileReelVideoStore store;

    setUp(() async {
      root = await Directory.systemTemp.createTemp('reels');
      store = FileReelVideoStore(root: () async => root);
    });
    tearDown(() => root.delete(recursive: true));

    Future<String> recording(String name, [int bytes = 1000]) async {
      final cache = Directory('${root.path}/cache')..createSync();
      final f = File('${cache.path}/$name')..writeAsBytesSync(List.filled(bytes, 7));
      return f.path;
    }

    test('save keeps the video in private storage, linked to the Reel, and removes the raw recording', () async {
      final rec = await recording('REC1.mp4');
      final v = await store.save('script-1', rec, duration: const Duration(seconds: 42), size: const Size(1080, 1920));
      expect(v.path, startsWith('${root.path}/reels/'));
      expect(File(v.path).lengthSync(), 1000);
      expect(File(rec).existsSync(), isFalse);
      final again = await store.video('script-1');
      expect((again!.durationMs, again.width, again.height, again.bytes), (42000, 1080, 1920, 1000));
      expect(await store.video('other'), isNull);
    });

    test('a new save replaces the old take only after the new one is in place', () async {
      final first = await store.save('s', await recording('a.mp4'));
      final second = await store.save('s', await recording('b.mp4', 2000));
      expect(File(first.path).existsSync(), isFalse);
      expect(File(second.path).lengthSync(), 2000);
      expect((await store.video('s'))!.path, second.path);
    });

    test('a missing or empty recording is refused and the saved video stays', () async {
      final kept = await store.save('s', await recording('a.mp4'));
      await expectLater(store.save('s', '${root.path}/nope.mp4'), throwsA(isA<ReelStorageError>()));
      await expectLater(store.save('s', await recording('empty.mp4', 0)), throwsA(isA<ReelStorageError>()));
      expect((await store.video('s'))!.path, kept.path);
      expect(File(kept.path).existsSync(), isTrue);
    });

    test('delete and discard never touch files outside the reels folder', () async {
      final outside = File('${root.path}/precious.mp4')..writeAsStringSync('keep me');
      final v = await store.save('s', await recording('a.mp4'));
      // A tampered index pointing outside the folder must not delete that file.
      final index = File('${root.path}/reels/index.json');
      final data = jsonDecode(index.readAsStringSync()) as Map<String, dynamic>;
      (data['videos'] as Map)['evil'] = {'script_id': 'evil', 'path': outside.path, 'created_at': '2026-12-14'};
      index.writeAsStringSync(jsonEncode(data));
      await store.delete('evil');
      expect(outside.existsSync(), isTrue);
      await store.delete('s');
      expect(File(v.path).existsSync(), isFalse);
      expect(await store.video('s'), isNull);
      final rec = await recording('take.mp4');
      await store.discard(rec);
      expect(File(rec).existsSync(), isFalse);
    });

    test('a damaged index loses no video file, and a deleted file reads as no video', () async {
      final v = await store.save('s', await recording('a.mp4'));
      File('${root.path}/reels/index.json').writeAsStringSync('{not json');
      expect(await store.video('s'), isNull);
      expect(File(v.path).existsSync(), isTrue, reason: 'the file itself is kept');
      final w = await store.save('t', await recording('b.mp4'));
      File(w.path).deleteSync();
      expect(await store.video('t'), isNull);
    });

    test('teleprompter settings are remembered', () async {
      expect((await store.prefs()).speed, const PrompterPrefs().speed);
      await store.savePrefs(const PrompterPrefs(speed: 70, mirror: true));
      final p = await FileReelVideoStore(root: () async => root).prefs();
      expect((p.speed, p.mirror), (70.0, true));
      expect(await store.fileSize('${root.path}/nope'), isNull);
    });
  });

  test('each numbered point starts on its own line; other numbers stay', () {
    expect(
      pointsOnNewLines('First, listen. 2. Name the feeling. 3) Pause before you reply. Point 4 is the repair.'),
      'First, listen.\n2. Name the feeling.\n3) Pause before you reply.\nPoint 4 is the repair.',
    );
    expect(
      pointsOnNewLines('1. Start here. It takes 2.5 hours and 4 things.'),
      '1. Start here. It takes 2.5 hours and 4 things.',
    );
    expect(pointsOnNewLines('पहला: सुनें। २. नाम दें।'), 'पहला: सुनें।\n२. नाम दें।');
  });

  test('a take\'s file name: a browser take names itself after #, a phone file by its own name', () {
    expect(reelFileName('blob:https://app.yourcounselor.in/1f2e#teleprompter.webm'), 'teleprompter.webm');
    expect(reelFileName('blob:http://localhost/abc#teleprompter.mp4'), 'teleprompter.mp4');
    expect(reelFileName('/data/user/0/app/files/reels/s1-123.mp4'), 's1-123.mp4');
    expect(reelFileName(r'C:\\videos\\take.mov'), 'take.mov');
  });
}
