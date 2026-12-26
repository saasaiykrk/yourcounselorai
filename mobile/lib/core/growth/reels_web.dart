import 'package:camera/camera.dart';
import 'package:flutter/widgets.dart';
import 'package:video_player/video_player.dart';
import 'package:wakelock_plus/wakelock_plus.dart';

import 'dart:convert';
import 'dart:js_interop';

import 'package:web/web.dart' as web;

import 'reels.dart';

/// The web panel: record with the teleprompter in the browser (webcam and microphone).
///
/// A browser can't keep files the way a phone does: a take lives in this tab's memory (a `blob:` address) until the
/// tab is closed or reloaded. The counsellor sends it to "Edit with AI" (it is uploaded then) or downloads it first.
/// Nothing is uploaded or stored anywhere until they choose to.

ReelVideoStore createVideoStore() => _TabStore();
ReelPermissions createPermissions() => _BrowserPermissions();
ReelRecorder createRecorder() => _WebRecorder();
ReelPlayer createPlayer() => _WebPlayer();
ReelSharer createSharer() => _Downloader();
ScreenAwake createScreenAwake() => _Wakelock();

/// Takes kept in this tab only (gone on reload). One video per Reel, like on the phone.
class _TabStore implements ReelVideoStore {
  final _videos = <String, ReelVideo>{};
  PrompterPrefs _prefs = const PrompterPrefs();

  @override
  bool get supported => true;

  @override
  Future<ReelVideo?> video(String scriptId) async => _videos[scriptId];

  @override
  Future<ReelVideo> save(String scriptId, String recordingPath, {Duration? duration, Size? size}) async {
    final bytes = await fileSize(recordingPath);
    if (bytes == null || bytes == 0) {
      throw const ReelStorageError("The recording couldn't be found. Please record again.");
    }
    final old = _videos[scriptId];
    final v = ReelVideo(
      scriptId: scriptId,
      path: recordingPath,
      createdAt: DateTime.now(),
      durationMs: duration?.inMilliseconds,
      width: size?.width.round(),
      height: size?.height.round(),
      bytes: bytes,
    );
    _videos[scriptId] = v;
    if (old != null && old.path != recordingPath) _revoke(old.path);
    return v;
  }

  @override
  Future<void> delete(String scriptId) async {
    final v = _videos.remove(scriptId);
    if (v != null) _revoke(v.path);
  }

  @override
  Future<void> discard(String recordingPath) async {
    if (!_videos.values.any((v) => v.path == recordingPath)) _revoke(recordingPath);
  }

  @override
  Future<int?> fileSize(String path) async {
    try {
      return await XFile(path).length();
    } catch (_) {
      return null;
    }
  }

  @override
  Future<PrompterPrefs> prefs() async {
    // Teleprompter settings and the chosen camera are kept in this browser (no case text, nothing identifying).
    try {
      final raw = web.window.localStorage.getItem(_prefsKey);
      if (raw != null) _prefs = PrompterPrefs.fromJson((jsonDecode(raw) as Map).cast<String, dynamic>());
    } catch (_) {}
    return _prefs;
  }

  static const _prefsKey = 'yc_teleprompter_prefs';

  @override
  Future<void> savePrefs(PrompterPrefs prefs) async {
    _prefs = prefs;
    try {
      web.window.localStorage.setItem(_prefsKey, jsonEncode(prefs.toJson()));
    } catch (_) {}
  }
}

/// Frees the memory a take holds (the address no longer works afterwards).
void _revoke(String path) {
  final url = path.split('#').first;
  if (url.startsWith('blob:')) web.URL.revokeObjectURL(url);
}

/// The browser asks for the camera and microphone itself when the camera opens; a refusal comes back as a camera
/// error with its own message, so there is nothing to check here first.
class _BrowserPermissions implements ReelPermissions {
  @override
  Future<MediaPermission> status() async => MediaPermission.granted;
  @override
  Future<MediaPermission> request() async => MediaPermission.granted;
  @override
  Future<bool> openSettings() async => false;
}

class _WebRecorder implements ReelRecorder {
  CameraController? _c;
  List<CameraDescription> _all = const [];
  DateTime? _startedAt;

  @override
  Future<List<ReelCamera>> cameras() async {
    try {
      _all = await availableCameras();
    } on CameraException catch (e) {
      throw ReelCameraError(_message(e));
    }
    // A laptop webcam is "front" or "external"; both count as the camera facing the counsellor.
    return [for (final c in _all) ReelCamera(id: c.name, front: c.lensDirection != CameraLensDirection.back)];
  }

  @override
  Future<void> open(ReelCamera camera) async {
    await close();
    final d = _all.firstWhere((c) => c.name == camera.id, orElse: () => _all.first);
    final c = CameraController(d, ResolutionPreset.high, enableAudio: true);
    try {
      await c.initialize();
    } on CameraException catch (e) {
      await c.dispose();
      throw ReelCameraError(_message(e));
    }
    _c = c;
  }

  @override
  bool get isOpen => _c?.value.isInitialized ?? false;

  @override
  Widget preview() => _c == null ? const SizedBox.shrink() : CameraPreview(_c!);

  @override
  bool get canPause => true;

  @override
  Future<void> start() async {
    try {
      await _c!.startVideoRecording();
      _startedAt = DateTime.now();
    } on CameraException catch (e) {
      throw ReelCameraError(_message(e));
    }
  }

  @override
  Future<void> pause() async {
    try {
      await _c!.pauseVideoRecording();
    } on CameraException catch (e) {
      throw ReelCameraError(_message(e));
    }
  }

  @override
  Future<void> resume() async {
    try {
      await _c!.resumeVideoRecording();
    } on CameraException catch (e) {
      throw ReelCameraError(_message(e));
    }
  }

  @override
  Future<RecordedTake> stop() async {
    try {
      final f = await _c!.stopVideoRecording();
      final d = _startedAt == null ? null : DateTime.now().difference(_startedAt!);
      // The browser's address carries no file name; the part after # names it (ignored when the video is read).
      final ext = (f.mimeType ?? '').contains('mp4') ? 'mp4' : 'webm';
      return RecordedTake(path: '${f.path}#teleprompter.$ext', duration: d);
    } on CameraException catch (e) {
      throw ReelCameraError(_message(e));
    }
  }

  @override
  Future<void> close() async {
    final c = _c;
    _c = null;
    try {
      await c?.dispose();
    } finally {
      stopAllCameraStreams();
    }
  }

  String _message(CameraException e) {
    final code = e.code.toLowerCase();
    if (code.contains('denied') || code.contains('notallowed') || code.contains('permission')) {
      return 'The browser blocked the camera or microphone. Click the camera or lock icon next to the web address, '
          'allow both, then try again.';
    }
    if (code.contains('notfound')) return 'No camera or microphone was found. Connect one and try again.';
    if (code.contains('notreadable') || code.contains('inuse') || code.contains('abort')) {
      return 'The camera is being used by another app or tab. Close it and try again.';
    }
    return "The camera couldn't start in this browser. Try Chrome or Edge, then try again.";
  }
}

class _WebPlayer implements ReelPlayer {
  VideoPlayerController? _c;
  final _changes = _Changes();

  @override
  Future<void> open(String path) async {
    final c = VideoPlayerController.networkUrl(Uri.parse(path.split('#').first));
    await c.initialize();
    await c.setLooping(false);
    c.addListener(_changes.ping);
    _c = c;
  }

  @override
  Duration get duration => _c?.value.duration ?? Duration.zero;
  @override
  Size get size => _c?.value.size ?? Size.zero;
  @override
  bool get isPlaying => _c?.value.isPlaying ?? false;
  @override
  Listenable get changes => _changes;

  @override
  Widget view() =>
      _c == null ? const SizedBox.shrink() : AspectRatio(aspectRatio: _c!.value.aspectRatio, child: VideoPlayer(_c!));

  @override
  Future<void> play() async {
    final c = _c;
    if (c == null) return;
    if (c.value.position >= c.value.duration) await c.seekTo(Duration.zero);
    await c.play();
  }

  @override
  Future<void> pause() async => _c?.pause();
  @override
  Future<void> seekToStart() async => _c?.seekTo(Duration.zero);

  @override
  Future<void> close() async {
    final c = _c;
    _c = null;
    c?.removeListener(_changes.ping);
    await c?.dispose();
  }
}

class _Changes extends ChangeNotifier {
  void ping() => notifyListeners();
}

/// In a browser, "share" downloads the video to the computer; the counsellor uploads it wherever they post.
class _Downloader implements ReelSharer {
  @override
  Future<ShareOutcome> shareVideo(String path, {required String text, required String subject}) async {
    final name = reelFileName(path);
    final a = web.HTMLAnchorElement()
      ..href = path.split('#').first
      ..download = name.isEmpty ? 'reel.webm' : name;
    web.document.body?.append(a);
    a.click();
    a.remove();
    return ShareOutcome.chosen;
  }
}

class _Wakelock implements ScreenAwake {
  @override
  Future<void> keep(bool on) async {
    try {
      await (on ? WakelockPlus.enable() : WakelockPlus.disable());
    } catch (e) {
      debugPrint('wakelock: $e'); // keeping the screen on is a convenience, never a blocker
    }
  }
}

/// Turns the camera and microphone light off for good: stops every live stream a video element on the page still
/// holds (the camera plugin can leave one running after it is disposed). Owner, 25 Dec 2026: the camera stayed on.
void stopAllCameraStreams() {
  final videos = web.document.querySelectorAll('video');
  for (var i = 0; i < videos.length; i++) {
    final v = videos.item(i);
    if (v == null || !v.isA<web.HTMLVideoElement>()) continue;
    final el = v as web.HTMLVideoElement;
    final src = el.srcObject;
    if (src == null || !src.isA<web.MediaStream>()) continue;
    for (final t in (src as web.MediaStream).getTracks().toDart) {
      t.stop();
    }
    el.srcObject = null;
  }
}
