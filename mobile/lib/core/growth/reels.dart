import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'reels_web.dart' if (dart.library.io) 'reels_io.dart' as platform;
import 'scripts.dart';

/// Reel recording (owner, 14 December 2026): record yourself reading an approved script with a teleprompter, review,
/// save and share. On Android, videos stay on the phone in the app's private storage (no upload, no cost). In the web
/// panel (21 December 2026) the browser records with the webcam and a take stays in that tab until it is closed or
/// reloaded: the counsellor sends it to the AI editor or downloads it.
///
/// A Reel *is* the script: the video is linked to the script id, and through it to the free guide (PDF) and the DM
/// keyword and reply already on the script. One saved take per Reel; a new save replaces it after the user confirms.

/// The saved video of a Reel.
@immutable
class ReelVideo {
  const ReelVideo({
    required this.scriptId,
    required this.path,
    required this.createdAt,
    this.durationMs,
    this.width,
    this.height,
    this.bytes,
  });

  factory ReelVideo.fromJson(Map<String, dynamic> j) => ReelVideo(
    scriptId: '${j['script_id']}',
    path: '${j['path']}',
    createdAt: DateTime.tryParse('${j['created_at']}') ?? DateTime.fromMillisecondsSinceEpoch(0),
    durationMs: (j['duration_ms'] as num?)?.toInt(),
    width: (j['width'] as num?)?.toInt(),
    height: (j['height'] as num?)?.toInt(),
    bytes: (j['bytes'] as num?)?.toInt(),
  );

  final String scriptId;

  /// The file in the app's private storage.
  final String path;
  final DateTime createdAt;
  final int? durationMs;
  final int? width;
  final int? height;
  final int? bytes;

  Duration? get duration => durationMs == null ? null : Duration(milliseconds: durationMs!);

  Map<String, dynamic> toJson() => {
    'script_id': scriptId,
    'path': path,
    'created_at': createdAt.toUtc().toIso8601String(),
    'duration_ms': ?durationMs,
    'width': ?width,
    'height': ?height,
    'bytes': ?bytes,
  };
}

/// Teleprompter settings the user chooses (remembered on the phone).
@immutable
class PrompterPrefs {
  const PrompterPrefs({
    this.fontSize = 28,
    this.speed = 40,
    this.position = PanelPosition.top,
    this.opacity = 0.55,
    this.mirror = false,
    this.camera,
  });

  factory PrompterPrefs.fromJson(Map<String, dynamic> j) => PrompterPrefs(
    fontSize: ((j['font_size'] as num?)?.toDouble() ?? 28).clamp(
      PrompterController.minFont,
      PrompterController.maxFont,
    ),
    speed: ((j['speed'] as num?)?.toDouble() ?? 40).clamp(PrompterController.minSpeed, PrompterController.maxSpeed),
    position: PanelPosition.values.asNameMap()['${j['position']}'] ?? PanelPosition.top,
    opacity: ((j['opacity'] as num?)?.toDouble() ?? 0.55).clamp(PrompterController.minOpacity, 1.0),
    mirror: j['mirror'] == true,
    camera: j['camera'] is String ? j['camera'] as String : null,
  );

  /// Text size in logical pixels.
  final double fontSize;

  /// Scroll speed in logical pixels per second.
  final double speed;
  final PanelPosition position;

  /// How dark the panel behind the text is (0.2 see-through … 1.0 solid).
  final double opacity;

  /// Mirrored text, for a glass teleprompter rig.
  final bool mirror;

  /// The camera chosen last (its name), opened first next time (owner, 26 Dec 2026: a PC with two webcams).
  final String? camera;

  Map<String, dynamic> toJson() => {
    'font_size': fontSize,
    'speed': speed,
    'position': position.name,
    'opacity': opacity,
    'mirror': mirror,
    'camera': ?camera,
  };
}

enum PanelPosition { top, middle, bottom }

/// Keeps the videos and the teleprompter settings on the phone.
abstract class ReelVideoStore {
  /// Whether this device can record and keep takes (Android app and the web panel).
  bool get supported;

  Future<ReelVideo?> video(String scriptId);

  /// Moves a finished recording into the app's private storage as this Reel's video, replacing the previous one
  /// only after the new file is safely in place. Throws [ReelStorageError] on failure (the recording is kept).
  Future<ReelVideo> save(String scriptId, String recordingPath, {Duration? duration, Size? size});

  /// Deletes this Reel's saved video.
  Future<void> delete(String scriptId);

  /// Deletes a recording that was never saved (a retake or a discarded take).
  Future<void> discard(String recordingPath);

  /// The size of a file in bytes, if it can be read.
  Future<int?> fileSize(String path);

  Future<PrompterPrefs> prefs();
  Future<void> savePrefs(PrompterPrefs prefs);
}

class ReelStorageError implements Exception {
  const ReelStorageError(this.message);
  final String message;
  @override
  String toString() => message;
}

/// Camera and microphone permission, asked just in time.
enum MediaPermission { granted, denied, permanentlyDenied }

abstract class ReelPermissions {
  Future<MediaPermission> status();
  Future<MediaPermission> request();
  Future<bool> openSettings();
}

/// One camera on the phone.
@immutable
class ReelCamera {
  const ReelCamera({required this.id, required this.front});
  final String id;
  final bool front;
}

/// A finished recording, not yet saved.
@immutable
class RecordedTake {
  const RecordedTake({required this.path, this.duration});
  final String path;
  final Duration? duration;
}

class ReelCameraError implements Exception {
  const ReelCameraError(this.message);
  final String message;
  @override
  String toString() => message;
}

/// The camera and recorder (real: the camera package; tests: a fake).
abstract class ReelRecorder {
  Future<List<ReelCamera>> cameras();
  Future<void> open(ReelCamera camera);
  bool get isOpen;
  Widget preview();
  bool get canPause;
  Future<void> start();
  Future<void> pause();
  Future<void> resume();
  Future<RecordedTake> stop();
  Future<void> close();
}

/// Plays a recording on the review screen.
abstract class ReelPlayer {
  Future<void> open(String path);
  Duration get duration;
  Size get size;
  bool get isPlaying;
  Listenable get changes;
  Widget view();
  Future<void> play();
  Future<void> pause();
  Future<void> seekToStart();
  Future<void> close();
}

/// What happened in the share sheet (it can't tell whether anything was posted).
enum ShareOutcome { chosen, dismissed, unavailable }

abstract class ReelSharer {
  /// Opens the phone's share menu with the video file and a caption. Throws on failure.
  Future<ShareOutcome> shareVideo(String path, {required String text, required String subject});
}

/// Keeps the screen awake while recording.
abstract class ScreenAwake {
  Future<void> keep(bool on);
}

final reelVideoStoreProvider = Provider<ReelVideoStore>((ref) => platform.createVideoStore());
final reelPermissionsProvider = Provider<ReelPermissions>((ref) => platform.createPermissions());
final reelRecorderFactoryProvider = Provider<ReelRecorder Function()>((ref) => platform.createRecorder);
final reelPlayerFactoryProvider = Provider<ReelPlayer Function()>((ref) => platform.createPlayer);
final reelSharerProvider = Provider<ReelSharer>((ref) => platform.createSharer());
final screenAwakeProvider = Provider<ScreenAwake>((ref) => platform.createScreenAwake());

/// The saved video of one Reel. Re-read with `ref.invalidate(reelVideoProvider(id))`.
final reelVideoProvider = FutureProvider.autoDispose.family<ReelVideo?, String>(
  (ref, scriptId) => ref.watch(reelVideoStoreProvider).video(scriptId),
);

/// What the teleprompter shows: the spoken words of each beat (hook, proof, points, call to action), in order.
String teleprompterText(GrowthScript s) => [
  for (final b in s.beats)
    if ('${b['spoken'] ?? ''}'.trim().isNotEmpty) pointsOnNewLines('${b['spoken']}'.trim()),
].join('\n\n');

// A new point starts with one of these words ("First, …", "Pehla, …", "पहला, …", "And fourth, …").
final _pointWord = RegExp(
  r'^(?:and\s+|aur\s+|और\s+)?(?:first|second|third|fourth|fifth|finally|lastly|pehla|pehli|pehle|doosra|doosri|'
  r'dusra|dusri|teesra|teesri|tisra|tisri|chautha|chauthi|paanchva|paanchvi|aakhir|पहला|पहली|दूसरा|दूसरी|तीसरा|'
  r'तीसरी|चौथा|चौथी|पाँचवाँ|पाँचवीं|आख़िर|आखिर|आख़िरी)(?=[\s,.:।!?]|$)|^(?:point|step)\s+[1-9१-९]\b|^[1-9१-९][.)]\s',
  caseSensitive: false,
  unicode: true,
);
final _titles = RegExp(r'\b(?:dr|mr|mrs|ms|prof|vs|etc|st)\.$', caseSensitive: false);

/// Owner, 25 December 2026: the teleprompter shows one sentence per line, a gap before each new point ("First, …",
/// "Second, …") and a gap where you pause (between the parts of the script). Display only: the words are unchanged.
String prompterText(GrowthScript s) {
  final parts = <String>[];
  for (final b in s.beats) {
    final text = pointsOnNewLines('${b['spoken'] ?? ''}'.trim());
    if (text.isEmpty) continue;
    final lines = <String>[];
    for (final para in text.split('\n')) {
      final sentences = <String>[];
      for (final piece in para.trim().split(RegExp(r'(?<=[.?!।…])\s+'))) {
        if (piece.isEmpty) continue;
        if (sentences.isNotEmpty && _titles.hasMatch(sentences.last)) {
          sentences.last = '${sentences.last} $piece'; // "Dr. Mehta" stays together
        } else {
          sentences.add(piece);
        }
      }
      for (final line in sentences) {
        if (lines.isNotEmpty && _pointWord.hasMatch(line)) lines.add(''); // a gap before each new point
        lines.add(line);
      }
    }
    parts.add(lines.join('\n'));
  }
  return parts.join('\n\n');
}

/// The caption shared with the video (the post's caption, with the keyword).
String shareCaption(GrowthScript s) {
  final c = s.captionText.trim();
  if (c.isNotEmpty) return c;
  return s.keyword.trim().isEmpty ? '' : 'Comment ${s.keyword} for my free guide.'; // never "Comment  for…"
}

/// The message sent with a free guide's PDF: the script's keyword reply (owner, 26 Dec 2026), or a plain thank-you.
/// Its link placeholders are filled: the guide is the attached PDF, the booking link comes from the Brand Kit.
String guideShareMessage(GrowthScript? s, {String bookingUrl = ''}) {
  final r = fillLinks('${s?.script['dm_reply'] ?? ''}', guide: 'attached', booking: bookingUrl);
  return r.isNotEmpty ? r : 'Thank you for your comment. Here is the free guide.';
}

/// Fills {GUIDE_LINK} and {BOOKING_LINK} in a written reply. A sentence whose link is unknown is left out, so no
/// "{BOOKING_LINK}" is ever sent.
String fillLinks(String text, {String guide = '', String booking = ''}) {
  var t = text.trim();
  if (guide == 'attached') t = t.replaceAll(RegExp(r':?\s*\{GUIDE_LINK\}'), ' (attached)');
  final links = {'GUIDE_LINK': guide == 'attached' ? '' : guide.trim(), 'BOOKING_LINK': booking.trim()};
  for (final e in links.entries) {
    if (e.value.isNotEmpty) t = t.replaceAll('{${e.key}}', e.value);
  }
  if (!t.contains(RegExp(r'\{[A-Z_]+\}'))) return t;
  final sentences = t.split(RegExp(r'(?<=[.!?])\s+'));
  return sentences.where((x) => !x.contains(RegExp(r'\{[A-Z_]+\}'))).join(' ').trim();
}

enum PrompterPhase { idle, countdown, recording, paused }

/// The teleprompter's state and scroll logic, independent of the camera (tested on its own).
class PrompterController extends ChangeNotifier {
  PrompterController({PrompterPrefs prefs = const PrompterPrefs(), this.countdownSeconds = 3})
    : _prefs = prefs; // ignore: prefer_initializing_formals

  static const minFont = 18.0, maxFont = 56.0, fontStep = 2.0;
  static const minSpeed = 10.0, maxSpeed = 160.0, speedStep = 10.0;
  static const minOpacity = 0.2;

  final int countdownSeconds;
  PrompterPrefs _prefs;
  PrompterPhase _phase = PrompterPhase.idle;
  double _offset = 0;
  double _maxOffset = 0;
  bool _rehearsing = false;
  int _countdown = 0;
  Duration _elapsed = Duration.zero;

  PrompterPrefs get prefs => _prefs;
  PrompterPhase get phase => _phase;
  double get offset => _offset;
  double get maxOffset => _maxOffset;
  int get countdown => _countdown;
  Duration get elapsed => _elapsed;
  bool get recording => _phase == PrompterPhase.recording || _phase == PrompterPhase.paused;

  /// True while the text moves on its own: when recording (not paused) or rehearsing.
  bool get scrolling => _phase == PrompterPhase.recording || (_phase == PrompterPhase.idle && _rehearsing);
  bool get rehearsing => _rehearsing;
  bool get atEnd => _maxOffset > 0 && _offset >= _maxOffset;

  /// The speed as a level from 1 (slowest) to 16 (fastest), shown between the Slower and Faster buttons.
  int get speedLevel => (_prefs.speed / speedStep).round();

  void _set(PrompterPrefs p) {
    _prefs = p;
    notifyListeners();
  }

  /// Remembers the camera that opened, for next time.
  void rememberCamera(String id) {
    if (_prefs.camera != id) _set(_copy(camera: id));
  }

  PrompterPrefs _copy({
    double? fontSize,
    double? speed,
    PanelPosition? position,
    double? opacity,
    bool? mirror,
    String? camera,
  }) => PrompterPrefs(
    fontSize: fontSize ?? _prefs.fontSize,
    speed: speed ?? _prefs.speed,
    position: position ?? _prefs.position,
    opacity: opacity ?? _prefs.opacity,
    mirror: mirror ?? _prefs.mirror,
    camera: camera ?? _prefs.camera,
  );

  void slower() => _set(_copy(speed: math.max(minSpeed, _prefs.speed - speedStep)));
  void faster() => _set(_copy(speed: math.min(maxSpeed, _prefs.speed + speedStep)));
  bool get canGoSlower => _prefs.speed > minSpeed;
  bool get canGoFaster => _prefs.speed < maxSpeed;
  void smallerText() => _set(_copy(fontSize: math.max(minFont, _prefs.fontSize - fontStep)));
  void largerText() => _set(_copy(fontSize: math.min(maxFont, _prefs.fontSize + fontStep)));
  void setFontSize(double v) => _set(_copy(fontSize: v.clamp(minFont, maxFont)));
  void setOpacity(double v) => _set(_copy(opacity: v.clamp(minOpacity, 1.0)));
  void setPosition(PanelPosition p) => _set(_copy(position: p));
  void setMirror(bool v) => _set(_copy(mirror: v));

  /// The text panel reports how far it can scroll.
  void setMaxOffset(double v) {
    _maxOffset = math.max(0, v);
    if (_offset > _maxOffset) _offset = _maxOffset;
  }

  /// Moves the text by hand (dragging the panel).
  void scrollBy(double dy) {
    _offset = (_offset + dy).clamp(0, _maxOffset);
    notifyListeners();
  }

  /// Back to the first line.
  void restart() {
    _offset = 0;
    notifyListeners();
  }

  /// Practice without recording: the text moves, nothing is recorded.
  void toggleRehearsal() {
    if (_phase != PrompterPhase.idle) return;
    _rehearsing = !_rehearsing;
    notifyListeners();
  }

  /// Advances the text by [dt]; the screen calls this from a ticker. Rehearsal stops at the end of the text.
  void tick(Duration dt) {
    if (_phase == PrompterPhase.recording) _elapsed += dt;
    if (!scrolling) {
      if (_phase == PrompterPhase.recording) notifyListeners();
      return;
    }
    _offset = math.min(_maxOffset, _offset + _prefs.speed * dt.inMicroseconds / 1e6);
    if (atEnd && _rehearsing) _rehearsing = false;
    notifyListeners();
  }

  /// Runs the countdown (3, 2, 1). Returns when it reaches zero, or early if it was cancelled; the screen then
  /// starts the recorder if [phase] is still [PrompterPhase.countdown].
  Future<void> runCountdown({Future<void> Function(Duration)? wait}) async {
    if (_phase != PrompterPhase.idle) return;
    _rehearsing = false;
    _phase = PrompterPhase.countdown;
    for (var i = countdownSeconds; i > 0; i--) {
      _countdown = i;
      notifyListeners();
      await (wait ?? Future<void>.delayed)(const Duration(seconds: 1));
      if (_phase != PrompterPhase.countdown) return; // cancelled
    }
    _countdown = 0;
  }

  void cancelCountdown() {
    if (_phase != PrompterPhase.countdown) return;
    _phase = PrompterPhase.idle;
    _countdown = 0;
    notifyListeners();
  }

  void recordingStarted() {
    _phase = PrompterPhase.recording;
    _elapsed = Duration.zero;
    _countdown = 0;
    notifyListeners();
  }

  void pausedRecording() {
    if (_phase == PrompterPhase.recording) _phase = PrompterPhase.paused;
    notifyListeners();
  }

  void resumedRecording() {
    if (_phase == PrompterPhase.paused) _phase = PrompterPhase.recording;
    notifyListeners();
  }

  /// Recording stopped (or failed): back to the start state, text kept where it was.
  void stopped() {
    _phase = PrompterPhase.idle;
    _countdown = 0;
    notifyListeners();
  }

  /// A fresh take: text back to the top, timer reset.
  void reset() {
    _phase = PrompterPhase.idle;
    _offset = 0;
    _elapsed = Duration.zero;
    _rehearsing = false;
    notifyListeners();
  }
}

/// A take's file name: the part after `#` in a browser take (`blob:…#teleprompter.webm`), else the file's own name.
String reelFileName(String path) {
  final hash = path.lastIndexOf('#');
  if (hash >= 0) return path.substring(hash + 1);
  return path.split(RegExp(r'[/\\]')).last;
}

/// "0:07", "1:32".
String formatDuration(Duration d) {
  final s = d.inSeconds;
  return '${s ~/ 60}:${(s % 60).toString().padLeft(2, '0')}';
}

/// "18.4 MB", "640 KB".
String formatBytes(int bytes) =>
    bytes >= 1 << 20 ? '${(bytes / (1 << 20)).toStringAsFixed(1)} MB' : '${(bytes / 1024).ceil()} KB';
