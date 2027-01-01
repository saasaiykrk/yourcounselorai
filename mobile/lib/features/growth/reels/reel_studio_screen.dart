// AI Reel Studio: choose a video (a teleprompter recording or any upload up to 1 minute; admins 15), pick how it should look,
// confirm no client appears, then the server edits it. The counsellor checks the words, watches progress, previews
// and saves the reel to their phone or PC; "Done" deletes our working copy at once (otherwise after 24 hours).
import 'dart:async';
import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:file_selector/file_selector.dart';
import 'package:image_picker/image_picker.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:video_player/video_player.dart';

import '../../../core/widgets/wait_panel.dart';
import '../../../core/api/api_exceptions.dart';
import '../../../core/growth/credits.dart';
import '../../../core/growth/post_kit.dart';
import '../../../core/growth/languages.dart';
import '../../../core/growth/reel_studio.dart';
import '../../../core/growth/reels.dart' show ShareOutcome, reelFileName, teleprompterText;
import '../../../core/growth/scripts.dart';
import '../../../core/providers.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/surfaces.dart';
import '../growth_credits_card.dart' show buyGrowthCredits, offerLabel;
import 'reel_buy.dart';
import '../share_message.dart';

class ReelStudioScreen extends ConsumerStatefulWidget {
  const ReelStudioScreen({
    super.key,
    this.initialPath,
    this.scriptText,
    this.script,
    this.pollEvery = const Duration(seconds: 3),
  });

  /// A teleprompter recording to edit (otherwise the counsellor picks a video).
  final String? initialPath;

  /// The approved script, to compare with what was said (differences are reported, never applied).
  final String? scriptText;

  /// The approved script this reel was recorded from: its caption, pinned comment and keyword reply go into the
  /// Post kit, and its words are compared with what was said.
  final GrowthScript? script;
  final Duration pollEvery;

  @override
  ConsumerState<ReelStudioScreen> createState() => _ReelStudioScreenState();
}

class _ReelStudioScreenState extends ConsumerState<ReelStudioScreen> {
  XFile? _file;
  int? _size;
  late ReelOptions _o = ReelOptions(
    script: widget.scriptText ?? (widget.script == null ? null : teleprompterText(widget.script!)),
    // A script in Tamil, Arabic…: captions listen in that language (English, Hindi, Hinglish are detected as before).
    language: widget.script != null && !coreLanguages.contains(widget.script!.language)
        ? widget.script!.language
        : null,
  );
  bool _noClient = false;
  bool _busy = false;
  double? _upload;
  String? _note;
  ReelJob? _job;
  Timer? _poll;

  @override
  void initState() {
    super.initState();
    final path = widget.initialPath;
    // A browser take is a `blob:` address with its file name after `#` (see reels_web.dart).
    if (path != null) _setFile(kIsWeb ? XFile(path.split('#').first, name: reelFileName(path)) : XFile(path));
  }

  @override
  void dispose() {
    _poll?.cancel();
    _editList.dispose();
    super.dispose();
  }

  ReelStudioRepository get _repo => ref.read(reelStudioRepositoryProvider);

  Future<void> _pick() async {
    final f = await ImagePicker().pickVideo(
      source: ImageSource.gallery,
      maxDuration: Duration(seconds: _maxSeconds),
    );
    if (f != null) _setFile(f);
  }

  void _setFile(XFile f) {
    setState(() {
      _file = f;
      _size = null;
      _seconds = null;
      _note = null;
    });
    f.length().then((n) => mounted && _file == f ? setState(() => _size = n) : null, onError: (_) {});
    // Owner, 26 Dec 2026: a video over the limit is stopped here, before it uploads (the server checks it too).
    ref.read(videoSecondsProvider)(f.path).then((v) => mounted && _file == f ? setState(() => _seconds = v) : null);
  }

  /// The chosen video's length, when the phone could read it.
  double? _seconds;
  bool get _tooLong => (_seconds ?? 0) > _maxSeconds + 0.5;

  /// The format the counsellor picked (asked every time): full screen, half and half, or the video's own shape.
  String? _format;
  static const _formats = [
    ('full', 'Full screen', 'You fill the 9:16 reel; captions over the video'),
    ('stage', 'Half and half', 'You on top; title and captions below'),
    ('original', 'As recorded', "Your video's own shape, no cropping"),
  ];

  void _setFormat(String f) {
    _format = f;
    _o = switch (f) {
      'full' => _o.copyWith(shape: '9:16', layout: 'full'),
      'stage' => _o.copyWith(shape: '9:16', layout: 'stage'),
      _ => _o.copyWith(shape: 'original', layout: 'full'),
    };
  }

  bool get _long => _o.editList.trim().isNotEmpty; // an edit list is filled in
  int get _maxSeconds => ref.read(reelCreditsProvider).asData?.value.maxSeconds ?? reelMaxMinutes * 60;
  int get _maxBytes => ref.read(reelCreditsProvider).asData?.value.maxBytes ?? reelMaxBytes;
  int get _maxMinutes => _maxSeconds ~/ 60;
  bool get _tooBig => (_size ?? 0) > _maxBytes;
  final _editList = TextEditingController();

  Future<void> _pasteList() async {
    final text = (await Clipboard.getData(Clipboard.kTextPlain))?.text ?? '';
    _setList(text);
  }

  Future<void> _loadList() async {
    try {
      final f = await openFile(
        acceptedTypeGroups: const [
          XTypeGroup(label: 'Text', extensions: ['txt', 'csv', 'tsv'], mimeTypes: ['text/plain', 'text/csv']),
        ],
      );
      if (f != null) _setList(await f.readAsString());
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(const SnackBar(content: Text("Couldn't open that file. Copy its text and use Paste instead.")));
      }
    }
  }

  Future<void> _planFromScript() async {
    final s = widget.script;
    if (s == null) return;
    try {
      final text = await ref.read(scriptEditPlanProvider)(s.id);
      if (!mounted) return;
      if (text.trim().isEmpty) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('No edit plan could be made from this script.')));
        return;
      }
      _setList(text);
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text("Couldn't make the edit plan. Please try again.")));
      }
    }
  }

  void _setList(String text) {
    final t = text.length > reelEditListMaxChars ? text.substring(0, reelEditListMaxChars) : text;
    _editList.text = t;
    setState(() => _o = _o.copyWith(editList: t));
  }

  Future<bool> _buy(GrowthPackOffer offer, int times) async {
    final done = await buyGrowthCredits(context, ref, offer, times);
    if (done && mounted) setState(() => _note = null);
    return done;
  }

  /// Credits this video needs (2 a minute; a 1-minute charge until the phone has read its length).
  int get _needed => ref.read(reelCreditsProvider).asData?.value.needed(_seconds) ?? 2;

  Future<void> _make() async {
    final file = _file;
    if (file == null || !_noClient) return;
    // Owner, 26 Dec 2026: never stopped by length; the credits are shown first, and if they are short, buy first.
    final credits = ref.read(reelCreditsProvider).asData?.value;
    if (credits != null && credits.pricing && credits.credits < _needed) {
      setState(
        () => _note =
            'This video needs ${creditsText(_needed)}. You have ${credits.credits}. Buy credits below, then make it.',
      );
      return;
    }
    setState(() {
      _busy = true;
      _note = null;
      _upload = 0;
    });
    String? createdId;
    try {
      final created = await _repo.create(
        _o,
        contentType: reelContentType(file.name),
        size: await file.length(),
        seconds: _seconds,
      );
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
      if (mounted) setState(() => _note = 'This video needs more credits than you have. Buy credits below.');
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
            ? _Result(
                job: job,
                onDone: _done,
                refresh: () => _repo.job(job.id),
                onJob: (j) => mounted ? setState(() => _job = j) : null,
                pollEvery: widget.pollEvery,
                script: widget.script,
              )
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
          'Turn your video into a professional reel: trimmed pauses, captions, icon scenes, graphics and music, from '
          'your own words.',
          style: AppText.bodyMuted,
        ),
        const _Step(null, 'Your video'),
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
                          ? 'Up to ${reelMinutes(_maxMinutes)}, maximum ${reelSize(_maxBytes)}'
                          : _tooLong
                          ? '${reelClock(_seconds!)} long: videos can be up to ${reelMinutes(_maxMinutes)}. Trim it in '
                                "your phone's gallery, then choose it again."
                          : _size == null
                          ? 'Ready'
                          : _tooBig
                          ? '${reelSize(_size!)}: too large (maximum ${reelSize(_maxBytes)})'
                          : '${_seconds != null ? '${reelClock(_seconds!)} · ' : ''}${reelSize(_size!)} · ready to send '
                                '(up to ${reelMinutes(_maxMinutes)}, max ${reelSize(_maxBytes)})',
                      key: const ValueKey('rs-size'),
                      style: AppText.caption.copyWith(color: _tooBig || _tooLong ? AppColors.crisis : null),
                    ),
                    if (file != null && !_tooLong && !_tooBig && (credits?.pricing ?? false))
                      Text(
                        _seconds == null
                            ? 'About ${creditsText(_needed)} a minute to edit'
                            : 'Uses ${creditsText(_needed)} to edit · you have ${credits!.credits}',
                        key: const ValueKey('rs-needed'),
                        style: AppText.caption,
                      ),
                    if ((_seconds ?? 0) > reelShortsMinutes * 60 + 0.5 && !_tooLong)
                      const Text(
                        'Instagram Reels and YouTube Shorts allow up to 3 minutes. Longer videos suit YouTube.',
                        key: ValueKey('rs-shorts-note'),
                        style: AppText.caption,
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
        // Owner, 25 Dec 2026: asked every time before editing: the format, the look and the caption style.
        const _Step(null, 'Format'),
        Row(
          children: [
            for (final f in _formats) ...[
              Expanded(
                child: _FormatTile(
                  key: ValueKey('rs-format-${f.$1}'),
                  kind: f.$1,
                  title: f.$2,
                  text: f.$3,
                  selected: _format == f.$1,
                  onTap: _busy ? null : () => setState(() => _setFormat(f.$1)),
                ),
              ),
              if (f != _formats.last) const SizedBox(width: 8),
            ],
          ],
        ),
        const _Step(null, 'Look'),
        Text(
          _format == 'stage'
              ? 'Real frames from a finished reel in each look. Swipe to see all 11.'
              : 'Three real moments from a finished reel in each look. Swipe to see all 11.',
          style: AppText.caption,
        ),
        const SizedBox(height: 6),
        SizedBox(
          height: 250,
          child: ListView.separated(
            key: const ValueKey('rs-vibes'),
            scrollDirection: Axis.horizontal,
            itemCount: reelVibes.length,
            separatorBuilder: (_, _) => const SizedBox(width: 10),
            itemBuilder: (_, i) => _VibeCard(
              vibe: reelVibes[i],
              format: _format,
              selected: _o.preset == reelVibes[i].key,
              onTap: _busy ? null : () => setState(() => _o = _o.copyWith(preset: reelVibes[i].key)),
            ),
          ),
        ),
        const _Step(null, 'Caption style'),
        GridView.count(
          crossAxisCount: 3,
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          mainAxisSpacing: 8,
          crossAxisSpacing: 8,
          childAspectRatio: 1.0,
          children: [
            for (final e in reelCaptionStyles.entries)
              _CaptionTile(
                key: ValueKey('rs-cap-${e.key}'),
                style: e.key,
                label: e.value,
                selected: _o.captionStyle == e.key,
                note: e.key == 'clean' ? 'Suggested for English' : null,
                onTap: _busy
                    ? null
                    : () =>
                          setState(() => _o = _o.copyWith(captionStyle: () => _o.captionStyle == e.key ? null : e.key)),
              ),
          ],
        ),
        Padding(
          padding: const EdgeInsets.only(top: 4),
          child: Text(
            _o.captionStyle == null ? "Not chosen: the vibe's own caption style." : 'Tap again to use the vibe\'s own.',
            style: AppText.caption,
          ),
        ),
        // Owner, 26 Dec 2026: Caption position, its own option after Caption style.
        const _Step(null, 'Caption position'),
        Wrap(
          spacing: 8,
          children: [
            for (final c in const [('auto', 'Auto'), ('top', 'Top'), ('middle', 'Middle'), ('bottom', 'Bottom')])
              ChoiceChip(
                key: ValueKey('rs-place-${c.$1}'),
                label: Text(c.$2),
                selected: _o.captionPlace == c.$1,
                onSelected: _busy ? null : (_) => setState(() => _o = _o.copyWith(captionPlace: c.$1)),
              ),
          ],
        ),
        Text(switch (_o.captionPlace) {
          'top' => 'Captions at the top, under Instagram\'s bar.',
          'middle' => 'Captions in the middle of the video.',
          'bottom' => 'Captions low, just above Instagram\'s name and description.',
          _ => 'Auto: low in the video, away from your face. (The Stage look keeps its own place.)',
        }, style: AppText.caption),
        // Owner, 25 Dec 2026: captions for every word, or only the important ones (the topic, "success").
        const SizedBox(height: 10),
        const Text('Which words appear as captions?', style: AppText.label),
        const SizedBox(height: 6),
        Wrap(
          spacing: 8,
          children: [
            for (final c in const [('all', 'Full sentences'), ('key', 'Keywords only')])
              if (c.$1 == 'all' || _o.language == null || coreLanguages.contains(_o.language))
                ChoiceChip(
                  key: ValueKey('rs-words-${c.$1}'),
                  label: Text(c.$2),
                  selected: _o.captionWords == c.$1,
                  onSelected: _busy ? null : (_) => setState(() => _o = _o.copyWith(captionWords: c.$1)),
                ),
          ],
        ),
        Text(
          _o.captionWords == 'key'
              ? 'Only the keywords show, big: the topic word (for example "gaslighting") and the main word of each point.'
              : 'Everything you say shows as captions, sentence by sentence.',
          style: AppText.caption,
        ),
        if (widget.script != null && !_long) ...[
          const SizedBox(height: 12),
          OutlinedButton.icon(
            key: const ValueKey('rs-list-script'),
            icon: const Icon(Icons.auto_fix_high_rounded, size: 18),
            onPressed: _busy ? null : _planFromScript,
            label: const Text('Use the edit plan from my script (optional)'),
          ),
          const Text(
            'Adds the on-screen words and cards your script planned, by plain code. Open Advanced below to see it.',
            style: AppText.caption,
          ),
        ],
        const SizedBox(height: 12),
        // Everything else waits here, one tap away.
        _Fold(
          key: const ValueKey('rs-more'),
          title: 'More options',
          subtitle: 'Language, music, effects, your handle and more. The editor chooses well for you.',
          children: [
            const _Step(null, 'Captions'),
            const Text('Language', style: AppText.label),
            const SizedBox(height: 6),
            Row(
              children: [
                for (final e in reelLanguages.entries) ...[
                  Expanded(
                    child: _Tile(
                      key: ValueKey('rs-lang-${e.key}'),
                      selected: _o.language == e.key,
                      title: e.value,
                      sample: reelLanguageSamples[e.key]!,
                      onTap: _busy
                          ? null
                          : () => setState(() => _o = _o.copyWith(language: () => _o.language == e.key ? null : e.key)),
                    ),
                  ),
                  if (e.key != 'en') const SizedBox(width: 8),
                ],
              ],
            ),
            const SizedBox(height: 8),
            // Owner, 25 Dec 2026: the other 13 script languages.
            KeyedSubtree(
              key: ValueKey('rs-lang-other-${_o.language}'), // shows "None" again when a tile above is tapped
              child: DropdownButtonFormField<String?>(
                key: const ValueKey('rs-lang-other'),
                initialValue: reelLanguages.containsKey(_o.language) ? null : _o.language,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Another language'),
                items: [
                  const DropdownMenuItem<String?>(value: null, child: Text('None')),
                  for (final l in scriptLanguages)
                    if (!coreLanguages.contains(l.id))
                      DropdownMenuItem<String?>(
                        value: l.id,
                        key: ValueKey('rs-lang-${l.id}'),
                        child: Text(languageLabel(l.id)),
                      ),
                ],
                onChanged: _busy
                    ? null
                    : (v) => setState(() {
                        _o = _o.copyWith(language: () => v, captionWords: v == null ? null : 'all');
                      }),
              ),
            ),
            Padding(
              padding: const EdgeInsets.only(top: 4, bottom: 10),
              child: Text(
                _o.language == null ? "Not chosen: we'll detect the language." : 'Tap again to let us detect it.',
                style: AppText.caption,
              ),
            ),
            const _Step(null, 'Shape and where you appear'),
            _chips('rs-shape', reelShapes, _o.shape, (v) => _o = _o.copyWith(shape: v)),
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(reelShapeUse[_o.shape] ?? '', key: const ValueKey('rs-shape-use'), style: AppText.caption),
            ),
            if (_o.shape == '9:16' || _o.shape == '4:5' || _o.shape == 'original') ...[
              const SizedBox(height: 8),
              _chips('rs-layout', reelLayouts, _o.layout, (v) => _o = _o.copyWith(layout: v)),
            ],
            if (_o.shape != 'original' && _o.layout != 'stage') ...[
              const SizedBox(height: 8),
              _chips('rs-framing', reelFramings, _o.framing, (v) => _o = _o.copyWith(framing: v)),
            ],
            const _Step(null, 'Effects and music'),
            _chips(
              'rs-mode',
              {'edited': 'Trim pauses and retakes', 'full': 'Keep every second'},
              _o.mode,
              (v) => _o = _o.copyWith(mode: v),
            ),
            const SizedBox(height: 8),
            _chips('rs-intensity', reelIntensities, _o.intensity, (v) => _o = _o.copyWith(intensity: v)),
            const SizedBox(height: 8),
            _chips(
              'rs-music',
              reelMusic,
              reelMusic.containsKey(_o.music) ? _o.music : '',
              (v) => _o = _o.copyWith(music: v),
            ),
            DropdownButtonFormField<String>(
              key: const ValueKey('rs-track'),
              initialValue: reelTracks.containsKey(_o.music) ? _o.music : null,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Or choose a track (optional)'),
              items: [
                for (final e in reelTracks.entries)
                  DropdownMenuItem(
                    value: e.key,
                    child: Text(e.value, overflow: TextOverflow.ellipsis),
                  ),
              ],
              onChanged: _busy ? null : (v) => setState(() => _o = _o.copyWith(music: v ?? 'auto')),
            ),
            if (_o.music != 'off') ...[
              const SizedBox(height: 6),
              Text('Music volume', style: AppText.caption),
              _chips('rs-music-level', reelMusicLevels, _o.musicLevel, (v) => _o = _o.copyWith(musicLevel: v)),
            ],
            const _Step(null, 'Instagram handle and end card'),
            TextField(
              key: const ValueKey('rs-handle'),
              decoration: const InputDecoration(labelText: 'Instagram handle (optional)', prefixText: '@'),
              onChanged: (v) => _o = _o.copyWith(handle: v),
            ),
            const SizedBox(height: 8),
            _chips('rs-endcard', reelEndCards, _o.endCard, (v) => _o = _o.copyWith(endCard: v)),
            const _Step(null, 'Extras'),
            SwitchListTile(
              key: const ValueKey('rs-voice'),
              contentPadding: EdgeInsets.zero,
              title: const Text('Studio voice'),
              subtitle: const Text('Cleans background noise and polishes your voice', style: AppText.caption),
              value: _o.studioVoice,
              onChanged: _busy ? null : (v) => setState(() => _o = _o.copyWith(studioVoice: v)),
            ),
            SwitchListTile(
              key: const ValueKey('rs-check-words'),
              contentPadding: EdgeInsets.zero,
              title: const Text('Check my spoken words'),
              subtitle: const Text(
                'The Ethics Guard reads what you said and notes claims like "cure" or "guaranteed". '
                'Your reel is still made; you decide.',
                style: AppText.caption,
              ),
              value: _o.checkWords,
              onChanged: _busy ? null : (v) => setState(() => _o = _o.copyWith(checkWords: v)),
            ),
            SwitchListTile(
              key: const ValueKey('rs-colours'),
              contentPadding: EdgeInsets.zero,
              title: const Text('Custom colours'),
              subtitle: const Text("Use my Brand Kit colours instead of the vibe's", style: AppText.caption),
              value: _o.customColours,
              onChanged: _busy ? null : (v) => setState(() => _o = _o.copyWith(customColours: v)),
            ),
            TextField(
              key: const ValueKey('rs-spellings'),
              decoration: const InputDecoration(
                labelText: 'Names and words to spell right',
                hintText: 'e.g. Meera, CBT, journaling',
              ),
              onChanged: (v) => _o = _o.copyWith(spellings: reelSpellings(v)),
            ),
            const SizedBox(height: 10),
            TextField(
              key: const ValueKey('rs-notes'),
              maxLength: 500,
              minLines: 2,
              maxLines: 4,
              decoration: const InputDecoration(
                labelText: 'Notes for the editor (optional)',
                hintText: 'e.g. Show a pen when I talk about writing',
              ),
              onChanged: (v) => _o = _o.copyWith(notes: v),
            ),
            const SizedBox(height: 6),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Let me check the words before editing'),
              value: _o.review,
              onChanged: (v) => setState(() => _o = _o.copyWith(review: v)),
            ),
            _Fold(
              key: const ValueKey('rs-advanced'),
              title: 'Advanced: your own edit list',
              open: _long,
              children: [
                Text('Your edit list (optional)', style: AppText.label),
                const SizedBox(height: 4),
                const Text(
                  'One line per moment: spoken words | TEXT, FACE, STOCK, IMAGE, DRAW or CHAT | what appears | search words '
                  '| backup | seconds. The editor follows it exactly, with no AI.',
                  style: AppText.caption,
                ),
                Wrap(
                  children: [
                    TextButton.icon(
                      key: const ValueKey('rs-list-paste'),
                      icon: const Icon(Icons.content_paste_rounded, size: 18),
                      onPressed: _busy ? null : _pasteList,
                      label: const Text('Paste'),
                    ),
                    TextButton.icon(
                      key: const ValueKey('rs-list-file'),
                      icon: const Icon(Icons.upload_file_rounded, size: 18),
                      onPressed: _busy ? null : _loadList,
                      label: const Text('Load .txt file'),
                    ),
                    if (_long)
                      TextButton(
                        key: const ValueKey('rs-list-clear'),
                        onPressed: _busy ? null : () => _setList(''),
                        child: const Text('Clear'),
                      ),
                  ],
                ),
                TextField(
                  key: const ValueKey('rs-edit-list'),
                  controller: _editList,
                  minLines: 2,
                  maxLines: 6,
                  maxLength: reelEditListMaxChars,
                  style: AppText.caption,
                  decoration: InputDecoration(
                    hintText:
                        'Main psychologist hoon|TEXT|Small name strip, lower left: your name, Psychologist|None|None|4',
                    helperText: _long ? '${reelEditListRows(_o.editList)} lines read' : null,
                  ),
                  onChanged: (v) => setState(() => _o = _o.copyWith(editList: v)),
                ),
              ],
            ),
          ],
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
                ? 'Video uploaded ✓ Starting the edit…'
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
          onPressed: _busy || file == null || !_noClient || _tooBig || _tooLong || _format == null ? null : _make,
          label: Text(
            credits != null && credits.pricing && file != null
                ? 'Make my reel · ${creditsText(_needed)}'
                : 'Make my reel',
          ),
        ),
        if (file != null && _format == null)
          const Padding(
            padding: EdgeInsets.only(top: 6),
            child: Text('Choose a format above first.', key: ValueKey('rs-need-format'), style: AppText.caption),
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

  Widget _chips(String key, Map<String, String> options, String value, void Function(String) set) => Wrap(
    key: ValueKey(key),
    spacing: 8,
    runSpacing: 4,
    children: [
      for (final e in options.entries)
        ChoiceChip(
          key: ValueKey('$key-${e.key}'),
          label: Text(e.value),
          selected: value == e.key,
          onSelected: _busy ? null : (_) => setState(() => set(e.key)),
        ),
    ],
  );
}

/// A closed group of choices (More options, Advanced). Stays open once opened.
class _Fold extends StatelessWidget {
  const _Fold({super.key, required this.title, this.subtitle, this.open = false, required this.children});

  final String title;
  final String? subtitle;
  final bool open;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Material(
    type: MaterialType.transparency,
    child: ExpansionTile(
      tilePadding: EdgeInsets.zero,
      initiallyExpanded: open,
      maintainState: true,
      title: Text(title, style: AppText.label),
      subtitle: subtitle == null ? null : Text(subtitle!, style: AppText.caption),
      expandedCrossAxisAlignment: CrossAxisAlignment.start,
      childrenPadding: const EdgeInsets.only(bottom: 8),
      children: children,
    ),
  );
}

class _Step extends StatelessWidget {
  const _Step(this.n, this.title);

  final int? n;
  final String title;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 22, bottom: 10),
    child: Row(
      children: [
        if (n != null) ...[
          CircleAvatar(
            radius: 13,
            backgroundColor: AppColors.deepPurple,
            child: Text(
              '$n',
              style: AppText.small.copyWith(color: Colors.white, fontWeight: FontWeight.w800),
            ),
          ),
          const SizedBox(width: 10),
        ],
        Expanded(child: Text(title, style: AppText.sectionTitle)),
      ],
    ),
  );
}

class _VibeCard extends StatelessWidget {
  const _VibeCard({required this.vibe, required this.format, required this.selected, required this.onTap});

  final ReelVibe vibe;
  final String? format;
  final bool selected;
  final VoidCallback? onTap;

  static const _h = 196.0;

  Widget _pic(String path, double w) => Image.asset(
    path,
    width: w,
    height: _h,
    fit: BoxFit.cover,
    errorBuilder: (_, _, _) => Container(width: w, height: _h, color: AppColors.surface),
  );

  @override
  Widget build(BuildContext context) {
    final pics = vibe.pictures(format);
    // Full screen shows three real moments of the reel (opening question, a caption, an icon scene); half and
    // half shows one, since its coloured panel already tells the looks apart.
    final w = pics.length == 1 ? 110.0 : 110.0 * pics.length + 2.0 * (pics.length - 1);
    return InkWell(
      key: ValueKey('rs-vibe-${vibe.key}'),
      onTap: onTap,
      borderRadius: BorderRadius.circular(14),
      child: SizedBox(
        width: w + 6,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Stack(
              children: [
                Container(
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: selected ? AppColors.deepPurple : Colors.transparent, width: 3),
                  ),
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(11),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        for (var k = 0; k < pics.length; k++) ...[
                          if (k > 0) const SizedBox(width: 2),
                          _pic(pics[k], 110),
                        ],
                      ],
                    ),
                  ),
                ),
                if (vibe.suggested)
                  Positioned(
                    left: 8,
                    top: 8,
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                      decoration: BoxDecoration(color: AppColors.deepPurple, borderRadius: BorderRadius.circular(8)),
                      child: Text('Suggested', style: AppText.caption.copyWith(color: Colors.white)),
                    ),
                  ),
                if (selected)
                  const Positioned(
                    right: 8,
                    top: 8,
                    child: CircleAvatar(
                      radius: 11,
                      backgroundColor: AppColors.deepPurple,
                      child: Icon(Icons.check, size: 15, color: Colors.white),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 4),
            Text(vibe.label, style: AppText.label, maxLines: 1, overflow: TextOverflow.ellipsis),
            Text(vibe.blurb, style: AppText.caption, maxLines: 1, overflow: TextOverflow.ellipsis),
          ],
        ),
      ),
    );
  }
}

class _Tile extends StatelessWidget {
  const _Tile({super.key, required this.selected, required this.title, required this.sample, required this.onTap});

  final bool selected;
  final String title;
  final String sample;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => InkWell(
    onTap: onTap,
    borderRadius: BorderRadius.circular(12),
    child: Container(
      padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 8),
      decoration: BoxDecoration(
        color: selected ? AppColors.deepPurple.withValues(alpha: 0.08) : null,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: selected ? AppColors.deepPurple : AppColors.muted.withValues(alpha: 0.3), width: 2),
      ),
      child: Column(
        children: [
          Text(title, style: AppText.label),
          const SizedBox(height: 2),
          Text(sample, style: AppText.caption, maxLines: 1, overflow: TextOverflow.ellipsis),
        ],
      ),
    ),
  );
}

/// A format choice with a real frame of a reel in that format.
class _FormatTile extends StatelessWidget {
  const _FormatTile({
    super.key,
    required this.kind,
    required this.title,
    required this.text,
    required this.selected,
    required this.onTap,
  });

  final String kind;
  final String title;
  final String text;
  final bool selected;
  final VoidCallback? onTap;

  Widget _phone() => Container(
    width: 60,
    height: 106,
    clipBehavior: Clip.antiAlias,
    decoration: BoxDecoration(color: AppColors.ink, borderRadius: BorderRadius.circular(8)),
    alignment: Alignment.center,
    // A real frame of a finished reel in this format (make_style_previews.py). "As recorded" keeps a wide video
    // wide, so it sits in the middle of the phone.
    child: Image.asset(
      'assets/reel_previews/format_$kind.jpg',
      width: 60,
      height: kind == 'original' ? null : 106,
      fit: kind == 'original' ? BoxFit.fitWidth : BoxFit.cover,
      errorBuilder: (_, _, _) => const SizedBox.shrink(),
    ),
  );

  @override
  Widget build(BuildContext context) => InkWell(
    onTap: onTap,
    borderRadius: BorderRadius.circular(12),
    child: Container(
      padding: const EdgeInsets.all(8),
      decoration: BoxDecoration(
        color: selected ? AppColors.deepPurple.withValues(alpha: 0.08) : null,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: selected ? AppColors.deepPurple : AppColors.muted.withValues(alpha: 0.3), width: 2),
      ),
      child: Column(
        children: [
          _phone(),
          const SizedBox(height: 6),
          Text(title, style: AppText.label, textAlign: TextAlign.center),
          Text(text, style: AppText.caption, textAlign: TextAlign.center, maxLines: 3),
        ],
      ),
    ),
  );
}

/// A caption style tile: a real frame of that style in a finished reel.
class _CaptionTile extends StatelessWidget {
  const _CaptionTile({
    super.key,
    required this.style,
    required this.label,
    required this.selected,
    required this.onTap,
    this.note,
  });

  final String style;
  final String label;
  final bool selected;
  final String? note;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => InkWell(
    onTap: onTap,
    borderRadius: BorderRadius.circular(12),
    child: Container(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(12),
        // The tiles are dark, so the chosen one gets a bright pink frame and a tick (purple did not show).
        border: Border.all(color: selected ? AppColors.brandPink : Colors.transparent, width: 3),
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(9),
        child: Stack(
          children: [
            Container(
              color: const Color(0xFF2E2A3F),
              child: Column(
                children: [
                  // A real frame of the caption in a finished reel (make_style_previews.py).
                  Expanded(
                    child: Image.asset(
                      'assets/reel_previews/caption_$style.jpg',
                      width: double.infinity,
                      fit: BoxFit.cover,
                      errorBuilder: (_, _, _) => const SizedBox.shrink(),
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    selected ? '$label · Selected' : label,
                    style: AppText.caption.copyWith(color: Colors.white, fontWeight: FontWeight.w700),
                  ),
                  if (note != null)
                    Text(note!, style: AppText.caption.copyWith(color: Colors.white70, fontSize: 9), maxLines: 1),
                  const SizedBox(height: 3),
                ],
              ),
            ),
            if (selected)
              const Positioned(
                right: 6,
                top: 6,
                child: CircleAvatar(
                  key: ValueKey('rs-caption-picked'),
                  radius: 11,
                  backgroundColor: AppColors.brandPink,
                  child: Icon(Icons.check, size: 15, color: Colors.white),
                ),
              ),
          ],
        ),
      ),
    ),
  );
}

class _CreditsBox extends StatelessWidget {
  const _CreditsBox({required this.credits, required this.onBuy});

  final ReelCredits credits;
  final Future<bool> Function(GrowthPackOffer offer, int times) onBuy;

  @override
  Widget build(BuildContext context) {
    final topUp = credits.offers.where((o) => o.topUp).firstOrNull;
    final packs = credits.offers.where((o) => !o.topUp);
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (credits.daily) ...[
            Text(
              'Free credits today: ${credits.dailyLeft} of ${credits.dailyTotal} left',
              key: const ValueKey('rs-daily'),
              style: AppText.label,
            ),
            const SizedBox(height: 4),
          ],
          Text('Credits you can use now: ${credits.credits}', key: const ValueKey('rs-credits'), style: AppText.label),
          const SizedBox(height: 4),
          Text(
            'An AI edit uses ${creditsText(credits.perMinute)} a minute of your video (a 2:40 video = '
            '${creditsText(credits.needed(160))}). A failed edit gives every credit back.'
            '${credits.offer == null ? '' : ' Bought credits last ${credits.offer!.validity}.'}',
            style: AppText.caption,
          ),
          if (topUp != null) ...[const SizedBox(height: 8), ReelBuyRow(offer: topUp, onBuy: (n) => onBuy(topUp, n))],
          for (final o in packs) ...[
            const SizedBox(height: 6),
            OutlinedButton(
              key: ValueKey('rs-buy-${o.plan}-${o.quantity}'),
              onPressed: () => onBuy(o, 1),
              child: Text(offerLabel(o)),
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
    // Owner, 1 Jan 2027: the editor's real steps as a journey, with concept cards while it works.
    final current = job.steps.indexOf(job.stepLabel ?? '');
    const icons = [
      Icons.search_rounded,
      Icons.subtitles_rounded,
      Icons.content_cut_rounded,
      Icons.movie_creation_rounded,
      Icons.verified_rounded,
    ];
    final stops = [
      const WaitStop('Video uploaded', Icons.cloud_done_rounded), // the job exists only after the upload
      for (var i = 0; i < job.steps.length; i++) WaitStop(job.steps[i], i < icons.length ? icons[i] : Icons.circle),
    ];
    return ListView(
      key: const ValueKey('rs-progress'),
      padding: const EdgeInsets.all(24),
      children: [
        const Text('Your reel is in the edit room', style: AppText.sectionTitle),
        const SizedBox(height: 16),
        WaitPanel(
          title: 'YOUR VIDEO\'S JOURNEY',
          stops: stops,
          current: current < 0 ? 1 : current + 1,
          timeNote: 'You can leave this screen; editing continues on our side',
          onUseTopic: (name) => context.push('/growth/own-topic', extra: name),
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
  List<ReelLine>? _lines;
  final Map<String, String> _fixes = {};
  String? _editing;
  final _ctl = TextEditingController();
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    ref.read(reelStudioRepositoryProvider).transcript(widget.job.id).then((l) {
      if (mounted) setState(() => _lines = l);
    }, onError: (_) => mounted ? setState(() => _lines = const []) : null);
  }

  @override
  void dispose() {
    _ctl.dispose();
    super.dispose();
  }

  void _open(ReelLine l) {
    _keep();
    setState(() {
      _editing = l.span;
      _ctl.text = _fixes[l.span] ?? l.text;
    });
  }

  /// Keeps the sentence being edited (if it changed).
  void _keep() {
    final span = _editing;
    if (span == null) return;
    final line = _lines!.firstWhere((l) => l.span == span);
    final v = _ctl.text.trim();
    setState(() {
      if (v.isNotEmpty && v != line.text) {
        _fixes[span] = v;
      } else {
        _fixes.remove(span);
      }
      _editing = null;
    });
  }

  Future<void> _send() async {
    _keep();
    setState(() => _busy = true);
    try {
      widget.onSent(await ref.read(reelStudioRepositoryProvider).fixTranscript(widget.job.id, _fixes));
    } on Object {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final lines = _lines;
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        const Text('Quick spelling check', style: AppText.sectionTitle),
        const SizedBox(height: 6),
        const Text(
          'This is what we heard, sentence by sentence. Tap a sentence to correct it (names and words like "pen" '
          'especially). Captions and graphics use these words. If you do nothing, editing continues by itself '
          'in 10 minutes.',
          style: AppText.smallMuted,
        ),
        const SizedBox(height: 14),
        if (lines == null)
          const Center(child: CircularProgressIndicator())
        else if (lines.isEmpty)
          // Owner, 25 Dec 2026: a reel was made with no captions when no words were heard. Say so plainly.
          const AppCard(
            key: ValueKey('rs-no-words'),
            child: Text(
              "We didn't hear any words in this video, so it would have no captions. Go back and check the sound, "
              'or choose your caption language under More options, then try again.',
            ),
          )
        else
          for (final l in lines)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: AppCard(
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SizedBox(
                      width: 44,
                      child: Text(reelClock(l.start), style: AppText.caption.copyWith(fontWeight: FontWeight.w700)),
                    ),
                    Expanded(
                      child: _editing == l.span
                          ? TextField(
                              key: ValueKey('rs-line-edit-${l.span}'),
                              controller: _ctl,
                              autofocus: true,
                              minLines: 1,
                              maxLines: 4,
                              maxLength: 400,
                              onSubmitted: (_) => _keep(),
                            )
                          : InkWell(
                              key: ValueKey('rs-line-${l.span}'),
                              onTap: _busy ? null : () => _open(l),
                              child: Text(
                                _fixes[l.span] ?? l.text,
                                style: AppText.body.copyWith(
                                  color: _fixes.containsKey(l.span) ? AppColors.deepPurple : null,
                                ),
                              ),
                            ),
                    ),
                    IconButton(
                      tooltip: _editing == l.span ? 'Keep' : 'Edit',
                      icon: Icon(_editing == l.span ? Icons.check_rounded : Icons.edit_outlined, size: 20),
                      onPressed: _busy ? null : () => _editing == l.span ? _keep() : _open(l),
                    ),
                  ],
                ),
              ),
            ),
        const SizedBox(height: 12),
        FilledButton(
          key: const ValueKey('rs-words-ok'),
          onPressed: _busy || lines == null || lines.isEmpty ? null : _send,
          child: Text(
            _fixes.isEmpty && _editing == null ? 'All correct, go ahead' : 'Save my corrections and go ahead',
          ),
        ),
      ],
    );
  }
}

class _Result extends StatefulWidget {
  const _Result({
    required this.job,
    required this.onDone,
    required this.refresh,
    required this.onJob,
    required this.pollEvery,
    this.script,
  });

  final ReelJob job;
  final GrowthScript? script;
  final Future<void> Function() onDone;

  /// A newer copy of the job (after a new cover).
  final void Function(ReelJob job) onJob;
  final Duration pollEvery;

  /// The job again, with fresh download links (they last 30 minutes).
  final Future<ReelJob> Function() refresh;

  @override
  State<_Result> createState() => _ResultState();
}

class _ResultState extends State<_Result> {
  VideoPlayerController? _player;
  String? _saving;
  bool _playerFailed = false;

  @override
  void initState() {
    super.initState();
    final url = widget.job.downloads['reel_720'] ?? widget.job.downloads['reel_1080'];
    if (url != null) {
      final p = VideoPlayerController.networkUrl(Uri.parse(url));
      _player = p;
      p.addListener(_tick);
      p.initialize().then(
        (_) => mounted ? setState(() {}) : null,
        onError: (_) => mounted ? setState(() => _playerFailed = true) : null,
      );
    }
  }

  void _tick() {
    if (mounted) setState(() {});
  }

  Future<String?> _fresh(String key) async {
    try {
      return (await widget.refresh()).downloads[key];
    } on Object {
      return widget.job.downloads[key];
    }
  }

  Widget _preview(VideoPlayerController p) {
    final playing = p.value.isPlaying;
    return Column(
      children: [
        Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxHeight: 460),
            child: AspectRatio(
              aspectRatio: p.value.aspectRatio,
              child: Stack(
                alignment: Alignment.center,
                children: [
                  VideoPlayer(p),
                  Positioned.fill(
                    child: Material(
                      color: Colors.transparent,
                      child: InkWell(
                        key: const ValueKey('rs-play'),
                        onTap: () => playing ? p.pause() : p.play(),
                        child: AnimatedOpacity(
                          opacity: playing ? 0 : 1,
                          duration: const Duration(milliseconds: 200),
                          child: const Center(
                            child: CircleAvatar(
                              radius: 34,
                              backgroundColor: Colors.black54,
                              child: Icon(Icons.play_arrow_rounded, size: 46, color: Colors.white),
                            ),
                          ),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
        Row(
          children: [
            IconButton(
              key: const ValueKey('rs-play-pause'),
              icon: Icon(playing ? Icons.pause_rounded : Icons.play_arrow_rounded),
              onPressed: () => playing ? p.pause() : p.play(),
            ),
            Expanded(child: VideoProgressIndicator(p, allowScrubbing: true)),
            const SizedBox(width: 8),
            Text(
              '${reelClock(p.value.position.inMilliseconds / 1000)} / ${reelClock(p.value.duration.inMilliseconds / 1000)}',
              style: AppText.caption,
            ),
            IconButton(
              icon: const Icon(Icons.replay_rounded),
              onPressed: () => p
                ..seekTo(Duration.zero)
                ..play(),
            ),
          ],
        ),
      ],
    );
  }

  @override
  void dispose() {
    _player?.removeListener(_tick);
    _player?.dispose();
    super.dispose();
  }

  Future<void> _save(String key, String name) async {
    final url = await _fresh(key);
    if (url == null) return;
    if (kIsWeb) {
      await launchUrl(Uri.parse(url), webOnlyWindowName: '_blank');
      return;
    }
    if (!mounted) return;
    final message = await askShareMessage(context, initial: widget.job.postCaption, what: 'reel');
    if (message == null || !mounted) return;
    setState(() => _saving = key);
    try {
      final dir = await getTemporaryDirectory();
      final path = '${dir.path}/$name';
      await Dio().download(url, path);
      await SharePlus.instance.share(ShareParams(files: [XFile(path)], text: message));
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
          _preview(p)
        else if (p != null && !_playerFailed)
          const SizedBox(height: 200, child: Center(child: CircularProgressIndicator()))
        else
          AppCard(
            child: Column(
              children: [
                const Text("The preview can't play here.", style: AppText.label),
                TextButton.icon(
                  key: const ValueKey('rs-open'),
                  icon: const Icon(Icons.play_circle_outline_rounded),
                  onPressed: () async {
                    final url = await _fresh('reel_720') ?? await _fresh('reel_1080');
                    if (url != null) await launchUrl(Uri.parse(url), webOnlyWindowName: '_blank');
                  },
                  label: const Text('Watch it in a new window'),
                ),
              ],
            ),
          ),
        if (widget.job.cover != null)
          _CoverCard(job: widget.job, refresh: widget.refresh, onJob: widget.onJob, pollEvery: widget.pollEvery)
        else if (d['cover'] != null) ...[
          const SizedBox(height: 12),
          const Text('Cover photo', style: AppText.label),
          const SizedBox(height: 6),
          Align(
            alignment: Alignment.centerLeft,
            child: ClipRRect(
              borderRadius: BorderRadius.circular(10),
              child: Image.network(
                d['cover']!,
                key: const ValueKey('rs-cover'),
                height: 160,
                errorBuilder: (_, _, _) => const SizedBox.shrink(),
              ),
            ),
          ),
        ],
        for (final w in widget.job.warnings)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text('Tip: $w', style: AppText.caption),
          ),
        if (widget.job.editList case final el?)
          Container(
            key: const ValueKey('rs-list-report'),
            margin: const EdgeInsets.only(top: 12),
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(color: AppColors.lavender, borderRadius: BorderRadius.circular(12)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Your edit list: ${el.done} of ${el.rows} lines done', style: AppText.label),
                if (el.later.values.any((n) => n > 0))
                  Text(
                    'Coming in the next editor update: '
                    '${[for (final e in el.later.entries)
                      if (e.value > 0) '${e.value} ${_laterName(e.key)}'].join(', ')}.'
                    ' The video shows you there for now.',
                    style: AppText.caption,
                  ),
                if (el.notFound.isNotEmpty)
                  Text(
                    "Not found in what you said (line ${el.notFound.take(10).join(', ')}): check the spoken words.",
                    style: AppText.caption,
                  ),
                if (el.helplineRemoved > 0)
                  const Text(
                    'A helpline card showed only the numbers from our approved crisis list; the rest was left out.',
                    style: AppText.caption,
                  ),
              ],
            ),
          ),
        if (widget.job.wordCheck case final flags?)
          Container(
            key: const ValueKey('rs-word-check'),
            margin: const EdgeInsets.only(top: 12),
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: flags.isEmpty ? AppColors.lavender : AppColors.pinkTint,
              borderRadius: BorderRadius.circular(12),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  flags.isEmpty
                      ? 'Ethics Guard: nothing to note in your spoken words.'
                      : 'Ethics Guard: ${flags.length} note${flags.length == 1 ? '' : 's'} on your spoken words',
                  style: AppText.label,
                ),
                for (final f in flags) ...[
                  const SizedBox(height: 6),
                  Text('${f.phrase != null ? '"${f.phrase}": ' : ''}${f.message}', style: AppText.small),
                  Text(f.fix, style: AppText.caption),
                ],
                if (flags.isNotEmpty) ...[
                  const SizedBox(height: 6),
                  const Text(
                    'The reel is ready. You can post it as it is, or record again without these words.',
                    style: AppText.caption,
                  ),
                ],
              ],
            ),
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
            key: const ValueKey('rs-save-cover'),
            icon: const Icon(Icons.image_outlined),
            onPressed: _saving != null ? null : () => _save('cover', 'cover-instagram.jpg'),
            label: Text(d.containsKey('cover_youtube') ? 'Instagram cover (9:16)' : 'Cover photo'),
          ),
        if (d.containsKey('cover_youtube'))
          TextButton.icon(
            key: const ValueKey('rs-save-cover-yt'),
            icon: const Icon(Icons.smart_display_outlined),
            onPressed: _saving != null ? null : () => _save('cover_youtube', 'cover-youtube.jpg'),
            label: const Text('YouTube thumbnail (16:9)'),
          ),
        _PostKitCard(job: widget.job, script: widget.script, fresh: _fresh),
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

/// The cover: a designed cover by default (the best moment + the headline); the counsellor can pick any moment,
/// upload their own picture, change or clear the headline, and put the cover in the reel's first half second.
class _CoverCard extends ConsumerStatefulWidget {
  const _CoverCard({required this.job, required this.refresh, required this.onJob, required this.pollEvery});

  final ReelJob job;
  final Future<ReelJob> Function() refresh;
  final void Function(ReelJob job) onJob;
  final Duration pollEvery;

  @override
  ConsumerState<_CoverCard> createState() => _CoverCardState();
}

class _CoverCardState extends ConsumerState<_CoverCard> {
  late final TextEditingController _headline = TextEditingController(text: widget.job.cover?.headline ?? '');
  late int? _frame = widget.job.cover?.frame;
  late bool _first = widget.job.cover?.firstFrame ?? false;
  XFile? _picture;
  bool _noClient = false;
  bool _busy = false;
  String? _error;
  Timer? _poll;

  ReelCover get _cover => widget.job.cover ?? const ReelCover();

  static int _words(String t) => t.trim().isEmpty ? 0 : t.trim().split(RegExp(r'\s+')).length;

  @override
  void initState() {
    super.initState();
    if (_cover.pending) _watch();
  }

  @override
  void dispose() {
    _poll?.cancel();
    _headline.dispose();
    super.dispose();
  }

  void _watch() {
    _poll?.cancel();
    _poll = Timer.periodic(widget.pollEvery, (_) async {
      try {
        final j = await widget.refresh();
        if (!mounted) return;
        widget.onJob(j);
        if (!(j.cover?.pending ?? false)) _poll?.cancel();
      } on Object {
        // a missed poll is retried on the next tick
      }
    });
  }

  Future<void> _pickPicture() async {
    final f = await ImagePicker().pickImage(source: ImageSource.gallery, maxWidth: 2400, imageQuality: 92);
    if (f == null || !mounted) return;
    setState(() {
      _picture = f;
      _noClient = false;
      _error = null;
    });
  }

  Future<void> _make() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final j = await ref
          .read(reelStudioRepositoryProvider)
          .makeCover(
            widget.job.id,
            frame: _frame,
            picture: _picture,
            headline: _headline.text.trim(),
            firstFrame: _first,
          );
      if (!mounted) return;
      widget.onJob(j);
      setState(() => _picture = null);
      _watch();
    } on BillingRefused catch (e) {
      if (mounted) setState(() => _error = e.message);
    } on Conflict catch (e) {
      if (mounted) setState(() => _error = e.detail ?? "Couldn't make the cover. Please try again.");
    } on Object {
      if (mounted) setState(() => _error = "Couldn't make the cover. Check your connection and try again.");
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget _image(String? url, {required double height, required double ratio, Key? key}) => ClipRRect(
    borderRadius: BorderRadius.circular(10),
    child: SizedBox(
      height: height,
      width: height * ratio,
      child: url == null
          ? const ColoredBox(color: AppColors.lavender)
          : Image.network(
              url,
              key: key,
              fit: BoxFit.cover,
              errorBuilder: (_, _, _) => const ColoredBox(color: AppColors.lavender),
            ),
    ),
  );

  @override
  Widget build(BuildContext context) {
    final c = _cover;
    final d = widget.job.downloads;
    final pending = c.pending;
    final error = _error ?? c.error;
    final canMake = !_busy && !pending && (_picture == null || _noClient) && _words(_headline.text) <= 9;
    return Container(
      key: const ValueKey('rs-cover-card'),
      margin: const EdgeInsets.only(top: 12),
      child: AppCard(
        child: Material(
          type: MaterialType.transparency,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Cover', style: AppText.label),
              const SizedBox(height: 4),
              const Text(
                'Instagram keeps the headline inside the part your profile grid shows. YouTube gets its own 16:9 '
                'thumbnail.',
                style: AppText.caption,
              ),
              const SizedBox(height: 10),
              Wrap(
                spacing: 12,
                runSpacing: 8,
                crossAxisAlignment: WrapCrossAlignment.end,
                children: [
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      _image(d['cover'], height: 220, ratio: 9 / 16, key: ValueKey('rs-cover-v${c.version}')),
                      const SizedBox(height: 4),
                      const Text('Instagram', style: AppText.caption),
                    ],
                  ),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      _image(d['cover_youtube'], height: 112, ratio: 16 / 9, key: const ValueKey('rs-cover-yt')),
                      const SizedBox(height: 4),
                      const Text('YouTube thumbnail', style: AppText.caption),
                    ],
                  ),
                ],
              ),
              if (pending) ...[
                const SizedBox(height: 10),
                const LinearProgressIndicator(key: ValueKey('rs-cover-pending')),
                const SizedBox(height: 4),
                const Text('Making your cover… (about half a minute)', style: AppText.caption),
              ],
              const SizedBox(height: 14),
              TextField(
                key: const ValueKey('rs-cover-headline'),
                controller: _headline,
                maxLength: 60,
                enabled: !pending,
                onChanged: (_) => setState(() {}),
                decoration: InputDecoration(
                  labelText: 'Headline on the cover',
                  helperMaxLines: 3,
                  helperText: _words(_headline.text) > 9
                      ? 'Too long: ${_words(_headline.text)} words (9 at most; 4 or 5 read best).'
                      : '${_words(_headline.text)} words · 4 or 5 read best. Describe the situation, not the viewer '
                            '("3 signs of burnout", not "Are you burnt out?"). Empty: just the picture.',
                ),
              ),
              const SizedBox(height: 8),
              const Text('Picture: tap a moment from your reel', style: AppText.small),
              const SizedBox(height: 6),
              SizedBox(
                height: 104,
                child: ListView.separated(
                  key: const ValueKey('rs-moments'),
                  scrollDirection: Axis.horizontal,
                  itemCount: c.moments.length,
                  separatorBuilder: (_, _) => const SizedBox(width: 8),
                  itemBuilder: (_, i) {
                    final picked = _picture == null && _frame == i;
                    return InkWell(
                      key: ValueKey('rs-moment-$i'),
                      onTap: pending
                          ? null
                          : () => setState(() {
                              _frame = i;
                              _picture = null;
                            }),
                      child: Column(
                        children: [
                          Container(
                            decoration: BoxDecoration(
                              borderRadius: BorderRadius.circular(8),
                              border: Border.all(color: picked ? AppColors.brandPink : Colors.transparent, width: 3),
                            ),
                            child: _image(d['cand_${i.toString().padLeft(2, '0')}'], height: 74, ratio: 9 / 16),
                          ),
                          Text(
                            picked ? '✓ ${reelClock(c.moments[i])}' : reelClock(c.moments[i]),
                            style: AppText.caption.copyWith(fontWeight: picked ? FontWeight.w700 : null),
                          ),
                        ],
                      ),
                    );
                  },
                ),
              ),
              const SizedBox(height: 6),
              OutlinedButton.icon(
                key: const ValueKey('rs-cover-upload'),
                icon: const Icon(Icons.add_photo_alternate_outlined),
                onPressed: pending || _busy ? null : _pickPicture,
                label: Text(_picture == null ? 'Upload my own picture' : 'Chosen: ${_picture!.name}'),
              ),
              if (_picture != null)
                CheckboxListTile(
                  key: const ValueKey('rs-cover-no-client'),
                  contentPadding: EdgeInsets.zero,
                  value: _noClient,
                  onChanged: (v) => setState(() => _noClient = v ?? false),
                  title: const Text('No client appears in this picture', style: AppText.small),
                ),
              SwitchListTile(
                key: const ValueKey('rs-cover-first'),
                contentPadding: EdgeInsets.zero,
                value: _first,
                onChanged: pending ? null : (v) => setState(() => _first = v),
                title: const Text('Also show the cover at the start of the reel', style: AppText.small),
                subtitle: const Text(
                  'Half a second. Helps YouTube Shorts and apps that pick their own cover frame.',
                  style: AppText.caption,
                ),
              ),
              if (error != null)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Text(error, key: const ValueKey('rs-cover-error'), style: AppText.small),
                ),
              FilledButton.tonalIcon(
                key: const ValueKey('rs-cover-make'),
                icon: const Icon(Icons.auto_awesome_rounded),
                onPressed: canMake ? _make : null,
                label: Text(pending ? 'Making your cover…' : 'Make this cover'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// The Post kit: the approved script's words (or the editor's caption) ready to copy, and one button per platform
/// that saves the video and covers to the gallery, copies the text and opens the share menu.
class _PostKitCard extends ConsumerStatefulWidget {
  const _PostKitCard({required this.job, required this.script, required this.fresh});

  final ReelJob job;
  final GrowthScript? script;

  /// A fresh download link for an output (links last 30 minutes).
  final Future<String?> Function(String key) fresh;

  @override
  ConsumerState<_PostKitCard> createState() => _PostKitCardState();
}

class _PostKitCardState extends ConsumerState<_PostKitCard> {
  String? _busy;
  String? _note;

  PostKit get _kit => PostKit.of(widget.job, widget.script);

  Future<void> _copy(String text, String what) async {
    await Clipboard.setData(ClipboardData(text: text));
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$what copied')));
    }
  }

  List<String> _steps(String where, PostKit k, {required bool saved}) => [
    if (where == 'instagram') ...[
      saved
          ? 'Caption copied. The reel and both covers are in your gallery (album "YourCounselor").'
          : 'Caption copied. The reel and the cover are downloading.',
      saved
          ? '1. In the share menu, choose Instagram, then Reels.'
          : '1. Open Instagram and start a new Reel with the video.',
      '2. Long-press the caption box and tap Paste.',
      '3. Tap Edit cover, then Add from camera roll, and choose the cover.',
      if (k.pinnedComment.isNotEmpty) '4. After posting, add and pin this comment: "${k.pinnedComment}"',
      if (k.keyword.isNotEmpty && k.dmReply.isNotEmpty)
        'When someone comments ${k.keyword}, send them the keyword reply below in their DMs (add your guide link).',
    ] else ...[
      saved
          ? 'Description copied. The reel and the YouTube thumbnail are in your gallery.'
          : 'Description copied. The reel and the thumbnail are downloading.',
      saved ? '1. In the share menu, choose YouTube.' : '1. Open YouTube Studio and upload the video.',
      if (k.title.isNotEmpty) '2. Title: copy it with the button below.',
      '3. Paste the description.',
      k.vertical
          ? '4. Shorts use a moment from the video as the cover: turn on "Also show the cover at the start" above, so '
                'that moment is your cover.'
          : '4. In YouTube Studio, set the thumbnail to the YouTube cover.',
    ],
  ];

  Future<void> _post(String where) async {
    final k = _kit;
    final poster = ref.read(reelPosterProvider);
    final yt = where == 'youtube';
    final text = yt ? k.youtubeDescription : k.caption;
    final coverKey = yt ? 'cover_youtube' : 'cover';
    setState(() {
      _busy = where;
      _note = null;
    });
    try {
      if (text.isNotEmpty) await Clipboard.setData(ClipboardData(text: text));
      if (!poster.canSave) {
        for (final key in ['reel_1080', coverKey]) {
          final url = await widget.fresh(key);
          if (url != null) await launchUrl(Uri.parse(url), webOnlyWindowName: '_blank');
        }
        await launchUrl(
          Uri.parse(yt ? 'https://studio.youtube.com' : 'https://www.instagram.com'),
          webOnlyWindowName: '_blank',
        );
        if (mounted) setState(() => _note = _steps(where, k, saved: false).join('\n'));
        return;
      }
      final video = await widget.fresh('reel_1080');
      if (video == null) throw StateError('no video');
      final path = await poster.fetch(video, 'reel-1080p.mp4');
      await poster.save(path, video: true);
      for (final (key, name) in [('cover', 'cover-instagram.jpg'), ('cover_youtube', 'cover-youtube.jpg')]) {
        final url = await widget.fresh(key);
        if (url != null) await poster.save(await poster.fetch(url, name), video: false);
      }
      if (mounted) setState(() => _note = _steps(where, k, saved: true).join('\n'));
      final r = await poster.share(path, text: text);
      if (r == ShareOutcome.unavailable && mounted) {
        setState(
          () => _note =
              '${_note ?? ''}\nThe share menu did not open: open the app and pick the video from your '
              'gallery.',
        );
      }
    } on Object {
      if (mounted) {
        setState(
          () => _note =
              "Couldn't save the reel to your gallery. Check your connection and that the app may save "
              'photos, then try again.',
        );
      }
    } finally {
      if (mounted) setState(() => _busy = null);
    }
  }

  Widget _piece(String key, String label, String text, {String? hint}) => Padding(
    padding: const EdgeInsets.only(top: 10),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(child: Text(label, style: AppText.label)),
            TextButton.icon(
              key: ValueKey('rs-copy-$key'),
              icon: const Icon(Icons.copy_rounded, size: 18),
              onPressed: () => _copy(text, label),
              label: const Text('Copy'),
            ),
          ],
        ),
        SelectableText(text, style: AppText.small),
        if (hint != null) Text(hint, style: AppText.caption),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) {
    final k = _kit;
    final d = widget.job.downloads;
    return Container(
      key: const ValueKey('rs-post-kit'),
      margin: const EdgeInsets.only(top: 16),
      child: AppCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Post kit', style: AppText.sectionTitle),
            const SizedBox(height: 4),
            Text(
              k.fromScript
                  ? 'From your approved script.'
                  : 'Caption written from your own words. Record from a script to use its approved caption.',
              style: AppText.caption,
            ),
            if (k.caption.isNotEmpty) _piece('caption', 'Caption', k.caption),
            if (k.pinnedComment.isNotEmpty) _piece('pinned', 'Pinned comment', k.pinnedComment),
            if (k.dmReply.isNotEmpty)
              _piece(
                'dm',
                k.keyword.isNotEmpty ? 'Reply to people who comment ${k.keyword}' : 'Keyword reply',
                k.dmReply,
                hint: 'Send it in their DMs. Replace {GUIDE_LINK} and {BOOKING_LINK} with your links.',
              ),
            if (k.title.isNotEmpty) _piece('title', 'YouTube title', k.title),
            const SizedBox(height: 14),
            if (d.containsKey('reel_1080')) ...[
              FilledButton.icon(
                key: const ValueKey('rs-post-ig'),
                icon: const Icon(Icons.send_rounded),
                onPressed: _busy != null ? null : () => _post('instagram'),
                label: Text(_busy == 'instagram' ? 'Getting it ready…' : 'Post to Instagram'),
              ),
              const SizedBox(height: 6),
              OutlinedButton.icon(
                key: const ValueKey('rs-post-yt'),
                icon: const Icon(Icons.smart_display_outlined),
                onPressed: _busy != null ? null : () => _post('youtube'),
                label: Text(_busy == 'youtube' ? 'Getting it ready…' : 'Post to YouTube'),
              ),
            ],
            if (_note != null)
              Container(
                key: const ValueKey('rs-post-steps'),
                margin: const EdgeInsets.only(top: 10),
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(color: AppColors.lavender, borderRadius: BorderRadius.circular(12)),
                child: Text(_note!, style: AppText.small),
              ),
          ],
        ),
      ),
    );
  }
}

String _laterName(String kind) => switch (kind) {
  'chart' => 'charts',
  'stock' => 'stock clips',
  'image' => 'pictures',
  'draw' => 'drawings',
  _ => kind,
};

/// A video file's length in seconds, read on the phone before upload (null when it can't be read: the web, or a
/// format the player doesn't know; the server still checks). Tests replace it.
final videoSecondsProvider = Provider<Future<double?> Function(String path)>(
  (ref) => (path) async {
    if (kIsWeb || path.isEmpty) return null;
    final c = VideoPlayerController.file(File(path));
    try {
      await c.initialize().timeout(const Duration(seconds: 8));
      final ms = c.value.duration.inMilliseconds;
      return ms > 0 ? ms / 1000 : null;
    } catch (_) {
      return null;
    } finally {
      await c.dispose();
    }
  },
);
