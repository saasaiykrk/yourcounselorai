import 'package:flutter/widgets.dart';

import 'reels.dart';

/// The web panel: recording is in the Android app. Nothing here touches the camera or files.

ReelVideoStore createVideoStore() => _NoStore();
ReelPermissions createPermissions() => _NoPermissions();
ReelRecorder createRecorder() => throw UnsupportedError('Recording is in the Android app.');
ReelPlayer createPlayer() => throw UnsupportedError('Recording is in the Android app.');
ReelSharer createSharer() => _NoSharer();
ScreenAwake createScreenAwake() => _NoAwake();

class _NoStore implements ReelVideoStore {
  @override
  bool get supported => false;
  @override
  Future<ReelVideo?> video(String scriptId) async => null;
  @override
  Future<ReelVideo> save(String scriptId, String recordingPath, {Duration? duration, Size? size}) =>
      throw const ReelStorageError('Recording is in the Android app.');
  @override
  Future<void> delete(String scriptId) async {}
  @override
  Future<void> discard(String recordingPath) async {}
  @override
  Future<int?> fileSize(String path) async => null;
  @override
  Future<PrompterPrefs> prefs() async => const PrompterPrefs();
  @override
  Future<void> savePrefs(PrompterPrefs prefs) async {}
}

class _NoPermissions implements ReelPermissions {
  @override
  Future<MediaPermission> status() async => MediaPermission.denied;
  @override
  Future<MediaPermission> request() async => MediaPermission.denied;
  @override
  Future<bool> openSettings() async => false;
}

class _NoSharer implements ReelSharer {
  @override
  Future<ShareOutcome> shareVideo(String path, {required String text, required String subject}) async =>
      ShareOutcome.unavailable;
}

class _NoAwake implements ScreenAwake {
  @override
  Future<void> keep(bool on) async {}
}
