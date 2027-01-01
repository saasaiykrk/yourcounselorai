import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/scheduler.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/growth/credits.dart';
import '../../../core/growth/languages.dart';
import '../../../core/growth/reels.dart';
import '../../../core/growth/scripts.dart';
import '../../../core/providers.dart';
import 'reel_review_screen.dart';

/// Record yourself reading an approved script. Live camera (front or back), the script scrolling in a panel you can
/// move, resize and fade, Slower / Faster speed buttons, a 3-second countdown, timer, pause and restart. Camera and
/// microphone are asked for only here, with the reason. Returns true when a video was saved.
class TeleprompterScreen extends ConsumerStatefulWidget {
  const TeleprompterScreen({super.key, required this.script});

  final GrowthScript script;

  @override
  ConsumerState<TeleprompterScreen> createState() => _TeleprompterScreenState();
}

enum _Stage { loading, noScript, explain, denied, blocked, starting, ready, noCamera, failed }

class _TeleprompterScreenState extends ConsumerState<TeleprompterScreen>
    with SingleTickerProviderStateMixin, WidgetsBindingObserver {
  /// Owner, 26 Dec 2026: never stops by length; shows what an AI edit of this much video would use.
  String _editCost(Duration elapsed) {
    final c = ref.watch(reelCreditsProvider).asData?.value;
    if (c == null || !c.pricing) return '';
    return ' · about ${creditsText(c.needed(elapsed.inMilliseconds / 1000))} to edit';
  }

  late final String _text = prompterText(widget.script);
  PrompterController? _p;
  ReelRecorder? _rec;
  List<ReelCamera> _cams = const [];
  ReelCamera? _cam;
  _Stage _stage = _Stage.loading;
  String? _failure;
  String? _note;
  bool _busy = false;
  bool _saved = false;
  RecordedTake? _interrupted;
  late final Ticker _ticker;
  Duration _last = Duration.zero;
  final _scroll = ScrollController();
  // Read once: providers can't be used while the screen is closing.
  late final ReelVideoStore _store = ref.read(reelVideoStoreProvider);
  late final ScreenAwake _awake = ref.read(screenAwakeProvider);
  PrompterPrefs? _savedPrefs;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _store;
    _awake;
    _ticker = createTicker((now) {
      final dt = now - _last;
      _last = now;
      _p?.tick(dt);
    });
    _start();
  }

  Future<void> _start() async {
    if (_text.trim().isEmpty) {
      setState(() => _stage = _Stage.noScript);
      return;
    }
    final prefs = await _store.prefs();
    _savedPrefs = prefs;
    _p = PrompterController(prefs: prefs)..addListener(_onPrompter);
    final status = await ref.read(reelPermissionsProvider).status();
    if (!mounted) return;
    if (status == MediaPermission.granted) {
      await _openCamera();
    } else {
      setState(() => _stage = _Stage.explain);
    }
  }

  void _onPrompter() {
    final p = _p!;
    if (!identical(p.prefs, _savedPrefs)) {
      _savedPrefs = p.prefs; // remembered for next time
      _store.savePrefs(p.prefs);
    }
    if (_scroll.hasClients) {
      final max = _scroll.position.maxScrollExtent;
      p.setMaxOffset(max);
      if ((_scroll.offset - p.offset).abs() > 0.5) _scroll.jumpTo(p.offset.clamp(0, max));
    }
    if (p.scrolling && !_ticker.isActive) {
      _last = Duration.zero;
      _ticker.start();
    } else if (!p.scrolling && p.phase != PrompterPhase.recording && _ticker.isActive) {
      _ticker.stop();
    }
    if (mounted) setState(() {});
  }

  Future<void> _ask() async {
    final r = await ref.read(reelPermissionsProvider).request();
    if (!mounted) return;
    switch (r) {
      case MediaPermission.granted:
        await _openCamera();
      case MediaPermission.denied:
        setState(() => _stage = _Stage.denied);
      case MediaPermission.permanentlyDenied:
        setState(() => _stage = _Stage.blocked);
    }
  }

  Future<void> _recheck() async {
    final r = await ref.read(reelPermissionsProvider).status();
    if (!mounted) return;
    if (r == MediaPermission.granted) {
      await _openCamera();
    } else {
      setState(() => _note = 'Camera and microphone are still off.');
    }
  }

  Future<void> _openCamera([ReelCamera? which]) async {
    setState(() {
      _stage = _Stage.starting;
      _failure = null;
    });
    try {
      final rec = _rec ?? ref.read(reelRecorderFactoryProvider)();
      _rec = rec;
      if (_cams.isEmpty) _cams = await rec.cameras();
      if (_cams.isEmpty) {
        if (mounted) setState(() => _stage = _Stage.noCamera);
        return;
      }
      final saved = _cams.where((c) => c.id == _p?.prefs.camera).firstOrNull; // the one chosen last time
      final first = which ?? _cam ?? saved ?? _cams.firstWhere((c) => c.front, orElse: () => _cams.first);
      // Owner, 26 Dec 2026: a PC can list a webcam that doesn't work (or is busy) before the one in use, such as a
      // Logitech C922. If the first camera fails, the others are tried in turn before showing an error.
      final order = [first, ..._cams.where((c) => c.id != first.id)];
      Object? error;
      for (final cam in order) {
        try {
          await rec.open(cam);
          _cam = cam;
          error = null;
          break;
        } catch (e) {
          error ??= e;
          debugPrint('camera ${order.indexOf(cam) + 1} of ${order.length} did not start: ${e.runtimeType}');
        }
      }
      if (error != null) {
        _cam = first; // "Use another camera" starts after this one
        throw error;
      }
      _p?.rememberCamera(_cam!.id);
      await _awake.keep(true);
      if (mounted) setState(() => _stage = _Stage.ready);
    } on ReelCameraError catch (e) {
      if (mounted) {
        setState(() {
          _stage = _Stage.failed;
          _failure = e.message;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _stage = _Stage.failed;
          _failure =
              "The camera couldn't start. Check that no other app or browser tab is using it (close Meet, "
              'Zoom or the Camera app), then try again.';
        });
      }
    }
  }

  /// The camera after the current one in the list (a PC's webcams all face the user, so "front or back" can't tell
  /// them apart).
  ReelCamera _nextCamera() {
    final i = _cams.indexWhere((c) => c.id == _cam?.id);
    return _cams[(i + 1) % _cams.length];
  }

  Future<void> _switchCamera() async {
    final p = _p!;
    if (p.recording || p.phase == PrompterPhase.countdown || _cams.length < 2) return;
    await _openCamera(_nextCamera());
  }

  Future<void> _record() async {
    final p = _p!, rec = _rec;
    if (rec == null || !rec.isOpen) return;
    setState(() => _note = null);
    await p.runCountdown();
    if (!mounted || p.phase != PrompterPhase.countdown) return;
    try {
      await rec.start();
      p.recordingStarted();
    } on ReelCameraError catch (e) {
      p.stopped();
      setState(() => _note = e.message);
    }
  }

  Future<void> _pauseResume() async {
    final p = _p!, rec = _rec!;
    try {
      if (p.phase == PrompterPhase.recording) {
        await rec.pause();
        p.pausedRecording();
      } else if (p.phase == PrompterPhase.paused) {
        await rec.resume();
        p.resumedRecording();
      }
    } on ReelCameraError catch (e) {
      setState(() => _note = e.message);
    }
  }

  Future<RecordedTake?> _finish() async {
    final p = _p!, rec = _rec!;
    if (!p.recording) return null;
    setState(() => _busy = true);
    try {
      final take = await rec.stop();
      p.stopped();
      await rec.close(); // the camera light goes off as soon as the take ends (reopened for a retake)
      return take;
    } on ReelCameraError catch (e) {
      p.stopped();
      if (mounted) setState(() => _note = "The recording didn't finish properly. ${e.message}");
      return null;
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _stop() async {
    final take = await _finish();
    if (take != null && mounted) await _review(take);
  }

  Future<void> _review(RecordedTake take) async {
    final r = await Navigator.of(context).push<ReviewResult>(
      MaterialPageRoute(
        builder: (_) => ReelReviewScreen(script: widget.script, take: take),
      ),
    );
    if (!mounted) return;
    switch (r) {
      case ReviewResult.saved:
        _saved = true;
        Navigator.of(context).pop(true);
      case ReviewResult.backToReel:
        Navigator.of(context).pop(_saved);
      case ReviewResult.retake || null:
        _p!.reset();
        if (!(_rec?.isOpen ?? false)) await _openCamera();
    }
  }

  // Android takes the camera away when the app goes to the background: finish the take (it is kept for review)
  // and reopen the camera on return.
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (_stage != _Stage.ready && _stage != _Stage.starting) {
      if (state == AppLifecycleState.resumed && (_stage == _Stage.blocked || _stage == _Stage.denied)) _recheck();
      return;
    }
    if (state == AppLifecycleState.inactive || state == AppLifecycleState.paused) {
      _p?.cancelCountdown();
      if (_p?.recording ?? false) {
        _finish().then((t) => _interrupted = t);
      }
      _rec?.close();
    } else if (state == AppLifecycleState.resumed) {
      final t = _interrupted;
      _interrupted = null;
      if (t != null) {
        _review(t);
      } else {
        _openCamera();
      }
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _ticker.dispose();
    _p?.dispose();
    _rec?.close();
    _awake.keep(false);
    _scroll.dispose();
    super.dispose();
  }

  Future<bool> _confirmLeave() async {
    final p = _p;
    if (p == null || !p.recording) return true;
    final leave = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Stop recording?'),
        content: const Text('The take so far will be kept for you to review.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Keep recording')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Stop')),
        ],
      ),
    );
    if (leave == true) await _stop();
    return false;
  }

  void _settings() {
    final p = _p!;
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (_) => ListenableBuilder(
        listenable: p,
        builder: (context, _) => SingleChildScrollView(
          padding: EdgeInsets.fromLTRB(20, 0, 20, 24 + MediaQuery.viewPaddingOf(context).bottom),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Text size: ${p.prefs.fontSize.round()}'),
              Slider(
                key: const ValueKey('tp-font'),
                value: p.prefs.fontSize,
                min: PrompterController.minFont,
                max: PrompterController.maxFont,
                divisions: ((PrompterController.maxFont - PrompterController.minFont) / PrompterController.fontStep)
                    .round(),
                label: 'Text size',
                onChanged: p.setFontSize,
              ),
              Text('Panel darkness: ${(p.prefs.opacity * 100).round()}%'),
              Slider(
                key: const ValueKey('tp-opacity'),
                value: p.prefs.opacity,
                min: PrompterController.minOpacity,
                max: 1,
                label: 'Panel darkness',
                onChanged: p.setOpacity,
              ),
              const Text('Where the text sits'),
              const SizedBox(height: 6),
              SegmentedButton<PanelPosition>(
                key: const ValueKey('tp-position'),
                segments: const [
                  ButtonSegment(value: PanelPosition.top, label: Text('Top')),
                  ButtonSegment(value: PanelPosition.middle, label: Text('Middle')),
                  ButtonSegment(value: PanelPosition.bottom, label: Text('Bottom')),
                ],
                selected: {p.prefs.position},
                onSelectionChanged: (s) => p.setPosition(s.first),
              ),
              SwitchListTile(
                key: const ValueKey('tp-mirror'),
                contentPadding: EdgeInsets.zero,
                title: const Text('Mirror the text'),
                subtitle: const Text('For a glass teleprompter in front of the phone'),
                value: p.prefs.mirror,
                onChanged: p.setMirror,
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !(_p?.recording ?? false),
    onPopInvokedWithResult: (didPop, _) {
      if (!didPop) _confirmLeave();
    },
    child: Scaffold(
      backgroundColor: Colors.black,
      body: switch (_stage) {
        _Stage.ready => _recorder(context),
        _Stage.loading || _Stage.starting => const Center(child: CircularProgressIndicator(color: Colors.white)),
        _ => _message(context),
      },
    ),
  );

  Widget _message(BuildContext context) {
    final (IconData icon, String title, String body, String? action, VoidCallback? onAction) = switch (_stage) {
      _Stage.noScript => (
        Icons.notes_rounded,
        'Nothing to read yet',
        "This script has no spoken words. Go back and check the script's beats.",
        null,
        null,
      ),
      _Stage.denied => (
        Icons.videocam_off_outlined,
        'Camera and microphone needed',
        'To record your Reel, allow the camera and microphone. The video stays on your phone.',
        'Try again',
        _ask,
      ),
      _Stage.blocked => (
        Icons.lock_outline_rounded,
        'Camera or microphone is blocked',
        'Open Settings → Permissions and allow Camera and Microphone for YourCounselor, then come back.',
        'Open Settings',
        () => ref.read(reelPermissionsProvider).openSettings(),
      ),
      _Stage.noCamera => (
        Icons.no_photography_outlined,
        'No camera found',
        'This device has no camera to record with.',
        null,
        null,
      ),
      _Stage.failed => (
        Icons.error_outline_rounded,
        "Camera didn't start",
        _failure ?? '',
        'Try again',
        () => _openCamera(),
      ),
      _ => (
        Icons.videocam_outlined,
        'Record with teleprompter',
        'We need your camera to film you and your microphone to record your voice while you read the script. '
            'Nothing is uploaded: the video stays on your phone until you share it.',
        'Allow camera and microphone',
        _ask,
      ),
    };
    return SafeArea(
      child: Column(
        children: [
          Align(
            alignment: Alignment.centerLeft,
            child: IconButton(
              tooltip: 'Close',
              icon: const Icon(Icons.close, color: Colors.white),
              onPressed: () => Navigator.of(context).maybePop(),
            ),
          ),
          Expanded(
            child: Center(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(28),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(icon, color: Colors.white, size: 48),
                    const SizedBox(height: 16),
                    Text(
                      title,
                      key: const ValueKey('tp-title'),
                      textAlign: TextAlign.center,
                      style: const TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(height: 10),
                    Text(
                      body,
                      textAlign: TextAlign.center,
                      style: const TextStyle(color: Colors.white70, fontSize: 15),
                    ),
                    if (_note != null) ...[
                      const SizedBox(height: 10),
                      Text(_note!, style: const TextStyle(color: Colors.amberAccent)),
                    ],
                    if (action != null) ...[
                      const SizedBox(height: 20),
                      FilledButton(key: const ValueKey('tp-action'), onPressed: onAction, child: Text(action)),
                    ],
                    if (_stage == _Stage.failed && _cams.length > 1) ...[
                      const SizedBox(height: 8),
                      TextButton(
                        key: const ValueKey('tp-other-camera'),
                        onPressed: () => _openCamera(_nextCamera()),
                        child: const Text('Use another camera', style: TextStyle(color: Colors.white)),
                      ),
                    ],
                    if (_stage == _Stage.blocked) ...[
                      const SizedBox(height: 8),
                      TextButton(
                        key: const ValueKey('tp-recheck'),
                        onPressed: _recheck,
                        child: const Text("I've allowed it", style: TextStyle(color: Colors.white)),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _round(String key, String label, IconData icon, VoidCallback? onTap, {double size = 48, Color? bg}) =>
      Semantics(
        button: true,
        label: label,
        child: Tooltip(
          message: label,
          child: Material(
            color: bg ?? Colors.black54,
            shape: const CircleBorder(),
            child: InkWell(
              key: ValueKey(key),
              customBorder: const CircleBorder(),
              onTap: onTap,
              child: SizedBox(
                width: size,
                height: size,
                child: Icon(icon, color: onTap == null ? Colors.white38 : Colors.white, size: size * 0.5),
              ),
            ),
          ),
        ),
      );

  Widget _recorder(BuildContext context) {
    final p = _p!;
    final rec = _rec!;
    final landscape = MediaQuery.orientationOf(context) == Orientation.landscape;
    final busyCam = p.recording || p.phase == PrompterPhase.countdown;
    final panelFraction = landscape ? 0.42 : 0.36;
    final align = switch (p.prefs.position) {
      PanelPosition.top => Alignment.topCenter,
      PanelPosition.middle => Alignment.center,
      PanelPosition.bottom => Alignment.bottomCenter,
    };
    return Stack(
      fit: StackFit.expand,
      children: [
        Center(child: rec.preview()),
        SafeArea(
          child: LayoutBuilder(
            builder: (context, box) {
              final panelH = box.maxHeight * panelFraction;
              return Stack(
                children: [
                  // The script panel: drag to scroll by hand.
                  Align(
                    alignment: align,
                    child: Padding(
                      padding: EdgeInsets.only(
                        top: p.prefs.position == PanelPosition.top ? 56 : 0,
                        bottom: p.prefs.position == PanelPosition.bottom ? (landscape ? 72 : 150) : 0,
                      ),
                      child: Semantics(
                        label: 'Script. Drag to scroll.',
                        child: GestureDetector(
                          key: const ValueKey('tp-panel'),
                          onVerticalDragUpdate: (d) => p.scrollBy(-d.delta.dy),
                          child: Container(
                            height: panelH,
                            width: landscape ? box.maxWidth * 0.7 : double.infinity,
                            margin: const EdgeInsets.symmetric(horizontal: 12),
                            padding: const EdgeInsets.symmetric(horizontal: 16),
                            decoration: BoxDecoration(
                              color: Colors.black.withValues(alpha: p.prefs.opacity),
                              borderRadius: BorderRadius.circular(14),
                            ),
                            child: Stack(
                              children: [
                                Transform(
                                  alignment: Alignment.center,
                                  transform: p.prefs.mirror
                                      ? (Matrix4.identity()..scaleByDouble(-1, 1, 1, 1))
                                      : Matrix4.identity(),
                                  child: SingleChildScrollView(
                                    controller: _scroll,
                                    physics: const NeverScrollableScrollPhysics(),
                                    padding: EdgeInsets.only(top: 12, bottom: panelH * 0.7),
                                    child: Text(
                                      _text,
                                      key: const ValueKey('tp-text'),
                                      textDirection: textDirectionOf(_text), // Urdu and Arabic read right to left
                                      style: TextStyle(
                                        color: Colors.white,
                                        fontSize: p.prefs.fontSize,
                                        height: 1.35,
                                        fontWeight: FontWeight.w600,
                                      ),
                                    ),
                                  ),
                                ),
                                // The reading line: where your eyes should be.
                                Positioned(
                                  left: 0,
                                  right: 0,
                                  top: 12 + p.prefs.fontSize * 1.35,
                                  child: IgnorePointer(child: Container(height: 1.5, color: Colors.white24)),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                    ),
                  ),
                  // Top bar: close, recording indicator and timer, camera switch, settings.
                  Positioned(
                    left: 8,
                    right: 8,
                    top: 4,
                    child: Row(
                      children: [
                        _round('tp-close', 'Close', Icons.close, () => Navigator.of(context).maybePop(), size: 44),
                        const Spacer(),
                        if (p.recording)
                          Semantics(
                            liveRegion: true,
                            label: p.phase == PrompterPhase.paused ? 'Recording paused' : 'Recording',
                            child: Container(
                              key: const ValueKey('tp-rec'),
                              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                              decoration: BoxDecoration(color: Colors.black54, borderRadius: BorderRadius.circular(20)),
                              child: Row(
                                children: [
                                  Icon(
                                    Icons.circle,
                                    size: 12,
                                    color: p.phase == PrompterPhase.paused ? Colors.amber : Colors.red,
                                  ),
                                  const SizedBox(width: 6),
                                  Text(
                                    '${p.phase == PrompterPhase.paused ? 'Paused' : 'REC'} ${formatDuration(p.elapsed)}'
                                    '${_editCost(p.elapsed)}',
                                    key: const ValueKey('tp-timer'),
                                    style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        const Spacer(),
                        _round(
                          'tp-switch',
                          'Switch camera',
                          Icons.cameraswitch_outlined,
                          busyCam || _cams.length < 2 ? null : _switchCamera,
                          size: 44,
                        ),
                        const SizedBox(width: 8),
                        _round('tp-settings', 'Teleprompter settings', Icons.tune_rounded, _settings, size: 44),
                      ],
                    ),
                  ),
                  // Bottom controls.
                  Positioned(
                    left: 12,
                    right: 12,
                    bottom: 8,
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        if (_note != null)
                          Container(
                            key: const ValueKey('tp-note'),
                            margin: const EdgeInsets.only(bottom: 8),
                            padding: const EdgeInsets.all(8),
                            decoration: BoxDecoration(color: Colors.black87, borderRadius: BorderRadius.circular(8)),
                            child: Text(_note!, style: const TextStyle(color: Colors.amberAccent)),
                          ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 4),
                          decoration: BoxDecoration(color: Colors.black54, borderRadius: BorderRadius.circular(28)),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              TextButton.icon(
                                key: const ValueKey('tp-slower'),
                                onPressed: p.canGoSlower ? p.slower : null,
                                icon: const Icon(Icons.remove_rounded, color: Colors.white),
                                label: const Text('Slower', style: TextStyle(color: Colors.white)),
                              ),
                              Semantics(
                                label: 'Scroll speed ${p.speedLevel}',
                                child: Text(
                                  'Speed ${p.speedLevel}',
                                  key: const ValueKey('tp-speed'),
                                  style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700),
                                ),
                              ),
                              TextButton.icon(
                                key: const ValueKey('tp-faster'),
                                onPressed: p.canGoFaster ? p.faster : null,
                                icon: const Icon(Icons.add_rounded, color: Colors.white),
                                label: const Text('Faster', style: TextStyle(color: Colors.white)),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(height: 10),
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                          children: [
                            _round(
                              'tp-restart',
                              'Back to the start of the script',
                              Icons.vertical_align_top_rounded,
                              p.phase == PrompterPhase.countdown ? null : p.restart,
                            ),
                            if (p.phase == PrompterPhase.countdown)
                              _round(
                                'tp-cancel',
                                'Cancel countdown',
                                Icons.close,
                                p.cancelCountdown,
                                size: 72,
                                bg: Colors.red,
                              )
                            else if (p.recording)
                              _round(
                                'tp-stop',
                                'Stop recording',
                                Icons.stop_rounded,
                                _busy ? null : _stop,
                                size: 72,
                                bg: Colors.red,
                              )
                            else
                              _round(
                                'tp-record',
                                'Start recording',
                                Icons.fiber_manual_record,
                                _busy ? null : _record,
                                size: 72,
                                bg: Colors.red,
                              ),
                            if (p.recording)
                              _round(
                                'tp-pause',
                                p.phase == PrompterPhase.paused ? 'Resume recording' : 'Pause recording',
                                p.phase == PrompterPhase.paused ? Icons.play_arrow_rounded : Icons.pause_rounded,
                                rec.canPause && !_busy ? _pauseResume : null,
                              )
                            else
                              _round(
                                'tp-practice',
                                p.rehearsing ? 'Stop the practice scroll' : 'Practise: scroll without recording',
                                p.rehearsing ? Icons.pause_circle_outline : Icons.play_circle_outline,
                                p.phase == PrompterPhase.countdown ? null : p.toggleRehearsal,
                              ),
                          ],
                        ),
                      ],
                    ),
                  ),
                  if (p.phase == PrompterPhase.countdown)
                    Center(
                      child: Semantics(
                        liveRegion: true,
                        label: 'Recording starts in ${p.countdown}',
                        child: Text(
                          '${p.countdown}',
                          key: const ValueKey('tp-countdown'),
                          style: const TextStyle(color: Colors.white, fontSize: 120, fontWeight: FontWeight.w800),
                        ),
                      ),
                    ),
                ],
              );
            },
          ),
        ),
      ],
    );
  }
}
