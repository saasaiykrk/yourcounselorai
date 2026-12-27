import 'brand_kit.dart';

/// A reel script (server: app/growth/scripts_api.py). `script` keeps the server's JSON (hooks, beats, points,
/// caption, pinned_comment, dm_reply, end_card, …) so edits go back unchanged in shape.
class GrowthScript {
  const GrowthScript({
    required this.id,
    required this.topicId,
    required this.status,
    required this.hookFamily,
    required this.language,
    required this.keyword,
    required this.script,
    required this.guard,
    this.scoreAverage,
    this.scorePass = false,
    this.scores = const {},
    this.estimatedSeconds = 0,
    this.own = false,
    this.createdAt,
  });

  factory GrowthScript.fromJson(Map<String, dynamic> j) {
    final score = Map<String, dynamic>.from(j['score'] as Map? ?? const {});
    return GrowthScript(
      id: '${j['id']}',
      topicId: '${j['topic_id']}',
      status: '${j['status']}',
      hookFamily: '${j['hook_family']}',
      language: '${j['language']}',
      keyword: '${j['keyword']}',
      script: Map<String, dynamic>.from(j['script'] as Map? ?? const {}),
      guard: GuardResult.fromJson(Map<String, dynamic>.from(j['guard'] as Map? ?? const {})),
      scoreAverage: (score['average'] as num?)?.toDouble(),
      scorePass: score['pass'] == true,
      scores: {for (final e in (score['scores'] as Map? ?? const {}).entries) '${e.key}': (e.value as num).toInt()},
      estimatedSeconds: (j['estimated_seconds'] as num?)?.toInt() ?? 0,
      own: j['own'] == true,
      createdAt: DateTime.tryParse('${j['created_at'] ?? ''}')?.toLocal(),
    );
  }

  final String id;
  final String topicId;

  /// draft or approved.
  final String status;
  final String hookFamily;
  final String language;
  final String keyword;
  final Map<String, dynamic> script;
  final GuardResult guard;
  final double? scoreAverage;
  final bool scorePass;
  final Map<String, int> scores;
  final int estimatedSeconds;

  /// The counsellor's own script, pasted (no topic, no free guide; the Ethics Guard only warns).
  final bool own;

  /// "Your own topic": funny, trend and story-time reels come without a free guide (one can still be made).
  bool get guideOffered => (script['own_topic'] as Map?)?['guide'] != false;

  /// When it was written, in the phone's time zone (null if the server sent none).
  final DateTime? createdAt;

  bool get approved => status == 'approved';

  /// For languages other than English, Hindi and Hinglish: the English meaning of every line (the server's safety
  /// check reads it too). Empty for the core languages, and after the counsellor edits the words.
  String get meaningEn => '${script['meaning_en'] ?? ''}'.trim();

  String get title => '${script['title'] ?? ''}';

  List<String> get hooks => [for (final h in script['hooks'] as List? ?? const []) '$h'];

  List<Map<String, dynamic>> get beats => [
    for (final b in script['beats'] as List? ?? const []) Map<String, dynamic>.from(b as Map),
  ];

  Map<String, dynamic> get caption => Map<String, dynamic>.from(script['caption'] as Map? ?? const {});

  /// The caption as it is pasted into Instagram: first line, body, hashtags.
  String get captionText => [
    '${caption['first_line'] ?? ''}',
    '${caption['body'] ?? ''}',
    [for (final h in caption['hashtags'] as List? ?? const []) '$h'].join(' '),
  ].where((s) => s.trim().isNotEmpty).join('\n\n');
}

/// Preview mode and tests: a script in the server's shape.
Map<String, dynamic> previewScriptJson(String id, String topicId, {String status = 'draft'}) => {
  'id': id,
  'topic_id': topicId,
  'status': status,
  'hook_family': 'retention',
  'language': 'en',
  'keyword': 'LISTEN',
  'estimated_seconds': 38,
  'score': {
    'scores': {'scroll_stop': 9, 'audience_fit': 9, 'proof': 9, 'ethics_compliance': 10},
    'average': 9.3,
    'pass': true,
  },
  'guard': {'block': false, 'blocks': <Object>[], 'warnings': <Object>[]},
  'script': {
    'title': 'Why your partner stops listening mid-fight',
    'label': 'Stop the loop 🔁',
    'hooks': [
      'Never argue again without checking these 4 things.',
      'Do your fights go round in circles?',
      'The 4th one is the one most couples miss.',
    ],
    'beats': [
      {
        'beat': 'H',
        'seconds': '0-3',
        'spoken': 'Never argue again without checking these 4 things.',
        'visual': 'Close-up',
        'onscreen': 'Stop the loop 🔁',
      },
      {
        'beat': 'P1',
        'seconds': '3-10',
        'spoken': 'As a counselling psychologist, I see this every week.',
        'visual': 'Mid shot',
        'onscreen': '4 things',
      },
      {
        'beat': 'P2',
        'seconds': '10-32',
        'spoken': 'One – lower your voice first. Two – start with "I feel". Three – reflect back.',
        'visual': 'Point pops',
        'onscreen': '1 · 2 · 3',
      },
      {
        'beat': 'C',
        'seconds': '32-40',
        'spoken': 'The 4th is a listening checklist. Comment LISTEN and I will send it.',
        'visual': 'Face to camera',
        'onscreen': 'Comment LISTEN',
      },
    ],
    'points': [
      {'title': 'Lower your voice first', 'spoken': 'Lower your voice first'},
      {'title': 'Start with "I feel", not "You always"', 'spoken': 'Start with I feel'},
      {'title': 'Reflect back before replying', 'spoken': 'Reflect back'},
      {'title': 'Use a listening checklist', 'spoken': 'Use a listening checklist'},
    ],
    'keyword': 'LISTEN',
    'guide_name': 'Listening Checklist',
    'caption': {
      'first_line': 'Comment LISTEN for my free Listening Checklist 📋',
      'body': 'Small changes help couples feel heard.',
      'hashtags': ['#couplescounselling', '#pune'],
    },
    'pinned_comment': "Comment LISTEN and I'll send you the checklist.",
    'dm_reply': 'Thank you! Here is your guide: {GUIDE_LINK}. Book a call: {BOOKING_LINK}',
    'filming_notes': 'Window light, phone at eye level.',
    'end_card': 'Comment LISTEN',
    'estimated_seconds': 38,
  },
};

/// One choice for a free guide (a type, look, angle or language).
typedef GuideChoice = ({String id, String name, bool available});

/// The choices the server offers for free guides (GET /v1/growth/handouts/options).
class GuideOptions {
  const GuideOptions({required this.types, required this.looks, required this.angles, required this.languages});

  factory GuideOptions.fromJson(Map<String, dynamic> j) {
    List<GuideChoice> list(String k) => [
      for (final c in j[k] as List? ?? const [])
        (id: '${(c as Map)['id']}', name: '${c['name']}', available: c['available'] != false),
    ];
    return GuideOptions(
      types: list('types'),
      looks: list('looks'),
      angles: list('angles'),
      languages: list('languages'),
    );
  }

  final List<GuideChoice> types;
  final List<GuideChoice> looks;
  final List<GuideChoice> angles;
  final List<GuideChoice> languages;

  /// The server's list (app/growth/handouts.py, guide_render.py), for preview mode and tests.
  static const fallback = GuideOptions(
    types: [
      (id: 'cheat_sheet', name: 'Cheat sheet', available: true),
      (id: 'self_check', name: 'Self-check', available: true),
      (id: 'workbook', name: 'Workbook', available: true),
      (id: 'say_cards', name: 'What-to-say cards', available: true),
      (id: 'myth_fact', name: 'Myth vs fact', available: true),
    ],
    looks: [
      (id: 'clean', name: 'Clean', available: true),
      (id: 'notebook', name: 'Warm notebook', available: true),
      (id: 'calm', name: 'Soft calm', available: true),
      (id: 'bold', name: 'Bold magazine', available: true),
    ],
    angles: [
      (id: 'howto', name: 'Straight how-to', available: true),
      (id: 'story', name: 'Story first', available: true),
      (id: 'science', name: 'Science first', available: true),
      (id: 'myth', name: 'Myth-busting', available: true),
      (id: 'someone_you_care', name: 'For someone you care about', available: true),
    ],
    // Every language a script can be written in (app/growth/languages.py).
    languages: [
      (id: 'en', name: 'English', available: true),
      (id: 'hi', name: 'Hindi', available: true),
      (id: 'hinglish', name: 'Hinglish', available: true),
      (id: 'mr', name: 'Marathi', available: true),
      (id: 'gu', name: 'Gujarati', available: true),
      (id: 'bn', name: 'Bengali', available: true),
      (id: 'ta', name: 'Tamil', available: true),
      (id: 'te', name: 'Telugu', available: true),
      (id: 'kn', name: 'Kannada', available: true),
      (id: 'ml', name: 'Malayalam', available: true),
      (id: 'pa', name: 'Punjabi', available: true),
      (id: 'ur', name: 'Urdu', available: true),
      (id: 'or', name: 'Odia', available: true),
      (id: 'de', name: 'German', available: true),
      (id: 'fr', name: 'French', available: true),
      (id: 'ar', name: 'Arabic', available: true),
    ],
  );
}

/// A free guide (server: app/growth/handouts_api.py): 2 pages in a type and look, ending with the counsellor's own
/// "My take" (confirmed before sharing) and their booking box. The PDF is drawn on request with the current Brand Kit.
class GrowthHandout {
  const GrowthHandout({
    required this.id,
    required this.scriptId,
    required this.keyword,
    required this.title,
    required this.promise,
    required this.pages,
    this.language = 'en',
    this.type = 'cheat_sheet',
    this.look = 'clean',
    this.angle = 'howto',
    this.myTake = '',
    this.takeConfirmed = false,
    this.scoreAverage,
    this.guard = const GuardResult(),
    this.references = const [],
    this.message = '',
    this.messageEdited = false,
    this.responsibilityAgreed = false,
    this.responsibility = defaultResponsibility,
    this.updatedAt,
  });

  /// When the guide last changed on the server (a new version is newer).
  final DateTime? updatedAt;

  static const defaultResponsibility =
      'Please read this guide before you share it. It was written with AI. You share it from your own account, so '
      'you are responsible for every word in it, and you can change anything you want before sharing.';

  factory GrowthHandout.fromJson(Map<String, dynamic> j) {
    final f = j['format'] as Map? ?? const {};
    return GrowthHandout(
      id: '${j['id']}',
      scriptId: '${j['script_id']}',
      keyword: '${j['keyword']}',
      title: '${j['title'] ?? ''}',
      promise: '${j['promise'] ?? ''}',
      pages: (j['pages'] as num?)?.toInt() ?? 0,
      language: '${j['language'] ?? 'en'}',
      type: '${f['type'] ?? 'cheat_sheet'}',
      look: '${f['look'] ?? 'clean'}',
      angle: '${f['angle'] ?? 'howto'}',
      myTake: '${j['my_take'] ?? ''}',
      takeConfirmed: j['take_confirmed'] == true,
      scoreAverage: ((j['score'] as Map?)?['average'] as num?)?.toDouble(),
      guard: GuardResult.fromJson(Map<String, dynamic>.from(j['guard'] as Map? ?? const {})),
      message: '${j['message'] ?? ''}',
      messageEdited: j['message_edited'] == true,
      references: [for (final r in j['references'] as List? ?? const []) '$r'],
      responsibilityAgreed: j['responsibility_agreed'] == true,
      responsibility: '${j['responsibility'] ?? defaultResponsibility}',
      updatedAt: DateTime.tryParse('${j['updated_at'] ?? ''}'),
    );
  }

  final String id;
  final String scriptId;
  final String keyword;
  final String title;
  final String promise;
  final int pages;
  final String language;
  final String type;
  final String look;
  final String angle;

  /// The counsellor's own words on page 2. The AI writes a draft; the PDF waits until they confirm it.
  final String myTake;
  final bool takeConfirmed;
  final double? scoreAverage;
  final GuardResult guard;

  /// Sources the AI named (myth vs fact). The counsellor checks each one before sharing.
  final List<String> references;

  /// The line in the booking box: this guide's own ([messageEdited]) or the Brand Kit default (may be empty).
  final String message;
  final bool messageEdited;

  /// The counsellor read the guide and agreed they are responsible for sharing it ([responsibility]); the PDF waits.
  final bool responsibilityAgreed;
  final String responsibility;

  GrowthHandout copyWith({
    String? message,
    bool? messageEdited,
    String? myTake,
    bool? takeConfirmed,
    String? look,
    bool? responsibilityAgreed,
  }) => GrowthHandout(
    id: id,
    scriptId: scriptId,
    keyword: keyword,
    title: title,
    promise: promise,
    pages: pages,
    language: language,
    type: type,
    look: look ?? this.look,
    angle: angle,
    myTake: myTake ?? this.myTake,
    takeConfirmed: takeConfirmed ?? this.takeConfirmed,
    scoreAverage: scoreAverage,
    guard: guard,
    references: references,
    message: message ?? this.message,
    messageEdited: messageEdited ?? this.messageEdited,
    responsibilityAgreed: responsibilityAgreed ?? this.responsibilityAgreed,
    responsibility: responsibility,
  );
}

final _pointStart = RegExp(r'[ \t]+(?=(?:(?:point|step)\s+[1-9१-९]\b)|(?:[1-9१-९][.)]\s))', caseSensitive: false);

/// Starts each numbered point ("2.", "3)", "Point 4") on its own line, so it reads clearly on the teleprompter and
/// in the script. Numbers like "2.5 hours" or "4 things" are left alone.
String pointsOnNewLines(String text) => text.replaceAll(_pointStart, '\n');

/// What the AI suggests to post with the counsellor's own script (server: POST /v1/growth/scripts/own/suggest).
class OwnPostSuggestion {
  const OwnPostSuggestion({
    required this.caption,
    required this.keyword,
    required this.pinnedComment,
    required this.dmReply,
  });

  factory OwnPostSuggestion.fromJson(Map<String, dynamic> j) => OwnPostSuggestion(
    caption: '${j['caption'] ?? ''}',
    keyword: '${j['keyword'] ?? ''}',
    pinnedComment: '${j['pinned_comment'] ?? ''}',
    dmReply: '${j['dm_reply'] ?? ''}',
  );

  final String caption;
  final String keyword;
  final String pinnedComment;
  final String dmReply;
}

/// The paragraphs of a pasted script (each one a teleprompter part), joined back for editing.
String ownScriptText(GrowthScript s) => [for (final b in s.beats) '${b['spoken'] ?? ''}'.trim()].join('\n\n');

/// My scripts filter (owner, 26 Dec 2026): calendar periods in the phone's time zone. The week starts on Monday.
enum ScriptPeriod { today, week, month, all }

const scriptPeriodLabels = {
  ScriptPeriod.today: 'Today',
  ScriptPeriod.week: 'This week',
  ScriptPeriod.month: 'This month',
  ScriptPeriod.all: 'All',
};

bool inScriptPeriod(DateTime? created, ScriptPeriod period, DateTime now) {
  if (period == ScriptPeriod.all) return true;
  if (created == null) return false;
  final today = DateTime(now.year, now.month, now.day);
  final start = switch (period) {
    ScriptPeriod.today => today,
    ScriptPeriod.week => today.subtract(Duration(days: today.weekday - DateTime.monday)),
    ScriptPeriod.month => DateTime(now.year, now.month),
    ScriptPeriod.all => today,
  };
  return !created.isBefore(start);
}

/// "26 Dec 2026, 3:05 pm" (the year only when it isn't this year: "26 Dec, 3:05 pm").
String scriptWhen(DateTime? d, {DateTime? now}) {
  if (d == null) return '';
  const m = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  final h = d.hour % 12 == 0 ? 12 : d.hour % 12;
  final year = d.year == (now ?? DateTime.now()).year ? '' : ' ${d.year}';
  return '${d.day} ${m[d.month - 1]}$year, $h:${d.minute.toString().padLeft(2, '0')} ${d.hour < 12 ? 'am' : 'pm'}';
}
