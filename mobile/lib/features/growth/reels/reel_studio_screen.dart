// AI Reel Studio: choose a video (a teleprompter recording or any upload up to 3 minutes), pick how it should look,
// confirm no client appears, then the server edits it. The counsellor checks the words, watches progress, previews
// and saves the reel to their phone or PC; "Done" deletes our working copy at once (otherwise after 24 hours).
import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:video_player/video_player.dart';

import '../../../core/api/api_exceptions.dart';
import '../../../core/api/billing_models.dart';
import '../../../core/billing/purchase.dart';
import '../../../core/growth/reel_studio.dart';
import '../../../core/providers.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/surfaces.dart';

class ReelStudioScreen extends ConsumerStatefulWidget {
  const ReelStudioScreen({super.key, this.initialPath, this.scriptText, this.pollEvery = const Duration(seconds: 3)});

  /// A teleprompter recording to edit (otherwise the counsellor picks a video).
  final String? initialPath;

  /// The approved script, to compare with what was said (differences are reported, never applied).
  final String? scriptText;
  final Duration pollEvery;

  @override
  ConsumerState<ReelStudioScreen> createState() => _ReelStudioScreenState();
}

class _ReelStudioScreenState extends ConsumerState<ReelStudioScreen> {
  XFile? _file;
  int? _size;
  late ReelOptions _o = ReelOptions(script: widget.scriptText);
  bool _noClient = false;
  bool _busy = false;
  double? _upload;
  String? _note;
  ReelJob? _job;
  Timer? _poll;

  @override
  void initState() {
    super.initState();
    if (widget.initialPath != null) _setFile(XFile(widget.initialPath!));
  }

  @override
  void dispose() {
    _poll?.cancel();
    super.dispose();
  }

  ReelStudioRepository get _repo => ref.read(reelStudioRepositoryProvider);

  Future<void> _pick() async {
    final f = await ImagePicker().pickVideo(source: ImageSource.gallery, maxDuration: const Duration(minutes: 3));
    if (f != null) _setFile(f);
  }

  void _setFile(XFile f) {
    setState(() {
      _file = f;
      _size = null;
      _note = null;
    });
    f.length().then((n) => mounted && _file == f ? setState(() => _size = n) : null, onError: (_) {});
  }

  bool get _tooBig => (_size ?? 0) > reelMaxBytes;

  Future<bool> _buy(int quantity) async {
    final flow = PurchaseFlow(ref.read(billingRepositoryProvider), ref.read(paymentGatewayProvider));
    final outcome = await flow.buy(plan: 'reel_pack', quantity: quantity);
    ref.invalidate(reelCreditsProvider);
    ref.invalidate(growthCreditsProvider);
    if (!mounted) return outcome is PurchaseDone;
    final msg = switch (outcome) {
      PurchaseDone() => 'Payment received. Your Complete reels are ready.',
      PurchaseCancelled() => 'Payment cancelled. Nothing was charged.',
      PurchasePending() => "Your payment is still being confirmed. You won't be charged twice.",
      PurchaseFailed(:final message) => message,
    };
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
    return outcome is PurchaseDone;
  }

  Future<void> _make() async {
    final file = _file;
    if (file == null || !_noClient) return;
    setState(() {
      _busy = true;
      _note = null;
      _upload = 0;
    });
    String? createdId;
    try {
      final created = await _repo.create(_o, contentType: reelContentType(file.name), size: await file.length());
      createdId = created.id;
      try {
        await _repo.upload(created, file, onProgress: (p) => mounted ? setState(() => _upload = p) : null);
      } on Object catch (e) {
        _discard(createdId);
        if (mounted) setState(() => _note = reelUploadProblem(e));
        return;
      }
      final started = await _repo.start(created.id);
      if (!mounted) return;
      setState(() {
        _job = started;
        _upload = null;
      });
      _watch();
    } on PaymentRequired {
      _discard(createdId);
      if (mounted) setState(() => _note = 'You need a Complete reel credit to edit this video. Buy one below.');
      ref.invalidate(reelCreditsProvider);
    } on BillingRefused catch (e) {
      if (mounted) setState(() => _note = e.message);
    } on Object {
      if (mounted) setState(() => _note = "Couldn't send the video. Check your connection and try again.");
    } finally {
      if (mounted) {
        setState(() {
          _busy = false;
          _upload = null;
        });
      }
    }
  }

  void _discard(String? id) {
    if (id != null) _repo.discard(id).catchError((Object _) {}); // never blocks the screen
  }

  void _watch() {
    _poll?.cancel();
    _poll = Timer.periodic(widget.pollEvery, (_) async {
      final id = _job?.id;
      if (id == null) return;
      try {
        final j = await _repo.job(id);
        if (!mounted) return;
        setState(() => _job = j);
        if (!j.working) _poll?.cancel();
      } on Object {
        // a missed poll is retried on the next tick
      }
    });
  }

  Future<void> _done() async {
    final id = _job?.id;
    if (id != null) {
      try {
        await _repo.done(id);
      } on Object {
        // files are deleted after 24 hours anyway
      }
    }
    if (mounted) Navigator.of(context).maybePop();
  }

  @override
  Widget build(BuildContext context) {
    final job = _job;
    return Scaffold(
      appBar: AppBar(title: const Text('AI Reel Studio')),
      body: SafeArea(
        child: job == null
            ? _setup()
            : job.status == 'awaiting_review'
            ? _SpellingCheck(
                job: job,
                onSent: (j) {
                  setState(() => _job = j);
                  _watch();
                },
              )
            : job.status == 'done'
            ? _Result(job: job, onDone: _done)
            : _Progress(job: job),
      ),
    );
  }

  Widget _setup() {
    final credits = ref.watch(reelCreditsProvider).asData?.value;
    final file = _file;
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
      children: [
        const Text(
          'Turn any video (up to 3 minutes) into a professional reel: trimmed pauses, captions, graphics and '
          'music, from your own words.',
          style: AppText.bodyMuted,
        ),
        const SizedBox(height: 16),
        AppCard(
          child: Row(
            children: [
              const Icon(Icons.movie_outlined, color: AppColors.deepPurple),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(file == null ? 'No video chosen' : file.name, style: AppText.label),
                    const SizedBox(height: 2),
                    Text(
                      file == null
                          ? 'Up to $reelMaxMinutes minutes, maximum ${reelSize(reelMaxBytes)}'
                          : _size == null
                          ? 'Ready'
                          : _tooBig
                          ? '${reelSize(_size!)}: too large (maximum ${reelSize(reelMaxBytes)})'
                          : '${reelSize(_size!)} · ready to send (up to $reelMaxMinutes minutes, max ${reelSize(reelMaxBytes)})',
                      key: const ValueKey('rs-size'),
                      style: AppText.caption.copyWith(color: _tooBig ? AppColors.crisis : null),
                    ),
                  ],
                ),
              ),
              TextButton(
                key: const ValueKey('rs-pick'),
                onPressed: _busy ? null : _pick,
                child: Text(file == null ? 'Choose video' : 'Change'),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        _choice(
          'How',
          {'edited': 'Edited (pauses and retakes trimmed)', 'full': 'Full video (nothing cut)'},
          _o.mode,
          (v) => _o = _o.copyWith(mode: v),
        ),
        _choice('Shape', reelShapes, _o.shape, (v) => _o = _o.copyWith(shape: v)),
        if (_o.shape != 'original') _choice('Framing', reelFramings, _o.framing, (v) => _o = _o.copyWith(framing: v)),
        _choice('Style', reelPresets, _o.preset, (v) => _o = _o.copyWith(preset: v)),
        _choice('Intensity', reelIntensities, _o.intensity, (v) => _o = _o.copyWith(intensity: v)),
        _choice('Music', reelMusic, _o.music, (v) => _o = _o.copyWith(music: v)),
        _choice('End card asks to', reelEndCards, _o.endCard, (v) => _o = _o.copyWith(endCard: v)),
        if (_o.endCard != 'none')
          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: TextField(
              key: const ValueKey('rs-handle'),
              decoration: const InputDecoration(labelText: 'Instagram handle (optional)', prefixText: '@'),
              onChanged: (v) => _o = _o.copyWith(handle: v),
            ),
          ),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('Let me check the words before editing'),
          value: _o.review,
          onChanged: (v) => setState(() => _o = _o.copyWith(review: v)),
        ),
        CheckboxListTile(
          key: const ValueKey('rs-no-client'),
          contentPadding: EdgeInsets.zero,
          controlAffinity: ListTileControlAffinity.leading,
          title: const Text('No client appears or is named in this video'),
          value: _noClient,
          onChanged: (v) => setState(() => _noClient = v ?? false),
        ),
        if (credits != null && credits.pricing) _CreditsBox(credits: credits, onBuy: _buy),
        if (_note != null)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(_note!, style: AppText.small.copyWith(color: AppColors.crisis)),
          ),
        const SizedBox(height: 12),
        if (_upload != null) ...[
          LinearProgressIndicator(value: _upload),
          const SizedBox(height: 6),
          Text(
            (_upload ?? 0) >= 1
                ? 'Video sent. Starting the edit…'
                : 'Sending your video… ${((_upload ?? 0) * 100).round()}%'
                      '${_size != null ? ' of ${reelSize(_size!)}' : ''} (keep this screen open)',
            key: const ValueKey('rs-upload'),
            style: AppText.label,
          ),
          const SizedBox(height: 10),
        ],
        FilledButton.icon(
          key: const ValueKey('rs-make'),
          icon: const Icon(Icons.auto_awesome_rounded),
          onPressed: _busy || file == null || !_noClient || _tooBig ? null : _make,
          label: const Text('Make my reel'),
        ),
        const SizedBox(height: 8),
        const Text(
          'Your video is edited on our secure server and deleted within 24 hours, or as soon as you tap Done. '
          'Your original stays on your phone.',
          style: AppText.caption,
        ),
      ],
    );
  }

  Widget _choice(String label, Map<String, String> options, String value, void Function(String) set) => Padding(
    padding: const EdgeInsets.only(bottom: 12),
    child: DropdownButtonFormField<String>(
      key: ValueKey('rs-$label'),
      initialValue: value,
      isExpanded: true,
      decoration: InputDecoration(labelText: label),
      items: [for (final e in options.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
      onChanged: _busy ? null : (v) => setState(() => set(v ?? value)),
    ),
  );
}

class _CreditsBox extends StatefulWidget {
  const _CreditsBox({required this.credits, required this.onBuy});

  final ReelCredits credits;
  final Future<bool> Function(int quantity) onBuy;

  @override
  State<_CreditsBox> createState() => _CreditsBoxState();
}

class _CreditsBoxState extends State<_CreditsBox> {
  int _qty = 1;
  bool _buying = false;

  @override
  Widget build(BuildContext context) {
    final offer = widget.credits.offer;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Complete reels left: ${widget.credits.credits}',
            key: const ValueKey('rs-credits'),
            style: AppText.label,
          ),
          if (offer != null) ...[
            const SizedBox(height: 4),
            Text(
              'Each Complete reel = one script with its free guide + one AI-edited reel. '
              '${formatMoney(offer.price, offer.currency)} each, valid ${offer.days} days. Prices follow AI '
              'service costs and may change for new purchases (see Clinician Terms).',
              style: AppText.caption,
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                IconButton(
                  onPressed: _qty > 1 ? () => setState(() => _qty--) : null,
                  icon: const Icon(Icons.remove_circle_outline),
                ),
                Text('$_qty', key: const ValueKey('rs-qty'), style: AppText.label),
                IconButton(
                  key: const ValueKey('rs-qty-plus'),
                  onPressed: _qty < 50 ? () => setState(() => _qty++) : null,
                  icon: const Icon(Icons.add_circle_outline),
                ),
                const Spacer(),
                FilledButton.tonal(
                  key: const ValueKey('rs-buy'),
                  onPressed: _buying
                      ? null
                      : () async {
                          setState(() => _buying = true);
                          await widget.onBuy(_qty);
                          if (mounted) setState(() => _buying = false);
                        },
                  child: Text('Buy · ${formatMoney(offer.price * _qty, offer.currency)}'),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _Progress extends StatelessWidget {
  const _Progress({required this.job});

  final ReelJob job;

  @override
  Widget build(BuildContext context) {
    if (job.status == 'failed' || job.status == 'expired') {
      return Padding(
        padding: const EdgeInsets.all(24),
        child: Text(job.error ?? 'This reel could not be made. Your credit was given back.', style: AppText.body),
      );
    }
    final current = job.steps.indexOf(job.stepLabel ?? '');
    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        const Text('Your reel is in the edit room', style: AppText.sectionTitle),
        const SizedBox(height: 6),
        const Text('You can leave this screen; editing continues on our side.', style: AppText.smallMuted),
        const SizedBox(height: 16),
        for (var i = 0; i < job.steps.length; i++)
          ListTile(
            contentPadding: EdgeInsets.zero,
            leading: Icon(
              i < current ? Icons.check_circle : (i == current ? Icons.radio_button_checked : Icons.circle_outlined),
              color: i <= current ? AppColors.deepPurple : AppColors.muted,
            ),
            title: Text(job.steps[i], style: i == current ? AppText.label : AppText.small),
          ),
      ],
    );
  }
}

class _SpellingCheck extends ConsumerStatefulWidget {
  const _SpellingCheck({required this.job, required this.onSent});

  final ReelJob job;
  final void Function(ReelJob) onSent;

  @override
  ConsumerState<_SpellingCheck> createState() => _SpellingCheckState();
}

class _SpellingCheckState extends ConsumerState<_SpellingCheck> {
  List<ReelWord>? _words;
  final Map<int, String> _fixes = {};
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    ref.read(reelStudioRepositoryProvider).transcript(widget.job.id).then((w) {
      if (mounted) setState(() => _words = w);
    }, onError: (_) => mounted ? setState(() => _words = const []) : null);
  }

  Future<void> _edit(ReelWord w) async {
    final ctl = TextEditingController(text: _fixes[w.index] ?? w.text);
    final v = await showDialog<String>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Fix this word'),
        content: TextField(key: const ValueKey('rs-fix'), controller: ctl, autofocus: true, maxLength: 40),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, ctl.text.trim()), child: const Text('Save')),
        ],
      ),
    );
    if (v != null && v.isNotEmpty && v != w.text) setState(() => _fixes[w.index] = v);
  }

  Future<void> _send() async {
    setState(() => _busy = true);
    try {
      widget.onSent(await ref.read(reelStudioRepositoryProvider).fixTranscript(widget.job.id, _fixes));
    } on Object {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final words = _words;
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        const Text('Quick spelling check', style: AppText.sectionTitle),
        const SizedBox(height: 6),
        const Text(
          'This is what we heard. Tap any word we got wrong (names especially). Captions and graphics use these '
          'words. If you do nothing, editing continues by itself in 10 minutes.',
          style: AppText.smallMuted,
        ),
        const SizedBox(height: 14),
        if (words == null)
          const Center(child: CircularProgressIndicator())
        else
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              for (final w in words)
                ActionChip(
                  key: ValueKey('rs-word-${w.index}'),
                  label: Text(_fixes[w.index] ?? w.text),
                  backgroundColor: _fixes.containsKey(w.index) ? AppColors.surface : null,
                  onPressed: _busy ? null : () => _edit(w),
                ),
            ],
          ),
        const SizedBox(height: 20),
        FilledButton(
          key: const ValueKey('rs-words-ok'),
          onPressed: _busy || words == null ? null : _send,
          child: Text(_fixes.isEmpty ? 'All correct, go ahead' : 'Save ${_fixes.length} fixes and go ahead'),
        ),
      ],
    );
  }
}

class _Result extends StatefulWidget {
  const _Result({required this.job, required this.onDone});

  final ReelJob job;
  final Future<void> Function() onDone;

  @override
  State<_Result> createState() => _ResultState();
}

class _ResultState extends State<_Result> {
  VideoPlayerController? _player;
  String? _saving;

  @override
  void initState() {
    super.initState();
    final url = widget.job.downloads['reel_720'] ?? widget.job.downloads['reel_1080'];
    if (url != null) {
      _player = VideoPlayerController.networkUrl(Uri.parse(url))
        ..initialize().then((_) => mounted ? setState(() {}) : null, onError: (_) {});
    }
  }

  @override
  void dispose() {
    _player?.dispose();
    super.dispose();
  }

  Future<void> _save(String key, String name) async {
    final url = widget.job.downloads[key];
    if (url == null) return;
    if (kIsWeb) {
      await launchUrl(Uri.parse(url), webOnlyWindowName: '_blank');
      return;
    }
    setState(() => _saving = key);
    try {
      final dir = await getTemporaryDirectory();
      final path = '${dir.path}/$name';
      await Dio().download(url, path);
      await SharePlus.instance.share(ShareParams(files: [XFile(path)], text: widget.job.postCaption));
    } on Object {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text("Couldn't save the reel. Try again.")));
      }
    } finally {
      if (mounted) setState(() => _saving = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    final p = _player;
    final d = widget.job.downloads;
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        const Text('Fresh out of the edit room', style: AppText.sectionTitle),
        const SizedBox(height: 12),
        if (p != null && p.value.isInitialized)
          GestureDetector(
            onTap: () => setState(() => p.value.isPlaying ? p.pause() : p.play()),
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxHeight: 460),
                child: AspectRatio(aspectRatio: p.value.aspectRatio, child: VideoPlayer(p)),
              ),
            ),
          ),
        for (final w in widget.job.warnings)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text('Tip: $w', style: AppText.caption),
          ),
        const SizedBox(height: 16),
        if (d.containsKey('reel_1080'))
          FilledButton.icon(
            key: const ValueKey('rs-save'),
            icon: const Icon(Icons.download_rounded),
            onPressed: _saving != null ? null : () => _save('reel_1080', 'reel-1080p.mp4'),
            label: const Text('Save / share reel (full HD)'),
          ),
        if (d.containsKey('reel_1080_nomusic'))
          OutlinedButton.icon(
            key: const ValueKey('rs-save-nomusic'),
            icon: const Icon(Icons.music_off_rounded),
            onPressed: _saving != null ? null : () => _save('reel_1080_nomusic', 'reel-1080p-no-music.mp4'),
            label: const Text('Without music (add music on Instagram)'),
          ),
        if (d.containsKey('cover'))
          TextButton.icon(
            icon: const Icon(Icons.image_outlined),
            onPressed: _saving != null ? null : () => _save('cover', 'cover.jpg'),
            label: const Text('Cover photo'),
          ),
        if (widget.job.postCaption.isNotEmpty) ...[
          const SizedBox(height: 12),
          const Text('Caption for your post', style: AppText.label),
          const SizedBox(height: 4),
          SelectableText(widget.job.postCaption, style: AppText.small),
          TextButton.icon(
            icon: const Icon(Icons.copy_rounded),
            onPressed: () => Clipboard.setData(ClipboardData(text: widget.job.postCaption)),
            label: const Text('Copy caption'),
          ),
        ],
        const SizedBox(height: 16),
        OutlinedButton(
          key: const ValueKey('rs-done'),
          onPressed: widget.onDone,
          child: const Text("Done (I've saved it): delete it from the server"),
        ),
        const SizedBox(height: 6),
        const Text('Not tapped? It is deleted automatically after 24 hours.', style: AppText.caption),
      ],
    );
  }
}
