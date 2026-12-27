/// One topic from the Growth Studio topic banks (server: app/growth/topics.py). Its 4 points are what the script
/// and the free guide are built from; the counsellor confirms them before using the topic (a sensitive topic needs a
/// second confirmation).
class GrowthTopic {
  const GrowthTopic({
    required this.id,
    required this.specialtyId,
    required this.pillar,
    required this.title,
    required this.audience,
    required this.pain,
    required this.points,
    this.originalPoints,
    this.pointsEdited = false,
    required this.toolType,
    required this.keyword,
    required this.sensitive,
    required this.hookFamilies,
    this.languages = const ['en', 'hi', 'hinglish'],
    this.version = 1,
    this.confirmed = false,
    this.usedRecently = false,
    this.why,
    this.suggestedHook,
    this.suggestedHookName,
    this.askPersonalLine = false,
    this.own,
  });

  /// "Your own topic" (owner, 27 Dec 2026): the topic the counsellor typed and confirmed, sent with the script
  /// (POST /v1/growth/scripts own_topic). Null for topic-bank topics.
  final Map<String, dynamic>? own;

  factory GrowthTopic.fromJson(Map<String, dynamic> j) => GrowthTopic(
    id: '${j['id']}',
    specialtyId: '${j['specialty_id']}',
    pillar: '${j['pillar']}',
    title: '${j['title']}',
    audience: '${j['audience']}',
    pain: '${j['pain']}',
    points: [for (final p in j['points'] as List? ?? const []) '$p'],
    originalPoints: j['original_points'] is List ? [for (final p in j['original_points'] as List) '$p'] : null,
    pointsEdited: j['points_edited'] == true,
    toolType: '${j['tool_type']}',
    keyword: '${j['keyword_suggestion']}',
    sensitive: j['sensitive'] == true,
    hookFamilies: [for (final h in j['hook_families'] as List? ?? const []) '$h'],
    languages: [for (final l in j['languages'] as List? ?? const []) '$l'],
    version: (j['version'] as num?)?.toInt() ?? 1,
    confirmed: j['confirmed'] == true,
    usedRecently: j['used_recently'] == true,
    why: j['why'] as String?,
    suggestedHook: j['suggested_hook_family'] as String?,
    suggestedHookName: j['suggested_hook_name'] as String?,
    askPersonalLine: j['ask_personal_line'] == true,
  );

  final String id;
  final String specialtyId;
  final String pillar;
  final String title;
  final String audience;
  final String pain;

  /// The 4 points the script and guide use: the counsellor's own wording when [pointsEdited].
  final List<String> points;

  /// The topic bank's points (to go back to them).
  final List<String>? originalPoints;
  final bool pointsEdited;
  final String toolType;
  final String keyword;
  final bool sensitive;
  final List<String> hookFamilies;

  /// Languages the engine may write this topic in (en, hi, hinglish).
  final List<String> languages;
  final int version;
  final bool confirmed;
  final bool usedRecently;

  /// Today's 5 only: evergreen, trending or easy_win; the suggested hook family; and whether another counsellor in
  /// the same city used it this week (then a personal line is asked for).
  final String? why;
  final String? suggestedHook;
  final String? suggestedHookName;
  final bool askPersonalLine;

  GrowthTopic confirmedCopy({List<String>? points, bool? pointsEdited}) => GrowthTopic(
    id: id,
    specialtyId: specialtyId,
    pillar: pillar,
    title: title,
    audience: audience,
    pain: pain,
    points: points ?? this.points,
    originalPoints: originalPoints ?? this.points,
    pointsEdited: pointsEdited ?? this.pointsEdited,
    toolType: toolType,
    keyword: keyword,
    sensitive: sensitive,
    hookFamilies: hookFamilies,
    languages: languages,
    version: version,
    confirmed: true,
    usedRecently: usedRecently,
    why: why,
    suggestedHook: suggestedHook,
    suggestedHookName: suggestedHookName,
    askPersonalLine: askPersonalLine,
    own: own,
  );
}

/// "Your own topic": a style (server: app/growth/rules/data/own-topic.json) and whether it comes with a free guide.
typedef OwnTopicStyle = ({String id, String name, bool guide, bool needsFacts, bool needsView});
typedef OwnTopicKind = ({String id, String name, List<OwnTopicStyle> styles});

List<OwnTopicKind> ownTopicKindsFromJson(Map<String, dynamic> j) => [
  for (final k in j['kinds'] as List? ?? const [])
    (
      id: '${(k as Map)['id']}',
      name: '${k['name']}',
      styles: [
        for (final s in k['styles'] as List? ?? const [])
          (
            id: '${(s as Map)['id']}',
            name: '${s['name']}',
            guide: s['guide'] != false,
            needsFacts: s['needs_facts'] == true,
            needsView: s['needs_view'] == true,
          ),
      ],
    ),
];

/// The server's list, for preview mode and tests (and if the options can't be loaded).
const kOwnTopicKinds = <OwnTopicKind>[
  (
    id: 'psychology',
    name: 'Psychology',
    styles: [
      (id: 'insight', name: 'Psychology insight', guide: true, needsFacts: false, needsView: false),
      (id: 'tips', name: 'Practical tips', guide: true, needsFacts: false, needsView: false),
      (id: 'story', name: 'Story', guide: true, needsFacts: false, needsView: false),
      (id: 'myth', name: 'Myth-busting', guide: true, needsFacts: false, needsView: false),
      (id: 'funny', name: 'Light and funny', guide: true, needsFacts: false, needsView: false),
      (id: 'someone_you_care', name: 'For someone you care about', guide: true, needsFacts: false, needsView: false),
    ],
  ),
  (
    id: 'general',
    name: 'General / trending',
    styles: [
      (id: 'behind_it', name: 'The psychology behind it', guide: true, needsFacts: false, needsView: false),
      (id: 'list', name: 'Quick tips or a list', guide: true, needsFacts: false, needsView: false),
      (id: 'news', name: 'News explained', guide: true, needsFacts: true, needsView: false),
      (id: 'my_take', name: 'My take', guide: true, needsFacts: false, needsView: true),
      (id: 'relatable', name: 'Funny and relatable', guide: false, needsFacts: false, needsView: false),
      (id: 'trend', name: 'Trend reaction', guide: false, needsFacts: false, needsView: false),
      (id: 'story_time', name: 'Story time', guide: false, needsFacts: false, needsView: false),
    ],
  ),
];

class TopicPage {
  const TopicPage({required this.total, required this.topics, this.pillars = const []});

  factory TopicPage.fromJson(Map<String, dynamic> j) => TopicPage(
    total: (j['total'] as num?)?.toInt() ?? 0,
    topics: [
      for (final t in j['topics'] as List? ?? const []) GrowthTopic.fromJson(Map<String, dynamic>.from(t as Map)),
    ],
    pillars: [for (final p in j['pillars'] as List? ?? const []) '$p'],
  );

  final int total;
  final List<GrowthTopic> topics;
  final List<String> pillars;
}

/// Preview mode and tests: a few sample topics in the server's shape.
const kPreviewTopics = [
  GrowthTopic(
    id: 'REL-001',
    specialtyId: 'relationship',
    pillar: 'Communication',
    title: 'Why your partner stops listening mid-fight',
    audience: 'Couples, partners, singles and families dealing with relationship issues',
    pain: 'Arguments go in circles and nobody feels heard',
    points: [
      'Lower your voice first',
      'Start with "I feel", not "You always"',
      'Reflect back before replying',
      'Use a listening checklist',
    ],
    toolType: 'checklist',
    keyword: 'LISTEN',
    sensitive: false,
    hookFamilies: ['storytelling', 'retention', 'hppc'],
    why: 'easy_win',
    suggestedHook: 'retention',
    suggestedHookName: 'Retention',
  ),
  GrowthTopic(
    id: 'REL-002',
    specialtyId: 'relationship',
    pillar: 'Communication',
    title: 'The 3-second pause that saves arguments',
    audience: 'Couples, partners, singles and families dealing with relationship issues',
    pain: 'Words said in anger cause lasting damage',
    points: [
      'Notice the urge to react',
      'Breathe before replying',
      'Ask one clarifying question',
      'Agree a pause plan',
    ],
    toolType: 'template',
    keyword: 'PAUSE',
    sensitive: false,
    hookFamilies: ['storytelling', 'retention', 'hppc'],
    why: 'evergreen',
    suggestedHook: 'storytelling',
    suggestedHookName: 'Storytelling',
  ),
  GrowthTopic(
    id: 'CNS-120',
    specialtyId: 'counselling',
    pillar: 'Grief and loss',
    title: 'Grief has no timetable',
    audience: 'Adults facing stress, life transitions, self-esteem, grief and everyday emotional struggles',
    pain: 'People expect them to be "over it" by now',
    points: ['Grief comes in waves', 'Name what you miss', 'Keep one small routine', 'Use a gentle grief plan'],
    toolType: 'plan',
    keyword: 'WAVES',
    sensitive: true,
    hookFamilies: ['storytelling', 'retention'],
    why: 'evergreen',
    suggestedHook: 'storytelling',
    suggestedHookName: 'Storytelling',
  ),
];
