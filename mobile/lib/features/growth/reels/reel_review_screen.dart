import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/growth/post_kit.dart';
import '../../../core/growth/reels.dart';
import '../../../core/growth/scripts.dart';
import '../../../core/providers.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/theme/app_theme.dart';
import '../growth_credits_card.dart';
import '../share_message.dart';
import 'reel_studio_screen.dart';

/// What the review screen hands back to the teleprompter.
enum ReviewResult { retake, saved, backToReel }

/// Plays a take and lets the user retake, save (replacing the Reel's previous video after confirming), share to
/// another app through the phone's share menu, or go back to the Reel. Opens either a new [take] (not yet saved) or
/// the Reel's [saved] video.
class ReelReviewScreen extends ConsumerStatefulWidget {
  const ReelReviewScreen({super.key, required this.script, this.take, this.saved})
    : assert((take == null) != (saved == null), 'a new take or a saved video');

  final GrowthScript script;
  final RecordedTake? take;
  final ReelVideo? saved;

  @override
  ConsumerState<ReelReviewScreen> createState() => _ReelReviewScreenState();
}

class _ReelReviewScreenState extends ConsumerState<ReelReviewScreen> {
  late final ReelPlayer _player = ref.read(reelPlayerFactoryProvider)();
  late ReelVideo? _saved = widget.saved;
  bool _ready = false;
  String? _playError;
  int? _bytes;
  bool _busy = false;
  String? _note;

  String get _path => _saved?.path ?? widget.take!.path;
  bool get _unsaved => _saved == null;

  @override
  void initState() {
    super.initState();
    _open();
  }

  Future<void> _open() async {
    try {
      await _player.open(_path);
      _player.changes.addListener(_onPlayer);
      final bytes = await ref.read(reelVideoStoreProvider).fileSize(_path);
      if (!mounted) return;
      setState(() {
        _ready = true;
        _bytes = bytes;
      });
    } catch (_) {
      if (mounted) setState(() => _playError = "This video can't be played here, but it's still on your phone.");
    }
  }

  void _onPlayer() {
    if (mounted) setState(() {});
  }

  @override
  void dispose() {
    _player.changes.removeListener(_onPlayer);
    _player.close();
    super.dispose();
  }

  Future<bool> _confirm(String title, String body, String yes) async =>
      await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
          title: Text(title),
          content: Text(body),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(key: const ValueKey('rv-confirm'), onPressed: () => Navigator.pop(c, true), child: Text(yes)),
          ],
        ),
      ) ??
      false;

  Future<bool> _discardUnsaved() async {
    if (!_unsaved) return true;
    if (!await _confirm('Discard this take?', "It hasn't been saved and will be deleted.", 'Discard')) return false;
    await ref.read(reelVideoStoreProvider).discard(widget.take!.path);
    return true;
  }

  Future<void> _retake() async {
    if (await _discardUnsaved() && mounted) Navigator.of(context).pop(ReviewResult.retake);
  }

  Future<void> _back() async {
    if (await _discardUnsaved() && mounted) {
      Navigator.of(context).pop(_unsaved ? ReviewResult.backToReel : ReviewResult.saved);
    }
  }

  Future<bool> _save() async {
    final store = ref.read(reelVideoStoreProvider);
    final old = await store.video(widget.script.id);
    if (old != null &&
        !await _confirm(
          'Replace your saved video?',
          'This Reel keeps one video. Saving this take '
              'replaces the one you saved on ${_date(old.createdAt)}.',
          'Replace',
        )) {
      return false;
    }
    setState(() {
      _busy = true;
      _note = null;
    });
    try {
      await _player.pause();
      final v = await store.save(
        widget.script.id,
        widget.take!.path,
        duration: _ready ? _player.duration : widget.take!.duration,
        size: _ready && _player.size != Size.zero ? _player.size : null,
      );
      ref.invalidate(reelVideoProvider(widget.script.id));
      if (!mounted) return true;
      await _player.close();
      _player.changes.removeListener(_onPlayer);
      setState(() {
        _saved = v;
        _ready = false;
        _note = kIsWeb
            ? 'Kept in this browser tab, linked to this Reel. Closing or reloading the tab removes it: send it to '
                  'Edit with AI or download it first.'
            : 'Saved on this phone, linked to this Reel.';
      });
      await _open();
      return true;
    } on ReelStorageError catch (e) {
      if (mounted) setState(() => _note = e.message);
      return false;
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _aiEdit() async {
    if (_unsaved && !await _save()) return;
    final path = _saved?.path;
    if (path == null || !mounted) return;
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => ReelStudioScreen(initialPath: path, script: widget.script),
      ),
    );
  }

  Future<void> _share() async {
    if (!await ownFeaturesOpen(context, ref)) return;
    if (!mounted || (_unsaved && !await _save())) return;
    if (!mounted) return;
    final message = await askShareMessage(context, initial: shareCaption(widget.script), what: 'video');
    if (message == null || !mounted) return;
    final v = _saved!;
    setState(() {
      _busy = true;
      _note = null;
    });
    try {
      await _player.pause();
      final r = await ref.read(reelSharerProvider).shareVideo(v.path, text: message, subject: widget.script.title);
      if (!mounted) return;
      setState(
        () => _note = switch (r) {
          ShareOutcome.chosen when kIsWeb => 'Downloaded to this computer. Upload it wherever you post.',
          ShareOutcome.chosen => 'Sent to the app you chose. Your video stays saved here.',
          ShareOutcome.dismissed => 'Share cancelled. Your video stays saved here.',
          ShareOutcome.unavailable => "This phone couldn't open the share menu. Your video stays saved here.",
        },
      );
    } catch (_) {
      if (mounted) setState(() => _note = "Couldn't share the video. It stays saved here; please try again.");
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// The raw video, as recorded, into the phone's gallery (album YourCounselor): no editing needed.
  Future<void> _toGallery() async {
    if (!await ownFeaturesOpen(context, ref)) return;
    if (!mounted || (_unsaved && !await _save())) return;
    final v = _saved!;
    setState(() {
      _busy = true;
      _note = null;
    });
    try {
      await ref.read(reelPosterProvider).save(v.path, video: true);
      if (mounted) setState(() => _note = 'Saved to your gallery (album YourCounselor). Post it from there.');
    } catch (_) {
      if (mounted) {
        setState(() => _note = "Couldn't save to the gallery. Allow photo access for YourCounselor and try again.");
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _delete() async {
    if (!await _confirm(
      'Delete this video?',
      kIsWeb ? 'It will be removed from this browser tab.' : 'It will be removed from this phone.',
      'Delete',
    )) {
      return;
    }
    await ref.read(reelVideoStoreProvider).delete(widget.script.id);
    ref.invalidate(reelVideoProvider(widget.script.id));
    if (mounted) Navigator.of(context).pop(ReviewResult.backToReel);
  }

  String _date(DateTime d) {
    const m = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    final l = d.toLocal();
    return '${l.day} ${m[l.month - 1]}, ${l.hour.toString().padLeft(2, '0')}:${l.minute.toString().padLeft(2, '0')}';
  }

  String get _info {
    final parts = <String>[];
    final d = _ready ? _player.duration : (_saved?.duration ?? widget.take?.duration);
    if (d != null && d > Duration.zero) parts.add(formatDuration(d));
    final size = _ready ? _player.size : null;
    if (size != null && size != Size.zero) parts.add('${size.width.round()}×${size.height.round()}');
    final bytes = _bytes ?? _saved?.bytes;
    if (bytes != null) parts.add(formatBytes(bytes));
    return parts.join(' · ');
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !_unsaved,
    onPopInvokedWithResult: (didPop, _) {
      if (!didPop) _back();
    },
    child: Scaffold(
      appBar: AppBar(
        title: Text(_unsaved ? 'Review your take' : 'Your Reel video'),
        leading: IconButton(
          key: const ValueKey('rv-back'),
          tooltip: 'Back to the Reel',
          icon: const Icon(Icons.arrow_back),
          onPressed: _busy ? null : _back,
        ),
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
          children: [
            Text(widget.script.title, style: AppText.sectionTitle),
            const SizedBox(height: 10),
            ConstrainedBox(
              constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.55),
              child: Container(
                color: Colors.black,
                alignment: Alignment.center,
                child: _playError != null
                    ? Padding(
                        padding: const EdgeInsets.all(20),
                        child: Text(
                          _playError!,
                          style: const TextStyle(color: Colors.white),
                          textAlign: TextAlign.center,
                        ),
                      )
                    : !_ready
                    ? const Padding(padding: EdgeInsets.all(40), child: CircularProgressIndicator())
                    : Stack(
                        alignment: Alignment.center,
                        children: [
                          _player.view(),
                          Semantics(
                            button: true,
                            label: _player.isPlaying ? 'Pause video' : 'Play video',
                            child: IconButton.filledTonal(
                              key: const ValueKey('rv-play'),
                              iconSize: 40,
                              onPressed: () => _player.isPlaying ? _player.pause() : _player.play(),
                              icon: Icon(_player.isPlaying ? Icons.pause_rounded : Icons.play_arrow_rounded),
                            ),
                          ),
                        ],
                      ),
              ),
            ),
            const SizedBox(height: 8),
            Text(_info, key: const ValueKey('rv-info'), style: AppText.caption),
            if (_note != null) ...[
              const SizedBox(height: 8),
              Text(_note!, key: const ValueKey('rv-note'), style: AppText.small),
            ],
            const SizedBox(height: 16),
            if (_unsaved) ...[
              Row(
                children: [
                  Expanded(
                    child: OutlinedButton.icon(
                      key: const ValueKey('rv-retake'),
                      icon: const Icon(Icons.replay_rounded),
                      onPressed: _busy ? null : _retake,
                      label: const Text('Retake'),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: FilledButton.icon(
                      key: const ValueKey('rv-save'),
                      icon: const Icon(Icons.save_alt_rounded),
                      onPressed: _busy ? null : _save,
                      label: const Text('Save'),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 10),
            ],
            if (ref.watch(reelCreditsProvider).asData?.value.available ?? false) ...[
              FilledButton.icon(
                key: const ValueKey('rv-ai-edit'),
                icon: const Icon(Icons.auto_awesome_rounded),
                onPressed: _busy ? null : _aiEdit,
                label: const Text('Edit with AI (captions, graphics, music)'),
              ),
              const SizedBox(height: 10),
            ],
            if (!kIsWeb) ...[
              FilledButton.tonalIcon(
                key: const ValueKey('rv-gallery'),
                icon: const Icon(Icons.download_rounded),
                onPressed: _busy ? null : _toGallery,
                label: Text(_unsaved ? 'Save and download to gallery' : 'Download to gallery (no editing)'),
              ),
              const SizedBox(height: 10),
            ],
            FilledButton.tonalIcon(
              key: const ValueKey('rv-share'),
              icon: Icon(kIsWeb ? Icons.download_rounded : Icons.share_rounded),
              onPressed: _busy ? null : _share,
              label: Text(
                kIsWeb
                    ? (_unsaved ? 'Save and download' : 'Download video')
                    : (_unsaved ? 'Save and share / edit in another app' : 'Share / edit in another app'),
              ),
            ),
            const SizedBox(height: 8),
            Text(
              kIsWeb
                  ? 'Downloads the video to this computer. Upload it to Instagram, YouTube or any editor from there.'
                  : "Opens your phone's share menu: Instagram, video editors and other apps that accept videos appear "
                        "there. You finish posting in that app. If an app (for example ChatGPT or Flow) isn't listed, "
                        'save the video from the share menu, then upload it from inside that app.',
              style: AppText.caption,
            ),
            if (!_unsaved) ...[
              const SizedBox(height: 16),
              TextButton.icon(
                key: const ValueKey('rv-delete'),
                icon: const Icon(Icons.delete_outline_rounded, color: AppColors.crisis),
                onPressed: _busy ? null : _delete,
                label: const Text('Delete this video', style: TextStyle(color: AppColors.crisis)),
              ),
            ],
            if (_busy) const Padding(padding: EdgeInsets.only(top: 12), child: LinearProgressIndicator()),
          ],
        ),
      ),
    ),
  );
}
