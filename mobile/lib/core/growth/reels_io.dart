import 'dart:convert';
import 'dart:io';

import 'package:camera/camera.dart';
import 'package:flutter/widgets.dart';
import 'package:path_provider/path_provider.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:share_plus/share_plus.dart';
import 'package:video_player/video_player.dart';
import 'package:wakelock_plus/wakelock_plus.dart';

import 'reels.dart';

/// The real implementations (Android). The web panel uses reels_stub.dart.

ReelVideoStore createVideoStore() => FileReelVideoStore();
ReelPermissions createPermissions() => _Permissions();
ReelRecorder createRecorder() => _CameraRecorder();
ReelPlayer createPlayer() => _VideoPlayer();
ReelSharer createSharer() => _Sharer();
ScreenAwake createScreenAwake() => _Wakelock();

/// Videos live in the app's private storage (`<app support>/reels/`), which other apps can't read and which Android
/// removes when the app is uninstalled. `index.json` links each Reel (script id) to its saved video.
class FileReelVideoStore implements ReelVideoStore {
  FileReelVideoStore({Future<Directory> Function()? root}) : _root = root ?? getApplicationSupportDirectory;

  final Future<Directory> Function() _root;
  Future<void> _queue = Future.value();

  @override
  bool get supported => true;

  Future<Directory> _dir() async {
    final d = Directory('${(await _root()).path}${Platform.pathSeparator}reels');
    if (!await d.exists()) await d.create(recursive: true);
    return d;
  }

  Future<File> _index() async => File('${(await _dir()).path}${Platform.pathSeparator}index.json');

  Future<Map<String, dynamic>> _read() async {
    final f = await _index();
    if (!await f.exists()) return {};
    try {
      return Map<String, dynamic>.from(jsonDecode(await f.readAsString()) as Map);
    } catch (_) {
      return {}; // a damaged index never deletes videos; they stay in the folder
    }
  }

  /// Writes to a temporary file, then renames it over the index, so a crash never leaves half a file.
  Future<void> _write(Map<String, dynamic> data) async {
    final f = await _index();
    final tmp = File('${f.path}.tmp');
    await tmp.writeAsString(jsonEncode(data), flush: true);
    await tmp.rename(f.path);
  }

  /// One change at a time (a save and a delete never race).
  Future<T> _locked<T>(Future<T> Function() f) {
    final run = _queue.then((_) => f());
    _queue = run.then((_) {}, onError: (_) {});
    return run;
  }

  Map<String, dynamic> _videos(Map<String, dynamic> data) => Map<String, dynamic>.from(data['videos'] as Map? ?? {});

  @override
  Future<ReelVideo?> video(String scriptId) async {
    final j = _videos(await _read())[scriptId];
    if (j is! Map) return null;
    final v = ReelVideo.fromJson(Map<String, dynamic>.from(j));
    return await File(v.path).exists() ? v : null;
  }

  @override
  Future<ReelVideo> save(String scriptId, String recordingPath, {Duration? duration, Size? size}) => _locked(() async {
    final src = File(recordingPath);
    if (!await src.exists() || await src.length() == 0) {
      throw const ReelStorageError("The recording couldn't be found. Please record again.");
    }
    final dir = await _dir();
    final safeId = scriptId.replaceAll(RegExp(r'[^A-Za-z0-9_-]'), '_');
    final dest = File('${dir.path}${Platform.pathSeparator}$safeId-${DateTime.now().millisecondsSinceEpoch}.mp4');
    try {
      await src.copy(dest.path);
      if (await dest.length() != await src.length()) throw const FileSystemException('incomplete copy');
    } on FileSystemException {
      if (await dest.exists()) await dest.delete();
      throw const ReelStorageError("Couldn't save the video. Free up some space on your phone and try again.");
    }
    final data = await _read();
    final videos = _videos(data);
    final old = videos[scriptId] is Map ? ReelVideo.fromJson(Map<String, dynamic>.from(videos[scriptId] as Map)) : null;
    final v = ReelVideo(
      scriptId: scriptId,
      path: dest.path,
      createdAt: DateTime.now(),
      durationMs: duration?.inMilliseconds,
      width: size?.width.round(),
      height: size?.height.round(),
      bytes: await dest.length(),
    );
    videos[scriptId] = v.toJson();
    try {
      await _write({...data, 'videos': videos});
    } on FileSystemException {
      await dest.delete();
      throw const ReelStorageError("Couldn't save the video. Free up some space on your phone and try again.");
    }
    // Only now that the new take is safely recorded: remove the old take and the raw recording.
    if (old != null && old.path != dest.path) await _deleteOwn(old.path);
    await _deleteRecording(src);
    return v;
  });

  @override
  Future<void> delete(String scriptId) => _locked(() async {
    final data = await _read();
    final videos = _videos(data);
    final j = videos.remove(scriptId);
    await _write({...data, 'videos': videos});
    if (j is Map) await _deleteOwn('${j['path']}');
  });

  @override
  Future<void> discard(String recordingPath) => _deleteRecording(File(recordingPath));

  /// Deletes a file only if it is one of ours (in the reels folder): never anything else on the phone.
  Future<void> _deleteOwn(String path) async {
    final dir = await _dir();
    final f = File(path);
    if (f.parent.absolute.path == dir.absolute.path && await f.exists()) await f.delete();
  }

  /// The camera's raw recording sits in the app's cache; delete it once it's saved or discarded.
  Future<void> _deleteRecording(File f) async {
    try {
      final dir = await _dir();
      if (f.parent.absolute.path != dir.absolute.path && await f.exists()) await f.delete();
    } on FileSystemException {
      // cache files are cleared by Android anyway
    }
  }

  @override
  Future<int?> fileSize(String path) async {
    try {
      return await File(path).length();
    } on FileSystemException {
      return null;
    }
  }

  @override
  Future<PrompterPrefs> prefs() async {
    final p = (await _read())['prompter'];
    return p is Map ? PrompterPrefs.fromJson(Map<String, dynamic>.from(p)) : const PrompterPrefs();
  }

  @override
  Future<void> savePrefs(PrompterPrefs prefs) => _locked(() async {
    final data = await _read();
    await _write({...data, 'prompter': prefs.toJson()});
  });
}

class _Permissions implements ReelPermissions {
  MediaPermission _of(Map<Permission, PermissionStatus> s) {
    if (s.values.every((v) => v.isGranted || v.isLimited)) return MediaPermission.granted;
    if (s.values.any((v) => v.isPermanentlyDenied || v.isRestricted)) return MediaPermission.permanentlyDenied;
    return MediaPermission.denied;
  }

  @override
  Future<MediaPermission> status() async => _of({
    Permission.camera: await Permission.camera.status,
    Permission.microphone: await Permission.microphone.status,
  });

  @override
  Future<MediaPermission> request() async => _of(await [Permission.camera, Permission.microphone].request());

  @override
  Future<bool> openSettings() => openAppSettings();
}

class _CameraRecorder implements ReelRecorder {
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
    return [
      for (final c in _all)
        if (c.lensDirection != CameraLensDirection.external)
          ReelCamera(id: c.name, front: c.lensDirection == CameraLensDirection.front),
    ];
  }

  @override
  Future<void> open(ReelCamera camera) async {
    await close();
    final d = _all.firstWhere((c) => c.name == camera.id, orElse: () => _all.first);
    final c = CameraController(d, ResolutionPreset.high, enableAudio: true);
    try {
      await c.initialize();
      await c.prepareForVideoRecording();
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
      return RecordedTake(path: f.path, duration: d);
    } on CameraException catch (e) {
      throw ReelCameraError(_message(e));
    }
  }

  @override
  Future<void> close() async {
    final c = _c;
    _c = null;
    await c?.dispose();
  }

  String _message(CameraException e) => switch (e.code) {
    'CameraAccessDenied' ||
    'CameraAccessDeniedWithoutPrompt' ||
    'CameraAccessRestricted' => 'Camera access is off. Allow it in Settings to record.',
    'AudioAccessDenied' ||
    'AudioAccessDeniedWithoutPrompt' ||
    'AudioAccessRestricted' => 'Microphone access is off. Allow it in Settings to record.',
    _ => "The camera couldn't start. Close other camera apps and try again.",
  };
}

class _VideoPlayer implements ReelPlayer {
  VideoPlayerController? _c;
  final _changes = _Changes();

  @override
  Future<void> open(String path) async {
    final c = VideoPlayerController.file(File(path));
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

class _Sharer implements ReelSharer {
  @override
  Future<ShareOutcome> shareVideo(String path, {required String text, required String subject}) async {
    if (!await File(path).exists()) throw const ReelStorageError("The video file can't be found on this phone.");
    final r = await SharePlus.instance.share(
      ShareParams(
        files: [XFile(path, mimeType: 'video/mp4')],
        text: text,
        subject: subject,
      ),
    );
    return switch (r.status) {
      ShareResultStatus.success => ShareOutcome.chosen,
      ShareResultStatus.dismissed => ShareOutcome.dismissed,
      ShareResultStatus.unavailable => ShareOutcome.unavailable,
    };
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
