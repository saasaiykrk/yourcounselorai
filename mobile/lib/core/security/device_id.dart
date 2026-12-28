import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// The phone's ID for "one demo per phone" (owner, 28 Dec 2026). The server keeps only a one-way hash of it.
///
/// Android: the system's ID for this app on this phone (Settings.Secure.ANDROID_ID). It stays the same when the app
/// is reinstalled or its data cleared. iOS: a random ID kept in the Keychain, which also survives a reinstall.
/// The web panel has none, so demo codes are entered in the phone app.
class DeviceId {
  static const _channel = MethodChannel('yourcounselor/device');
  static const _key = 'yc_device_id';

  static Future<String?> get() async {
    if (kIsWeb) return null;
    try {
      if (defaultTargetPlatform == TargetPlatform.android) {
        final id = await _channel.invokeMethod<String>('id');
        return id != null && id.length >= 8 ? id : null;
      }
      if (defaultTargetPlatform == TargetPlatform.iOS) {
        const storage = FlutterSecureStorage();
        final saved = await storage.read(key: _key);
        if (saved != null) return saved;
        final r = Random.secure();
        final id = List.generate(16, (_) => r.nextInt(256).toRadixString(16).padLeft(2, '0')).join();
        await storage.write(key: _key, value: id);
        return id;
      }
    } catch (_) {
      return null; // the server then explains that demo codes need the phone app
    }
    return null;
  }
}
