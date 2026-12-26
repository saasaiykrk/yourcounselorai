// AI Reel Studio: the app side of /v1/reels (server: video/reel/api.py). The video goes straight from the phone
// to private storage with a short-lived upload link; the server edits it and deletes it within 24 hours (or when
// the counsellor taps Done). Nothing here keeps a copy on our side.
import 'package:image_picker/image_picker.dart' show XFile;
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart' show kIsWeb;

import '../api/api_client.dart';
import 'credits.dart';

int _int(Object? v) => v is int ? v : (v is num ? v.toInt() : 0);

/// AI video edits use Growth Studio credits (owner, 26 Dec 2026): 2 a minute of the uploaded video, today's free
/// credits first. [offer] is the first thing on sale (members: the top-up of 4).
class ReelCredits {
  const ReelCredits({
    this.available = true,
    this.pricing = false,
    this.credits = 0,
    this.offers = const [],
    this.maxSeconds = reelMaxMinutes * 60,
    this.maxBytes = reelMaxBytes,
    this.daily = false,
    this.dailyUsed = false,
    this.dailyTotal = 0,
    this.dailyLeft = 0,
    this.perMinute = 2,
    this.graceSeconds = 10,
    this.maxCovers = 5,
  });

  factory ReelCredits.fromJson(Map<String, dynamic> j) => ReelCredits(
    pricing: j['pricing'] == true,
    credits: _int(j['credits']),
    offers: j['offers'] is List
        ? offersFrom(j['offers'])
        : [if (j['offer'] is Map) GrowthPackOffer.fromJson((j['offer'] as Map).cast<String, dynamic>())],
    maxSeconds: j['max_seconds'] is num ? (j['max_seconds'] as num).toInt() : reelMaxMinutes * 60,
    maxBytes: j['max_bytes'] is num ? (j['max_bytes'] as num).toInt() : reelMaxBytes,
    daily: j['daily'] == true,
    dailyUsed: j['daily_used'] == true,
    dailyTotal: _int(j['daily_total']),
    dailyLeft: _int(j['daily_left']),
    perMinute: j['per_minute'] is num ? _int(j['per_minute']) : 2,
    graceSeconds: j['grace_seconds'] is num ? _int(j['grace_seconds']) : 10,
    maxCovers: j['max_covers'] is num ? _int(j['max_covers']) : 5,
  );

  /// The server offers AI Reel Studio (it is switched on).
  final bool available;
  final bool pricing;

  /// Every credit they can use now (today's free ones included).
  final int credits;
  final List<GrowthPackOffer> offers;

  /// The longest video this counsellor may send (10 minutes; 15 for admins) and the largest file (the server
  /// decides and checks again).
  final int maxSeconds;
  final int maxBytes;

  /// Free credits every day (Scale 4; BYOK Scale 2 once its key is connected).
  final bool daily;
  final bool dailyUsed;
  final int dailyTotal;
  final int dailyLeft;
  final int perMinute;
  final int graceSeconds;

  /// New covers allowed for one reel.
  final int maxCovers;

  GrowthPackOffer? get offer => offers.isEmpty ? null : offers.first;

  /// Credits to edit a video of [seconds] (a 1-minute charge when the length is not known yet).
  int needed(double? seconds) => videoCredits(seconds ?? 60, perMinute: perMinute, graceSeconds: graceSeconds);

  /// Enough for at least a 1-minute video.
  bool get canEdit => !pricing || credits >= perMinute;
}

/// What the counsellor chose. Defaults keep the recording as it is: original shape, our captions.
class ReelOptions {
  const ReelOptions({
    this.mode = 'edited',
    this.shape = 'original',
    this.framing = 'auto',
    this.preset = 'clean_explainer',
    this.intensity = 'dynamic',
    this.music = 'auto',
    this.musicLevel = 'medium',
    this.endCard = 'follow',
    this.handle = '',
    this.review = true,
    this.script,
    this.language,
    this.captionStyle,
    this.captionWords = 'all',
    this.captionPlace = 'auto',
    this.layout = 'auto',
    this.customColours = false,
    this.studioVoice = true,
    this.checkWords = false,
    this.notes = '',
    this.spellings = const [],
    this.editList = '',
  });

  final String mode;
  final String shape;
  final String framing;

  /// The vibe (server: video/reel/vibes.py).
  final String preset;
  final String intensity;
  final String music;

  /// low · medium · high: how loud the music sits under the voice.
  final String musicLevel;
  final String endCard;
  final String handle;
  final bool review;
  final String? script;

  /// 'en', 'hi', 'hinglish', or null (we detect it).
  final String? language;

  /// One of [reelCaptionStyles], or null for the vibe's own.
  final String? captionStyle;

  /// 'all' (every word) or 'key' (key words only: the topic and important words, larger).
  final String captionWords;

  /// Where the captions sit (owner, 26 Dec 2026): 'auto' (clear of the face), 'bottom', 'middle' or 'top'.
  final String captionPlace;
  final String layout;
  final bool customColours;
  final bool studioVoice;

  /// The counsellor's choice: the Ethics Guard also reads their spoken words (notes only, never blocks).
  final bool checkWords;
  final String notes;
  final List<String> spellings;

  /// The counsellor's own shot list (server: video/reel/editlist.py): plain code follows it, no AI; videos up to
  /// [reelMaxMinutesLong] minutes.
  final String editList;

  ReelOptions copyWith({
    String? mode,
    String? shape,
    String? framing,
    String? preset,
    String? intensity,
    String? music,
    String? musicLevel,
    String? endCard,
    String? handle,
    bool? review,
    String? Function()? language,
    String? Function()? captionStyle,
    String? captionWords,
    String? captionPlace,
    String? layout,
    bool? customColours,
    bool? studioVoice,
    bool? checkWords,
    String? notes,
    List<String>? spellings,
    String? editList,
  }) => ReelOptions(
    mode: mode ?? this.mode,
    shape: shape ?? this.shape,
    framing: framing ?? this.framing,
    preset: preset ?? this.preset,
    intensity: intensity ?? this.intensity,
    music: music ?? this.music,
    musicLevel: musicLevel ?? this.musicLevel,
    endCard: endCard ?? this.endCard,
    handle: handle ?? this.handle,
    review: review ?? this.review,
    script: script,
    language: language != null ? language() : this.language,
    captionStyle: captionStyle != null ? captionStyle() : this.captionStyle,
    captionWords: captionWords ?? this.captionWords,
    captionPlace: captionPlace ?? this.captionPlace,
    layout: layout ?? this.layout,
    customColours: customColours ?? this.customColours,
    studioVoice: studioVoice ?? this.studioVoice,
    checkWords: checkWords ?? this.checkWords,
    notes: notes ?? this.notes,
    spellings: spellings ?? this.spellings,
    editList: editList ?? this.editList,
  );

  Map<String, dynamic> toJson() => {
    'shape': shape,
    'framing': framing,
    'preset': preset,
    'intensity': intensity,
    'music': music,
    if (musicLevel != 'medium') 'music_level': musicLevel,
    'end_card': endCard,
    if (handle.trim().isNotEmpty) 'handle': handle.trim(),
    'review': review,
    if (script != null && script!.trim().isNotEmpty) 'script': script!.trim(),
    if (language != null) 'language': language,
    if (captionStyle != null) 'caption_style': captionStyle,
    if (captionWords != 'all') 'caption_words': captionWords,
    if (captionPlace != 'auto') 'caption_place': captionPlace,
    'layout': layout,
    'custom_colours': customColours,
    'studio_voice': studioVoice,
    'check_words': checkWords,
    if (notes.trim().isNotEmpty) 'notes': notes.trim(),
    if (spellings.isNotEmpty) 'spellings': spellings,
    if (editList.trim().isNotEmpty) 'edit_list': editList.trim(),
  };
}

/// "Meera, CBT, pen" → up to 20 words or names of at most 40 characters.
List<String> reelSpellings(String text) => [
  for (final s in text.split(RegExp(r'[,\n]')))
    if (s.trim().isNotEmpty && s.trim().length <= 40) s.trim(),
].take(20).toList();

class ReelVibe {
  const ReelVibe(this.key, this.label, this.blurb, {this.suggested = false});

  final String key;
  final String label;
  final String blurb;
  final bool suggested;

  /// Real frames of a finished reel in this look (made by video/tools/make_style_previews.py from the owner's
  /// sample photos): three moments for full screen, one for half and half.
  List<String> pictures(String? format) => format == 'stage'
      ? ['assets/reel_previews/look_${key}_stage.jpg']
      : [for (var i = 1; i <= 3; i++) 'assets/reel_previews/look_${key}_full_$i.jpg'];
}

/// The 11 vibes (server: video/reel/vibes.py). Pictures are drawn by the editing engine (video/tools/vibe_cards.py).
const reelVibes = [
  ReelVibe('clean_explainer', 'Clean Explainer', 'Clean title and icon scenes; full screen', suggested: true),
  ReelVibe('hype_punch', 'Hype Punch', 'Full screen, bold boxed words, fast'),
  ReelVibe('calm_story', 'Calm Story', 'Deep green, gentle serif, no sound effects'),
  ReelVibe('noor', 'Noor', 'Deep teal and gold, calm and graceful'),
  ReelVibe('news_desk', 'News Desk', 'Navy and red, subtitle style, crisp'),
  ReelVibe('desi_masti', 'Desi Masti', 'Bright colours, one big word at a time'),
  ReelVibe('midnight_premium', 'Midnight Premium', 'Black and gold, elegant'),
  ReelVibe('explainer_doc', 'Explainer Doc', 'Dark grid, documentary feel'),
  ReelVibe('dark_cinematic', 'Dark Cinematic', 'Full screen, film look'),
  ReelVibe('sketch_flow', 'Sketch Flow', 'Handwriting on dark paper'),
  ReelVibe('layer_cut', 'Layer Cut', 'Purple-blue layers, bold boxes'),
];

/// Caption styles shown as tiles (server: captions.APP_STYLES).
const reelCaptionStyles = {
  'bold': 'Bold',
  'clean': 'Clean',
  'calm': 'Calm',
  'highlight': 'Highlight',
  'one_word': 'One word',
  'subtitle': 'Subtitle',
};
const reelLanguages = {'hinglish': 'Hinglish', 'hi': 'Hindi', 'en': 'English'};
const reelLanguageSamples = {'hinglish': 'Aap kaise ho', 'hi': 'आप कैसे हो', 'en': 'How are you'};
const reelLayouts = {
  'auto': 'Auto (full screen for upright videos)',
  'stage': 'Me in a box on top',
  'full': 'Me full screen',
};

/// Named by where the video is posted, with its exact size (server: video/reel/layout.py SHAPES).
const reelShapes = {
  'original': 'Keep as recorded',
  '9:16': 'Reel / Short · 1080×1920',
  '4:5': 'Feed post, tall · 1080×1350',
  '1:1': 'Feed post, square · 1080×1080',
  '16:9': 'YouTube video · 1920×1080',
};

/// Where each shape is posted (shown under the choice).
const reelShapeUse = {
  'original': "No crop: the video keeps the shape it was recorded in.",
  '9:16': 'Vertical. For Instagram Reels, YouTube Shorts, Facebook Reels and WhatsApp Status.',
  '4:5': 'Tall. For an Instagram or Facebook feed post: fills the most space in the feed.',
  '1:1': 'Square. For an Instagram, Facebook or LinkedIn feed post.',
  '16:9': 'Wide. For a normal YouTube video, LinkedIn or your website.',
};
const reelFramings = {'auto': 'Auto', 'zoom': 'Zoom in on me', 'fit': 'Show whole picture'};
const reelIntensities = {'natural': 'Few effects', 'dynamic': 'Some effects', 'viral': 'Lots of effects'};

/// How loud the music sits under the voice.
const reelMusicLevels = {'low': 'Low', 'medium': 'Medium', 'high': 'High'};

/// Music: the editor chooses it from what is said (default), or none.
const reelMusic = {'auto': 'Chosen by the editor', 'off': "No music (I'll add music on Instagram)"};

/// Our own library (original music, free to use: video/assets/music/tracks.json, made by
/// video/tools/compose_tracks.py): a counsellor may pick one instead of the editor's choice.
const reelTracks = {
  'calm_03': 'Calm 03 · Piano · calm',
  'calm_04': 'Calm 04 · Pluck · calm',
  'calm_05': 'Calm 05 · Bells · calm',
  'calm_06': 'Calm 06 · Piano · calm',
  'calm_07': 'Calm 07 · Pluck · calm',
  'quiet_morning': 'Quiet morning · calm',
  'soft_piano': 'Soft piano · calm',
  'soothing_01': 'Soothing 01 · Pluck · soothing',
  'soothing_02': 'Soothing 02 · Piano · soothing',
  'soothing_03': 'Soothing 03 · Piano · soothing',
  'soothing_04': 'Soothing 04 · Bells · soothing',
  'soothing_05': 'Soothing 05 · Piano · soothing',
  'deep_thought': 'Deep thought · emotional',
  'emotional_02': 'Emotional 02 · Bells · emotional',
  'emotional_03': 'Emotional 03 · Pluck · emotional',
  'emotional_04': 'Emotional 04 · Pluck · emotional',
  'emotional_05': 'Emotional 05 · Pluck · emotional',
  'emotional_06': 'Emotional 06 · Piano · emotional',
  'emotional_07': 'Emotional 07 · Pluck · emotional',
  'hopeful_02': 'Hopeful 02 · Piano · hopeful',
  'hopeful_03': 'Hopeful 03 · Pluck · hopeful',
  'hopeful_04': 'Hopeful 04 · Bells · hopeful',
  'hopeful_05': 'Hopeful 05 · Bells · hopeful',
  'hopeful_06': 'Hopeful 06 · Bells · hopeful',
  'warm_glow': 'Warm glow · hopeful',
  'lofi_01': 'Lo-fi 01 · Piano · lo-fi',
  'lofi_02': 'Lo-fi 02 · Bells · lo-fi',
  'lofi_03': 'Lo-fi 03 · Pluck · lo-fi',
  'lofi_04': 'Lo-fi 04 · Bells · lo-fi',
  'lofi_05': 'Lo-fi 05 · Pluck · lo-fi',
  'lofi_06': 'Lo-fi 06 · Bells · lo-fi',
  'lofi_07': 'Lo-fi 07 · Piano · lo-fi',
  'bright_steps': 'Bright steps · upbeat',
  'new_day': 'New day · upbeat',
  'uplifting_03': 'Upbeat 03 · Bells · upbeat',
  'uplifting_04': 'Upbeat 04 · Piano · upbeat',
  'uplifting_05': 'Upbeat 05 · Bells · upbeat',
  'uplifting_06': 'Upbeat 06 · Pluck · upbeat',
  'uplifting_07': 'Upbeat 07 · Piano · upbeat',
  'focus_02': 'Focus 02 · Piano · focus',
  'focus_03': 'Focus 03 · Bells · focus',
  'focus_04': 'Focus 04 · Pluck · focus',
  'focus_05': 'Focus 05 · Piano · focus',
  'steady_focus': 'Steady focus · focus',
  'intro_01': 'Intro 01 · Pluck · intro',
  'intro_02': 'Intro 02 · Piano · intro',
  'intro_03': 'Intro 03 · Bells · intro',
  'intro_04': 'Intro 04 · Pluck · intro',
  'intro_05': 'Intro 05 · Bells · intro',
  'intro_06': 'Intro 06 · Bells · intro',
};
const reelEndCards = {
  'follow': 'Follow',
  'comment': 'Comment',
  'share': 'Share',
  'save': 'Save',
  'none': 'No end card',
};

class ReelJob {
  const ReelJob({
    required this.id,
    required this.status,
    this.step,
    this.stepLabel,
    this.steps = const [],
    this.error,
    this.downloads = const {},
    this.postCaption = '',
    this.warnings = const [],
    this.wordCheck,
    this.cover,
    this.outputSize,
    this.toReview = 0,
    this.uploadUrl,
    this.uploadHeaders = const {},
    this.editList,
  });

  factory ReelJob.fromJson(Map<String, dynamic> j) {
    final result = (j['result'] as Map?)?.cast<String, dynamic>() ?? const {};
    final upload = (j['upload'] as Map?)?.cast<String, dynamic>();
    return ReelJob(
      id: j['id'] as String,
      status: j['status'] as String? ?? 'queued',
      step: j['step'] as String?,
      stepLabel: j['step_label'] as String?,
      steps: [for (final s in (j['steps'] as List? ?? const [])) '$s'],
      error: j['error'] as String?,
      downloads: {for (final e in ((j['downloads'] as Map?) ?? const {}).entries) '${e.key}': '${e.value}'},
      postCaption: result['post_caption'] as String? ?? '',
      warnings: [for (final w in (result['warnings'] as List? ?? const [])) '$w'],
      wordCheck: result['word_check'] is List
          ? [
              for (final f in result['word_check'] as List)
                if (f is Map) ReelWordFlag.fromJson(f.cast<String, dynamic>()),
            ]
          : null,
      cover: result['cover'] is Map ? ReelCover.fromJson((result['cover'] as Map).cast<String, dynamic>()) : null,
      outputSize: result['output'] as String?,
      toReview: _int(result['to_review']),
      uploadUrl: upload?['url'] as String?,
      uploadHeaders: {for (final e in ((upload?['headers'] as Map?) ?? const {}).entries) '${e.key}': '${e.value}'},
      editList: result['edit_list'] is Map
          ? ReelEditListReport.fromJson((result['edit_list'] as Map).cast<String, dynamic>())
          : null,
    );
  }

  final String id;

  /// awaiting_upload · queued · running · awaiting_review · done · failed · expired
  final String status;
  final String? step;
  final String? stepLabel;
  final List<String> steps;
  final String? error;

  /// reel_1080, reel_720, reel_1080_nomusic, cover (Instagram), cover_youtube, cand_00… (moments) → short-lived
  /// links.
  final Map<String, String> downloads;
  final String postCaption;
  final List<String> warnings;

  /// The Ethics Guard's notes on the spoken words; null when the counsellor did not ask for the check.
  final List<ReelWordFlag>? wordCheck;

  /// The cover and the moments to choose from; null for reels made before covers could be chosen.
  final ReelCover? cover;

  /// "1080x1920" (width x height of the finished reel).
  final String? outputSize;
  final int toReview;
  final String? uploadUrl;
  final Map<String, String> uploadHeaders;

  /// What the editor did with the counsellor's edit list; null without one.
  final ReelEditListReport? editList;

  bool get working => status == 'queued' || status == 'running';

  /// Taller than wide (a Short on YouTube); true when unknown, as most reels are.
  bool get vertical {
    final p = (outputSize ?? '').split('x');
    final w = p.length == 2 ? int.tryParse(p[0]) : null, h = p.length == 2 ? int.tryParse(p[1]) : null;
    return w == null || h == null || h > w;
  }
}

/// One sentence of what we heard (words [from]..[to]), for the spelling check.
class ReelLine {
  const ReelLine(this.from, this.to, this.start, this.text);

  final int from;
  final int to;
  final double start;
  final String text;

  String get span => '$from-$to';
}

/// "1:05" from seconds.
String reelClock(double seconds) {
  final s = seconds.round();
  return '${s ~/ 60}:${(s % 60).toString().padLeft(2, '0')}';
}

abstract interface class ReelStudioRepository {
  Future<ReelCredits> credits();
  Future<ReelJob> create(ReelOptions options, {required String contentType, required int size, double? seconds});
  Future<void> upload(ReelJob job, XFile file, {void Function(double progress)? onProgress});
  Future<ReelJob> start(String id);
  Future<ReelJob> job(String id);
  Future<List<ReelLine>> transcript(String id);

  /// [lines]: corrected sentences by [ReelLine.span].
  Future<ReelJob> fixTranscript(String id, Map<String, String> lines);
  Future<void> done(String id);

  /// Removes a reel that never got its video (a failed upload), so it stops counting as "in progress".
  Future<void> discard(String id);

  /// A new cover: a moment ([frame], null = the best one) or their own picture ([picture], sent first), with an
  /// optional [headline] (Ethics Guard checked) and, with [firstFrame], shown in the reel's first half second.
  Future<ReelJob> makeCover(String id, {int? frame, XFile? picture, String headline = '', bool firstFrame = false});
}

/// The largest video the server accepts (it checks again), and the longest (owner, 26 Dec 2026: charged by the
/// minute, up to 10 minutes and 3 GB; admins up to reelMaxMinutesLong).
const reelMaxBytes = 3 * 1024 * 1024 * 1024;
const reelMaxMinutes = 10;

/// Over this, a friendly note: Instagram Reels and YouTube Shorts allow up to 3 minutes.
const reelShortsMinutes = 3;

/// Admins only (long YouTube videos).
const reelMaxBytesLong = 3 * 1024 * 1024 * 1024;
const reelMaxMinutesLong = 15;
const reelEditListMaxChars = 40000;
const reelEditTypes = {'TEXT', 'FACE', 'STOCK', 'IMAGE', 'DRAW', 'CHAT'};

/// How many lines of an edit list the editor can read (spoken words | TYPE | what appears | ... | seconds).
int reelEditListRows(String text) => [
  for (final line in text.split('\n'))
    if (!line.trimLeft().startsWith('#'))
      if (line.split('|') case [final spoken, final type, _, ...]
          when spoken.trim().isNotEmpty && reelEditTypes.contains(type.trim().toUpperCase()))
        line,
].length;

/// What the editor did with an edit list (the report's `edit_list`).
class ReelEditListReport {
  const ReelEditListReport({
    this.rows = 0,
    this.done = 0,
    this.later = const {},
    this.notFound = const [],
    this.helplineRemoved = 0,
  });

  factory ReelEditListReport.fromJson(Map<String, dynamic> j) => ReelEditListReport(
    rows: _int(j['rows']),
    done: _int(j['done']),
    later: {for (final e in ((j['later'] as Map?) ?? const {}).entries) '${e.key}': _int(e.value)},
    notFound: [for (final n in (j['not_found'] as List? ?? const [])) _int(n)],
    helplineRemoved: _int(j['helpline_parts_removed']),
  );

  final int rows;
  final int done;

  /// chart, stock, image, draw → lines that later steps of the editor will draw.
  final Map<String, int> later;

  /// Line numbers whose spoken words weren't found in the video.
  final List<int> notFound;
  final int helplineRemoved;
}

String reelMinutes(int n) => n == 1 ? '1 minute' : '$n minutes';

String reelSize(int bytes) =>
    bytes >= 1024 * 1024 ? '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB' : '${(bytes / 1024).ceil()} KB';

/// Why an upload failed, in words a counsellor can act on (shown on screen; no technical detail logged).
String reelUploadProblem(Object e) {
  if (e is DioException) {
    final code = e.response?.statusCode;
    if (code == 400 || code == 403) return 'The upload link was refused ($code). Please try again in a minute.';
    if (code == 413) return 'This video is too large (maximum ${reelSize(reelMaxBytes)}).';
    if (code != null) return 'The upload failed ($code). Please try again.';
    if (e.type == DioExceptionType.connectionTimeout || e.type == DioExceptionType.sendTimeout) {
      return 'The upload took too long. Check your connection and try again.';
    }
    return "Couldn't send the video (connection: ${e.type.name}). Check your connection and try again.";
  }
  return "Couldn't read or send the video (${e.runtimeType}). Please try again or choose the video again.";
}

class ApiReelStudioRepository implements ReelStudioRepository {
  ApiReelStudioRepository(this._api, {Dio? uploader}) : _uploader = uploader ?? Dio();

  final ApiClient _api;
  final Dio _uploader; // plain client: the signed link carries its own permission, no app token is sent

  @override
  Future<ReelCredits> credits() async {
    try {
      return ReelCredits.fromJson(await _api.reels('GET', '/credits'));
    } on Object {
      return const ReelCredits(available: false);
    }
  }

  @override
  Future<ReelJob> create(
    ReelOptions options, {
    required String contentType,
    required int size,
    double? seconds,
  }) async => ReelJob.fromJson(
    await _api.reels(
      'POST',
      '',
      body: {
        'mode': options.mode,
        'content_type': contentType,
        'size_bytes': size,
        'seconds': ?seconds,
        'no_client_confirmed': true,
        'options': options.toJson(),
      },
    ),
  );

  @override
  Future<void> upload(ReelJob job, XFile file, {void Function(double progress)? onProgress}) async {
    // Browsers send the file's bytes and set the length themselves (a script may not set it); phones stream
    // the file from disk so a large video is never held in memory.
    final Object data;
    final headers = <String, Object>{...job.uploadHeaders};
    if (kIsWeb) {
      data = await file.readAsBytes();
    } else {
      data = file.openRead();
      headers[Headers.contentLengthHeader] = await file.length();
    }
    await _uploader.put<void>(
      job.uploadUrl!,
      data: data,
      options: Options(headers: headers, sendTimeout: const Duration(minutes: 20)),
      onSendProgress: (sent, total) => onProgress?.call(total > 0 ? sent / total : 0),
    );
  }

  @override
  Future<ReelJob> start(String id) async => ReelJob.fromJson(await _api.reels('POST', '/$id/start'));

  @override
  Future<ReelJob> job(String id) async => ReelJob.fromJson(await _api.reels('GET', '/$id'));

  @override
  Future<List<ReelLine>> transcript(String id) async {
    final j = await _api.reels('GET', '/$id/transcript');
    return [
      for (final l in (j['lines'] as List? ?? const []))
        ReelLine(_int((l as Map)['from']), _int(l['to']), (l['start'] as num?)?.toDouble() ?? 0, '${l['text']}'),
    ];
  }

  @override
  Future<ReelJob> fixTranscript(String id, Map<String, String> lines) async =>
      ReelJob.fromJson(await _api.reels('POST', '/$id/transcript', body: {'lines': lines}));

  @override
  Future<void> done(String id) => _api.reels('POST', '/$id/done');

  @override
  Future<void> discard(String id) => _api.reels('DELETE', '/$id');

  @override
  Future<ReelJob> makeCover(
    String id, {
    int? frame,
    XFile? picture,
    String headline = '',
    bool firstFrame = false,
  }) async {
    if (picture != null) {
      final bytes = await picture.readAsBytes();
      final type = reelImageType(picture.name);
      final u = await _api.reels('POST', '/$id/cover/upload', body: {'content_type': type, 'size_bytes': bytes.length});
      final up = (u['upload'] as Map).cast<String, dynamic>();
      await _uploader.put<void>(
        up['url'] as String,
        data: bytes,
        options: Options(headers: {for (final e in ((up['headers'] as Map?) ?? const {}).entries) '${e.key}': e.value}),
      );
    }
    return ReelJob.fromJson(
      await _api.reels(
        'POST',
        '/$id/cover',
        body: {
          'frame': picture == null ? frame : null,
          'upload': picture != null,
          'no_client_confirmed': picture != null,
          'headline': headline,
          'first_frame': firstFrame,
        },
      ),
    );
  }
}

/// The cover picture's content type from its name (the worker reads the real picture).
String reelImageType(String name) {
  final n = name.toLowerCase();
  if (n.endsWith('.png')) return 'image/png';
  if (n.endsWith('.webp')) return 'image/webp';
  return 'image/jpeg';
}

/// The reel's cover: headline, where its picture came from, the moments to pick from (seconds into the reel).
class ReelCover {
  const ReelCover({
    this.headline = '',
    this.source,
    this.frame,
    this.firstFrame = false,
    this.version = 1,
    this.moments = const [],
    this.pending = false,
    this.error,
  });

  factory ReelCover.fromJson(Map<String, dynamic> j) => ReelCover(
    headline: j['headline'] as String? ?? '',
    source: j['source'] as String?,
    frame: (j['frame'] as num?)?.toInt(),
    firstFrame: j['first_frame'] == true,
    version: (j['version'] as num?)?.toInt() ?? 1,
    moments: [for (final m in (j['moments'] as List? ?? const [])) (m as num).toDouble()],
    pending: j['pending'] == true,
    error: j['error'] as String?,
  );

  final String headline;

  /// design · frame · upload.
  final String? source;
  final int? frame;
  final bool firstFrame;
  final int version;
  final List<double> moments;
  final bool pending;
  final String? error;
}

/// The upload's content type from its name (the server checks the real streams again).
String reelContentType(String name) {
  final n = name.toLowerCase();
  if (n.endsWith('.mov')) return 'video/quicktime';
  if (n.endsWith('.webm')) return 'video/webm';
  if (n.endsWith('.mkv')) return 'video/x-matroska';
  if (n.endsWith('.3gp')) return 'video/3gpp';
  return 'video/mp4';
}

/// One Ethics Guard note on the counsellor's own words: what it is, how to fix it, and the phrase they said.
class ReelWordFlag {
  const ReelWordFlag({required this.message, required this.fix, this.phrase});

  factory ReelWordFlag.fromJson(Map<String, dynamic> j) => ReelWordFlag(
    message: j['message'] as String? ?? '',
    fix: j['fix'] as String? ?? '',
    phrase: j['phrase'] as String?,
  );

  final String message;
  final String fix;
  final String? phrase;
}
