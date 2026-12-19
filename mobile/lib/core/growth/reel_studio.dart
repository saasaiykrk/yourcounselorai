// AI Reel Studio: the app side of /v1/reels (server: video/reel/api.py). The video goes straight from the phone
// to private storage with a short-lived upload link; the server edits it and deletes it within 24 hours (or when
// the counsellor taps Done). Nothing here keeps a copy on our side.
import 'package:image_picker/image_picker.dart' show XFile;
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart' show kIsWeb;

import '../api/api_client.dart';

int _int(Object? v) => v is int ? v : (v is num ? v.toInt() : 0);

class ReelOffer {
  const ReelOffer({required this.price, this.currency = 'INR', this.days = 90});

  factory ReelOffer.fromJson(Map<String, dynamic> j) =>
      ReelOffer(price: _int(j['price']), currency: j['currency'] as String? ?? 'INR', days: _int(j['days']));

  /// Paise per Complete reel.
  final int price;
  final String currency;
  final int days;
}

class ReelCredits {
  const ReelCredits({this.available = true, this.pricing = false, this.credits = 0, this.offer});

  factory ReelCredits.fromJson(Map<String, dynamic> j) => ReelCredits(
    pricing: j['pricing'] == true,
    credits: _int(j['credits']),
    offer: j['offer'] is Map ? ReelOffer.fromJson((j['offer'] as Map).cast<String, dynamic>()) : null,
  );

  /// The server offers AI Reel Studio (it is switched on).
  final bool available;
  final bool pricing;
  final int credits;
  final ReelOffer? offer;

  bool get canEdit => !pricing || credits > 0;
}

/// What the counsellor chose. Defaults keep the recording as it is: original shape, our captions.
class ReelOptions {
  const ReelOptions({
    this.mode = 'edited',
    this.shape = 'original',
    this.framing = 'auto',
    this.preset = 'clean_expert',
    this.intensity = 'dynamic',
    this.music = 'auto',
    this.endCard = 'follow',
    this.handle = '',
    this.review = true,
    this.script,
  });

  final String mode;
  final String shape;
  final String framing;
  final String preset;
  final String intensity;
  final String music;
  final String endCard;
  final String handle;
  final bool review;
  final String? script;

  ReelOptions copyWith({
    String? mode,
    String? shape,
    String? framing,
    String? preset,
    String? intensity,
    String? music,
    String? endCard,
    String? handle,
    bool? review,
  }) => ReelOptions(
    mode: mode ?? this.mode,
    shape: shape ?? this.shape,
    framing: framing ?? this.framing,
    preset: preset ?? this.preset,
    intensity: intensity ?? this.intensity,
    music: music ?? this.music,
    endCard: endCard ?? this.endCard,
    handle: handle ?? this.handle,
    review: review ?? this.review,
    script: script,
  );

  Map<String, dynamic> toJson() => {
    'shape': shape,
    'framing': framing,
    'preset': preset,
    'intensity': intensity,
    'music': music,
    'end_card': endCard,
    if (handle.trim().isNotEmpty) 'handle': handle.trim(),
    'review': review,
    if (script != null && script!.trim().isNotEmpty) 'script': script!.trim(),
  };
}

const reelShapes = {
  'original': 'Keep as recorded',
  '9:16': 'Reel / Short (9:16)',
  '1:1': 'Square (1:1)',
  '4:5': 'Portrait post (4:5)',
  '16:9': 'YouTube (16:9)',
};
const reelFramings = {'auto': 'Auto', 'zoom': 'Zoom in on me', 'fit': 'Show whole picture'};
const reelPresets = {
  'clean_expert': 'Clean Expert',
  'calm_counsellor': 'Calm Counsellor',
  'dynamic_viral': 'Dynamic',
  'motion_graphics': 'Motion Graphics',
  'minimal_luxury': 'Minimal Luxury',
  'documentary': 'Documentary',
};
const reelIntensities = {'natural': 'Natural', 'dynamic': 'Dynamic', 'viral': 'Viral'};
const reelMusic = {'auto': 'Soft music (from the style)', 'off': "No music (I'll add music on Instagram)"};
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
    this.toReview = 0,
    this.uploadUrl,
    this.uploadHeaders = const {},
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
      toReview: _int(result['to_review']),
      uploadUrl: upload?['url'] as String?,
      uploadHeaders: {for (final e in ((upload?['headers'] as Map?) ?? const {}).entries) '${e.key}': '${e.value}'},
    );
  }

  final String id;

  /// awaiting_upload · queued · running · awaiting_review · done · failed · expired
  final String status;
  final String? step;
  final String? stepLabel;
  final List<String> steps;
  final String? error;

  /// reel_1080, reel_720, reel_1080_nomusic, cover → short-lived links.
  final Map<String, String> downloads;
  final String postCaption;
  final List<String> warnings;
  final int toReview;
  final String? uploadUrl;
  final Map<String, String> uploadHeaders;

  bool get working => status == 'queued' || status == 'running';
}

class ReelWord {
  const ReelWord(this.index, this.text, this.start);

  final int index;
  final String text;
  final double start;
}

abstract interface class ReelStudioRepository {
  Future<ReelCredits> credits();
  Future<ReelJob> create(ReelOptions options, {required String contentType, required int size});
  Future<void> upload(ReelJob job, XFile file, {void Function(double progress)? onProgress});
  Future<ReelJob> start(String id);
  Future<ReelJob> job(String id);
  Future<List<ReelWord>> transcript(String id);
  Future<ReelJob> fixTranscript(String id, Map<int, String> corrections);
  Future<void> done(String id);

  /// Removes a reel that never got its video (a failed upload), so it stops counting as "in progress".
  Future<void> discard(String id);
}

/// The largest video the server accepts (it checks again), and the longest.
const reelMaxBytes = 600 * 1024 * 1024;
const reelMaxMinutes = 3;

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
  Future<ReelJob> create(ReelOptions options, {required String contentType, required int size}) async =>
      ReelJob.fromJson(
        await _api.reels(
          'POST',
          '',
          body: {
            'mode': options.mode,
            'content_type': contentType,
            'size_bytes': size,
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
  Future<List<ReelWord>> transcript(String id) async {
    final j = await _api.reels('GET', '/$id/transcript');
    return [
      for (final w in (j['words'] as List? ?? const []))
        ReelWord(_int((w as Map)['i']), '${w['text']}', (w['start'] as num?)?.toDouble() ?? 0),
    ];
  }

  @override
  Future<ReelJob> fixTranscript(String id, Map<int, String> corrections) async => ReelJob.fromJson(
    await _api.reels(
      'POST',
      '/$id/transcript',
      body: {
        'corrections': {for (final e in corrections.entries) '${e.key}': e.value},
      },
    ),
  );

  @override
  Future<void> done(String id) => _api.reels('POST', '/$id/done');

  @override
  Future<void> discard(String id) => _api.reels('DELETE', '/$id');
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
