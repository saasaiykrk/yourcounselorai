import 'dart:math' as math;
import 'dart:typed_data';

import '../api/api_client.dart';
import '../api/api_exceptions.dart';
import 'credits.dart';
import 'scripts.dart';
import 'topics.dart';

/// Growth Studio, step 1: the counsellor's Brand Kit (server: app/growth/). Every later tool (scripts, reels,
/// guides, lead page) uses it. Everything in it is typed by the counsellor; nothing is filled in by AI.
class BrandKit {
  const BrandKit({
    required this.fields,
    this.hasPhoto = false,
    this.photoVersion,
    this.hasLogo = false,
    this.logoVersion,
    this.missing = const [],
    this.warnings = const [],
    this.options,
  });

  factory BrandKit.fromJson(Map<String, dynamic> j) => BrandKit(
    fields: Map<String, dynamic>.from(j['kit'] as Map? ?? const {}),
    hasPhoto: j['has_photo'] == true,
    photoVersion: (j['photo_version'] as num?)?.toInt(),
    hasLogo: j['has_logo'] == true,
    logoVersion: (j['logo_version'] as num?)?.toInt(),
    missing: [for (final m in j['missing'] as List? ?? const []) '$m'],
    warnings: [for (final w in j['warnings'] as List? ?? const []) '$w'],
    options: j['options'] is Map ? BrandKitOptions.fromJson(Map<String, dynamic>.from(j['options'] as Map)) : null,
  );

  /// display_name, qualification, registration_no, specialties, languages, city, colour_primary, colour_accent,
  /// whatsapp, booking_url, website_url, instagram_handle, facebook_url, youtube_url, google_maps_url, offer,
  /// guide_message, tone, must_say, never_say. Absent when empty.
  final Map<String, dynamic> fields;
  final bool hasPhoto;
  final int? photoVersion;
  final bool hasLogo;
  final int? logoVersion;

  /// Required fields still empty (server order), including "photo".
  final List<String> missing;
  final List<String> warnings;

  /// Only on GET (the choices to show).
  final BrandKitOptions? options;

  bool get complete => missing.isEmpty;

  String text(String key) => fields[key] is String ? fields[key] as String : '';

  List<String> list(String key) => [for (final v in fields[key] as List? ?? const []) '$v'];

  BrandKit copyWith({
    Map<String, dynamic>? fields,
    List<String>? missing,
    List<String>? warnings,
    bool? hasPhoto,
    bool? hasLogo,
    BrandKitOptions? options,
  }) => BrandKit(
    fields: fields ?? this.fields,
    hasPhoto: hasPhoto ?? this.hasPhoto,
    photoVersion: photoVersion,
    hasLogo: hasLogo ?? this.hasLogo,
    logoVersion: logoVersion,
    missing: missing ?? this.missing,
    warnings: warnings ?? this.warnings,
    options: options ?? this.options,
  );
}

typedef BrandChoice = ({String id, String name});
typedef ColourPreset = ({String name, String primary, String accent});

class BrandKitOptions {
  const BrandKitOptions({
    required this.specialties,
    required this.languages,
    required this.tones,
    required this.presets,
    required this.labels,
    this.countries = defaultCountries,
  });

  /// The server's countries (app/growth/crisis.py COUNTRIES): crisis lines follow the counsellor's country.
  static const defaultCountries = <BrandChoice>[
    (id: 'IN', name: 'India'),
    (id: 'GB', name: 'United Kingdom'),
    (id: 'US', name: 'United States'),
    (id: 'CA', name: 'Canada'),
    (id: 'AU', name: 'Australia'),
    (id: 'SG', name: 'Singapore'),
    (id: 'DE', name: 'Germany'),
    (id: 'FR', name: 'France'),
    (id: 'AE', name: 'United Arab Emirates'),
    (id: 'SA', name: 'Saudi Arabia'),
    (id: 'QA', name: 'Qatar'),
    (id: 'BH', name: 'Bahrain'),
    (id: 'KW', name: 'Kuwait'),
    (id: 'OM', name: 'Oman'),
  ];

  factory BrandKitOptions.fromJson(Map<String, dynamic> j) {
    List<BrandChoice> choices(String k) => [
      for (final c in j[k] as List? ?? const []) (id: '${(c as Map)['id']}', name: '${c['name']}'),
    ];
    return BrandKitOptions(
      specialties: choices('specialties'),
      languages: choices('languages'),
      tones: choices('tones'),
      countries: j['countries'] is List ? choices('countries') : defaultCountries,
      presets: [
        for (final p in j['colour_presets'] as List? ?? const [])
          (name: '${(p as Map)['name']}', primary: '${p['primary']}', accent: '${p['accent']}'),
      ],
      labels: {for (final e in (j['labels'] as Map? ?? const {}).entries) '${e.key}': '${e.value}'},
    );
  }

  final List<BrandChoice> specialties;
  final List<BrandChoice> languages;
  final List<BrandChoice> tones;
  final List<BrandChoice> countries;
  final List<ColourPreset> presets;

  /// Field name → label ("whatsapp" → "WhatsApp number").
  final Map<String, String> labels;

  String label(String field) => labels[field] ?? field;

  /// The server's list (app/growth/brand.py), for preview mode and tests.
  static const fallback = BrandKitOptions(
    specialties: [
      (id: 'clinical', name: 'Clinical psychology'),
      (id: 'counselling', name: 'Counselling psychology'),
      (id: 'child_adolescent', name: 'Child & adolescent'),
      (id: 'relationship', name: 'Relationship & couples'),
      (id: 'career', name: 'Career counselling'),
      (id: 'school', name: 'School counselling'),
      (id: 'workplace', name: 'Workplace & corporate (EAP)'),
      (id: 'addiction', name: 'Addiction & recovery'),
    ],
    languages: [(id: 'en', name: 'English'), (id: 'hi', name: 'Hindi'), (id: 'hinglish', name: 'Hinglish')],
    tones: [
      (id: 'warm', name: 'Warm'),
      (id: 'professional', name: 'Professional'),
      (id: 'casual', name: 'Friendly-casual'),
    ],
    presets: [
      (name: 'Royal purple', primary: '#6A11BA', accent: '#E83C7D'),
      (name: 'Deep teal', primary: '#0F5F63', accent: '#F2A65A'),
      (name: 'Ocean blue', primary: '#1D4E89', accent: '#7FB7BE'),
      (name: 'Forest green', primary: '#2F6B3A', accent: '#E9C46A'),
      (name: 'Plum', primary: '#6B2D5C', accent: '#F28482'),
      (name: 'Slate', primary: '#34495E', accent: '#5DADE2'),
    ],
    labels: {
      'display_name': 'Display name',
      'qualification': 'Qualification',
      'specialties': 'Specialties',
      'languages': 'Languages',
      'city': 'City',
      'colour_primary': 'Brand colour',
      'colour_accent': 'Accent colour',
      'whatsapp': 'WhatsApp number',
      'offer': 'Offer',
      'tone': 'Tone',
      'photo': 'Photo',
    },
  );
}

/// #RRGGBB → WCAG contrast ratio with white (the same check as the server).
double contrastWithWhite(String hex) {
  final v = int.tryParse(hex.replaceFirst('#', ''), radix: 16);
  if (v == null || hex.length != 7) return 21;
  double ch(int c) {
    final s = c / 255;
    return s <= 0.03928 ? s / 12.92 : math.pow((s + 0.055) / 1.055, 2.4).toDouble();
  }

  final l = 0.2126 * ch((v >> 16) & 0xFF) + 0.7152 * ch((v >> 8) & 0xFF) + 0.0722 * ch(v & 0xFF);
  return 1.05 / (l + 0.05);
}

/// Growth Studio data the app reads and writes.
abstract interface class GrowthRepository {
  Future<BrandKit> brandKit();

  /// Today's free script (Scale), Growth credits left and the pack on sale (GET /v1/growth/credits).
  Future<GrowthCredits> credits();

  /// Saves any of the fields (empty values clear them). Throws BillingRefused with the server's message when a
  /// field is refused.
  Future<BrandKit> saveBrandKit(Map<String, dynamic> changes);

  /// "photo" or "logo"; null removes it.
  Future<void> setImage(String which, Uint8List? image);

  Future<Uint8List?> image(String which);

  /// Search the topic banks; with no [specialty], the counsellor's own specialties.
  Future<TopicPage> topics({String q = '', String? specialty, bool? sensitive, int limit = 50, int offset = 0});

  /// "Today's 5".
  Future<List<GrowthTopic>> todaysTopics();

  /// The counsellor confirms the topic's 4 points ([sensitiveAck]: crisis line and safe-messaging rules apply).
  /// Confirms a topic; with [points], in the counsellor's own wording (exactly 4; they are responsible for it).
  /// Returns the 4 points the script and guide will use.
  Future<List<String>?> confirmTopic(String id, {bool sensitiveAck = false, List<String>? points});

  /// Writes a reel script for a confirmed topic (can take a minute). Throws IdentifiersDetected when the personal
  /// line holds client details, BillingRefused with the server's message otherwise.
  Future<GrowthScript> createScript({
    required String topicId,
    required String language,
    String? hookFamily,
    String? personalLine,
    int lengthSeconds = 40,
  });

  /// "Your own topic": the kinds and styles (and which come with a free guide).
  Future<List<OwnTopicKind>> ownTopicKinds();

  /// "Your own topic": the AI suggests a title and 4 points (free). Returns the server's answer (title, points,
  /// sensitive, style, style_note, guide, hook_families, audience, pain, tool_type, keyword_suggestion, facts, view).
  Future<Map<String, dynamic>> ownTopicPoints({
    required String title,
    required String kind,
    required String style,
    String facts = '',
    String view = '',
    String language = 'en',
  });

  /// Writes a reel script from the counsellor's own confirmed topic (1 credit, like any script).
  Future<GrowthScript> createOwnTopicScript({
    required Map<String, dynamic> ownTopic,
    required String language,
    String? hookFamily,
    String? personalLine,
    int lengthSeconds = 40,
  });

  Future<List<GrowthScript>> scripts();

  Future<GrowthScript> script(String id);

  /// Saves the counsellor's edits; the answer carries the Ethics Guard's new result.
  Future<GrowthScript> editScript(String id, Map<String, dynamic> edits);

  /// part: hooks, caption or all. Returns a new draft.
  Future<GrowthScript> regenerateScript(String id, String part);

  Future<GrowthScript> approveScript(String id);

  /// The comment keyword of the counsellor's own script, also after approval (until its free guide is made).
  /// Free; the words don't change.
  Future<GrowthScript> setOwnKeyword(String id, String keyword);

  /// The caption, pinned comment and keyword reply of the counsellor's own script, also after approval. Free; the
  /// spoken words don't change. Throws IdentifiersDetected when they hold client details.
  Future<GrowthScript> setOwnPostTexts(
    String id, {
    String caption = '',
    String pinnedComment = '',
    String dmReply = '',
  });

  /// Pastes the counsellor's own script, or saves changes to their own draft ([id]). Free; no AI. Throws
  /// IdentifiersDetected when it holds client details.
  Future<GrowthScript> saveOwnScript({
    String? id,
    required String title,
    required String text,
    String caption = '',
    String keyword = '',
    String pinnedComment = '',
    String dmReply = '',
  });

  /// AI writes the caption, keyword, pinned comment and DM reply for the counsellor's own script (1 Growth
  /// credit). Nothing is saved.
  Future<OwnPostSuggestion> suggestOwnPost({required String title, required String text});

  /// The free guide for an approved script: the existing one, or a new one (can take a minute); [remake] writes it
  /// again. Throws BillingRefused with the server's message (e.g. Hindi script not yet supported).
  Future<GrowthHandout> handout(
    String scriptId, {
    bool remake = false,
    String? type,
    String? look,
    String? angle,
    String? language,
  });

  /// The guide types, looks, angles and languages on offer.
  Future<GuideOptions> handoutOptions();

  /// Confirms the counsellor's own "My take" (edited or as drafted). Needed before the PDF.
  Future<GrowthHandout> setHandoutTake(String id, String text);

  /// Another look for the same guide (no AI call).
  Future<GrowthHandout> setHandoutLook(String id, String look);

  /// My free guides, newest first.
  Future<List<GrowthHandout>> handouts();

  /// This guide's own message in "Your next step"; an empty message goes back to the Brand Kit default.
  Future<GrowthHandout> setHandoutMessage(String id, String message);

  /// The guide's PDF, rendered now with the current Brand Kit.
  Future<Uint8List> handoutPdf(String id);

  /// The counsellor read the guide and agrees they are responsible for sharing it (needed before the PDF).
  Future<GrowthHandout> agreeHandout(String id);
}

class ApiGrowthRepository implements GrowthRepository {
  ApiGrowthRepository(this._api);

  final ApiClient _api;

  @override
  Future<BrandKit> brandKit() async => BrandKit.fromJson(await _api.growthBrandKit());

  @override
  Future<GrowthCredits> credits() async => GrowthCredits.fromJson(await _api.growth('GET', 'credits'));

  @override
  Future<BrandKit> saveBrandKit(Map<String, dynamic> changes) async =>
      BrandKit.fromJson(await _api.saveGrowthBrandKit(changes));

  @override
  Future<void> setImage(String which, Uint8List? image) =>
      image == null ? _api.removeGrowthImage(which) : _api.uploadGrowthImage(which, image);

  @override
  Future<Uint8List?> image(String which) => _api.growthImage(which);

  @override
  Future<TopicPage> topics({String q = '', String? specialty, bool? sensitive, int limit = 50, int offset = 0}) async =>
      TopicPage.fromJson(
        await _api.growth(
          'GET',
          'topics',
          query: {
            if (q.trim().isNotEmpty) 'q': q.trim(),
            'specialty': ?specialty,
            if (sensitive != null) 'sensitive': '$sensitive',
            'limit': '$limit',
            'offset': '$offset',
          },
        ),
      );

  @override
  Future<List<GrowthTopic>> todaysTopics() async => [
    for (final t in (await _api.growth('GET', 'topics/today'))['topics'] as List? ?? const [])
      GrowthTopic.fromJson(Map<String, dynamic>.from(t as Map)),
  ];

  @override
  Future<List<String>?> confirmTopic(String id, {bool sensitiveAck = false, List<String>? points}) async {
    final r = await _api.growth(
      'POST',
      'topics/${Uri.encodeComponent(id)}/confirm',
      body: {'sensitive_ack': sensitiveAck, 'points': ?points},
    );
    return [for (final p in r['points'] as List? ?? const []) '$p'];
  }

  @override
  Future<GrowthScript> createScript({
    required String topicId,
    required String language,
    String? hookFamily,
    String? personalLine,
    int lengthSeconds = 40,
  }) async => GrowthScript.fromJson(
    await _api.growth(
      'POST',
      'scripts',
      body: {
        'topic_id': topicId,
        'language': language,
        'hook_family': ?hookFamily,
        if (personalLine != null && personalLine.trim().isNotEmpty) 'personal_line': personalLine.trim(),
        'length_seconds': lengthSeconds,
      },
    ),
  );

  @override
  Future<List<OwnTopicKind>> ownTopicKinds() async =>
      ownTopicKindsFromJson(await _api.growth('GET', 'own-topic/options'));

  @override
  Future<Map<String, dynamic>> ownTopicPoints({
    required String title,
    required String kind,
    required String style,
    String facts = '',
    String view = '',
    String language = 'en',
  }) async => Map<String, dynamic>.from(
    await _api.growth(
      'POST',
      'own-topic/points',
      body: {'title': title, 'kind': kind, 'style': style, 'facts': facts, 'view': view, 'language': language},
    ),
  );

  @override
  Future<GrowthScript> createOwnTopicScript({
    required Map<String, dynamic> ownTopic,
    required String language,
    String? hookFamily,
    String? personalLine,
    int lengthSeconds = 40,
  }) async => GrowthScript.fromJson(
    await _api.growth(
      'POST',
      'scripts',
      body: {
        'own_topic': ownTopic,
        'language': language,
        'hook_family': ?hookFamily,
        if (personalLine != null && personalLine.trim().isNotEmpty) 'personal_line': personalLine.trim(),
        'length_seconds': lengthSeconds,
      },
    ),
  );

  @override
  Future<List<GrowthScript>> scripts() async => [
    for (final s in (await _api.growth('GET', 'scripts'))['scripts'] as List? ?? const [])
      GrowthScript.fromJson(Map<String, dynamic>.from(s as Map)),
  ];

  @override
  Future<GrowthScript> script(String id) async => GrowthScript.fromJson(await _api.growth('GET', 'scripts/$id'));

  @override
  Future<GrowthScript> editScript(String id, Map<String, dynamic> edits) async =>
      GrowthScript.fromJson(await _api.growth('PUT', 'scripts/$id', body: {'script': edits}));

  @override
  Future<GrowthScript> regenerateScript(String id, String part) async =>
      GrowthScript.fromJson(await _api.growth('POST', 'scripts/$id/regenerate', body: {'part': part}));

  @override
  Future<GrowthScript> approveScript(String id) async =>
      GrowthScript.fromJson(await _api.growth('POST', 'scripts/$id/approve'));

  @override
  Future<GrowthScript> setOwnPostTexts(
    String id, {
    String caption = '',
    String pinnedComment = '',
    String dmReply = '',
  }) async => GrowthScript.fromJson(
    await _api.growth(
      'PUT',
      'scripts/$id/post-texts',
      body: {'caption': caption, 'pinned_comment': pinnedComment, 'dm_reply': dmReply},
    ),
  );

  @override
  Future<GrowthScript> setOwnKeyword(String id, String keyword) async =>
      GrowthScript.fromJson(await _api.growth('PUT', 'scripts/$id/keyword', body: {'keyword': keyword}));

  @override
  Future<GrowthScript> saveOwnScript({
    String? id,
    required String title,
    required String text,
    String caption = '',
    String keyword = '',
    String pinnedComment = '',
    String dmReply = '',
  }) async => GrowthScript.fromJson(
    await _api.growth(
      'POST',
      'scripts/own',
      body: {
        'id': ?id,
        'title': title,
        'text': text,
        'caption': caption,
        'keyword': keyword.trim().toUpperCase(),
        'pinned_comment': pinnedComment,
        'dm_reply': dmReply,
      },
    ),
  );

  @override
  Future<OwnPostSuggestion> suggestOwnPost({required String title, required String text}) async =>
      OwnPostSuggestion.fromJson(
        await _api.growth('POST', 'scripts/own/suggest', body: {'title': title, 'text': text}),
      );

  @override
  Future<GrowthHandout> handout(
    String scriptId, {
    bool remake = false,
    String? type,
    String? look,
    String? angle,
    String? language,
  }) async => GrowthHandout.fromJson(
    await _api.growth(
      'POST',
      'handouts',
      body: {
        'script_id': scriptId,
        'remake': remake,
        'guide_type': ?type,
        'look': ?look,
        'angle': ?angle,
        'language': ?language,
      },
    ),
  );

  @override
  Future<GuideOptions> handoutOptions() async => GuideOptions.fromJson(await _api.growth('GET', 'handouts/options'));

  @override
  Future<GrowthHandout> setHandoutTake(String id, String text) async =>
      GrowthHandout.fromJson(await _api.growth('PUT', 'handouts/$id/take', body: {'text': text}));

  @override
  Future<GrowthHandout> setHandoutLook(String id, String look) async =>
      GrowthHandout.fromJson(await _api.growth('PUT', 'handouts/$id/look', body: {'look': look}));

  @override
  Future<List<GrowthHandout>> handouts() async => [
    for (final h in (await _api.growth('GET', 'handouts'))['handouts'] as List? ?? const [])
      GrowthHandout.fromJson(Map<String, dynamic>.from(h as Map)),
  ];

  @override
  Future<Uint8List> handoutPdf(String id) => _api.growthBytes('handouts/$id/pdf');

  @override
  Future<GrowthHandout> agreeHandout(String id) async =>
      GrowthHandout.fromJson(await _api.growth('PUT', 'handouts/${Uri.encodeComponent(id)}/agree'));

  @override
  Future<GrowthHandout> setHandoutMessage(String id, String message) async =>
      GrowthHandout.fromJson(await _api.growth('PUT', 'handouts/$id/message', body: {'message': message}));
}

/// Preview mode and tests: kept in memory, checked like the server's required list.
class PreviewGrowthRepository implements GrowthRepository {
  final Map<String, dynamic> _fields = {};
  final Map<String, Uint8List> _images = {};

  /// Plans off in the preview: Growth Studio is free.
  @override
  Future<GrowthCredits> credits() async => const GrowthCredits();

  static const _required = [
    'display_name',
    'qualification',
    'specialties',
    'languages',
    'city',
    'colour_primary',
    'colour_accent',
    'whatsapp',
    'offer',
    'tone',
  ];

  BrandKit _view({bool withOptions = false}) => BrandKit(
    fields: Map.of(_fields),
    hasPhoto: _images.containsKey('photo'),
    hasLogo: _images.containsKey('logo'),
    missing: [
      for (final r in _required)
        if (_fields[r] == null) r,
      if (!_images.containsKey('photo')) 'photo',
    ],
    warnings: [
      if (_fields['colour_primary'] is String && contrastWithWhite(_fields['colour_primary'] as String) < 4.5)
        'Your brand colour is light: white text on it will be hard to read. Choose a darker shade.',
    ],
    options: withOptions ? BrandKitOptions.fallback : null,
  );

  @override
  Future<BrandKit> brandKit() async => _view(withOptions: true);

  @override
  Future<BrandKit> saveBrandKit(Map<String, dynamic> changes) async {
    changes.forEach((k, v) => v == null || v == '' || (v is List && v.isEmpty) ? _fields.remove(k) : _fields[k] = v);
    return _view();
  }

  @override
  Future<void> setImage(String which, Uint8List? image) async =>
      image == null ? _images.remove(which) : _images[which] = image;

  @override
  Future<Uint8List?> image(String which) async => _images[which];

  final Set<String> _confirmed = {};

  List<GrowthTopic> _topics() => [for (final t in kPreviewTopics) _confirmed.contains(t.id) ? t.confirmedCopy() : t];

  @override
  Future<TopicPage> topics({String q = '', String? specialty, bool? sensitive, int limit = 50, int offset = 0}) async {
    final words = q.toLowerCase().split(RegExp(r'\s+')).where((w) => w.isNotEmpty);
    final hits = [
      for (final t in _topics())
        if ((specialty == null || t.specialtyId == specialty) &&
            (sensitive == null || t.sensitive == sensitive) &&
            words.every((w) => '${t.title} ${t.pain} ${t.points.join(' ')}'.toLowerCase().contains(w)))
          t,
    ];
    return TopicPage(total: hits.length, topics: hits.skip(offset).take(limit).toList());
  }

  @override
  Future<List<GrowthTopic>> todaysTopics() async => _topics();

  @override
  Future<List<String>?> confirmTopic(String id, {bool sensitiveAck = false, List<String>? points}) async {
    final t = kPreviewTopics.firstWhere((x) => x.id == id);
    if (t.sensitive && !sensitiveAck) {
      throw const BillingRefused(
        code: 'sensitive_ack_needed',
        message:
            'This is a sensitive topic: confirm that '
            'the crisis line and safe-messaging rules apply.',
      );
    }
    _confirmed.add(id);
    return points ?? t.points;
  }

  final Map<String, GrowthScript> _scripts = {};
  int _next = 1;

  GrowthScript _save(Map<String, dynamic> json) => _scripts[json['id'] as String] = GrowthScript.fromJson(json);

  @override
  Future<GrowthScript> createScript({
    required String topicId,
    required String language,
    String? hookFamily,
    String? personalLine,
    int lengthSeconds = 40,
  }) async => _save({...previewScriptJson('preview-${_next++}', topicId), 'language': language});

  @override
  Future<List<OwnTopicKind>> ownTopicKinds() async => kOwnTopicKinds;

  @override
  Future<Map<String, dynamic>> ownTopicPoints({
    required String title,
    required String kind,
    required String style,
    String facts = '',
    String view = '',
    String language = 'en',
  }) async {
    final styleInfo = kOwnTopicKinds.expand((k) => k.styles).firstWhere((s) => s.id == style);
    return {
      'title': title.trim(),
      'kind': kind,
      'style': style,
      'style_note': null,
      'guide': styleInfo.guide,
      'points': ['What it looks like', 'Why it happens', 'What helps', 'One thing to try today'],
      'sensitive': false,
      'hook_families': ['retention', 'storytelling'],
      'audience': 'People who follow you',
      'pain': 'They feel stuck with this',
      'tool_type': 'checklist',
      'keyword_suggestion': 'START',
      'facts': facts.trim(),
      'view': view.trim(),
      'language': language,
    };
  }

  @override
  Future<GrowthScript> createOwnTopicScript({
    required Map<String, dynamic> ownTopic,
    required String language,
    String? hookFamily,
    String? personalLine,
    int lengthSeconds = 40,
  }) async {
    final base = previewScriptJson('preview-${_next++}', 'MINE-000');
    return _save({
      ...base,
      'language': language,
      'script': {...base['script'] as Map, 'own_topic': ownTopic},
    });
  }

  @override
  Future<List<GrowthScript>> scripts() async => _scripts.values.toList().reversed.toList();

  @override
  Future<GrowthScript> script(String id) async => _scripts[id]!;

  @override
  Future<GrowthScript> editScript(String id, Map<String, dynamic> edits) async {
    final old = _scripts[id]!;
    return _save({
      ...previewScriptJson(id, old.topicId),
      'script': {...old.script, ...edits},
    });
  }

  @override
  Future<GrowthScript> regenerateScript(String id, String part) async =>
      _save(previewScriptJson('preview-${_next++}', _scripts[id]!.topicId));

  final Map<String, GrowthHandout> _handouts = {};

  @override
  Future<GrowthHandout> handout(
    String scriptId, {
    bool remake = false,
    String? type,
    String? look,
    String? angle,
    String? language,
  }) async {
    final old = _handouts[scriptId];
    if (old != null && !remake) return old;
    return _handouts[scriptId] = GrowthHandout(
      id: 'guide-$scriptId',
      scriptId: scriptId,
      keyword: _scripts[scriptId]?.keyword ?? 'LISTEN',
      title: 'Burnout or just tired?',
      promise: 'A 3-minute self-check. Tick honestly; nobody else sees this.',
      pages: 2,
      language: language ?? 'en',
      type: type ?? old?.type ?? 'self_check',
      look: look ?? old?.look ?? 'clean',
      angle: angle ?? old?.angle ?? 'howto',
      myTake:
          'Most people I meet think burnout means they\'re weak. Usually it means they\'ve been strong for too long.',
      scoreAverage: 9.2,
      message: old?.messageEdited == true ? old!.message : '${_fields['guide_message'] ?? ''}',
      messageEdited: old?.messageEdited ?? false,
      references: const ['Maslach & Leiter, 2016'],
    );
  }

  @override
  Future<GuideOptions> handoutOptions() async => GuideOptions.fallback;

  GrowthHandout _update(String id, GrowthHandout Function(GrowthHandout) f) {
    final key = _handouts.keys.firstWhere((k) => _handouts[k]!.id == id);
    return _handouts[key] = f(_handouts[key]!);
  }

  @override
  Future<GrowthHandout> setHandoutTake(String id, String text) async =>
      _update(id, (h) => h.copyWith(myTake: text.trim(), takeConfirmed: true));

  @override
  Future<GrowthHandout> setHandoutLook(String id, String look) async => _update(id, (h) => h.copyWith(look: look));

  @override
  Future<List<GrowthHandout>> handouts() async => _handouts.values.toList().reversed.toList();

  @override
  Future<GrowthHandout> setHandoutMessage(String id, String message) async {
    final own = message.trim().isNotEmpty;
    return _update(
      id,
      (h) => h.copyWith(message: own ? message.trim() : '${_fields['guide_message'] ?? ''}', messageEdited: own),
    );
  }

  @override
  Future<Uint8List> handoutPdf(String id) async => Uint8List.fromList('%PDF-1.4 preview'.codeUnits);

  @override
  Future<GrowthHandout> agreeHandout(String id) async => _update(id, (h) => h.copyWith(responsibilityAgreed: true));

  @override
  Future<GrowthScript> setOwnPostTexts(
    String id, {
    String caption = '',
    String pinnedComment = '',
    String dmReply = '',
  }) async {
    final old = _scripts[id]!;
    final lines = caption.trim().split('\n');
    return _save({
      ...previewScriptJson(id, old.topicId, status: old.status),
      'script': {
        ...old.script,
        'caption': {'first_line': lines.first.trim(), 'body': lines.skip(1).join('\n').trim(), 'hashtags': <String>[]},
        'pinned_comment': pinnedComment.trim(),
        'dm_reply': dmReply.trim(),
      },
      'own': old.own,
      'keyword': old.keyword,
    });
  }

  @override
  Future<GrowthScript> setOwnKeyword(String id, String keyword) async {
    final old = _scripts[id]!;
    return _save({
      ...previewScriptJson(id, old.topicId, status: old.status),
      'script': {...old.script, 'keyword': keyword.toUpperCase(), 'keyword_chosen': true},
      'own': old.own,
      'keyword': keyword.toUpperCase(),
    });
  }

  @override
  Future<GrowthScript> approveScript(String id) async {
    final old = _scripts[id]!;
    return _save({
      ...previewScriptJson(id, old.topicId, status: 'approved'),
      'script': old.script,
      'own': old.own,
      'keyword': old.keyword,
      'language': old.language,
    });
  }

  @override
  Future<GrowthScript> saveOwnScript({
    String? id,
    required String title,
    required String text,
    String caption = '',
    String keyword = '',
    String pinnedComment = '',
    String dmReply = '',
  }) async {
    final parts = [
      for (final p in text.trim().split(RegExp(r'\n\s*\n')))
        if (p.trim().isNotEmpty) p.trim(),
    ];
    final lines = caption.trim().split('\n');
    return _save({
      'id': id ?? 'preview-${_next++}',
      'topic_id': 'OWN-000',
      'status': 'draft',
      'own': true,
      'hook_family': 'own',
      'language': 'en',
      'keyword': keyword.trim().toUpperCase(),
      'script': {
        'own': true,
        'title': title.trim(),
        'hooks': <String>[],
        'beats': [
          for (final (i, p) in parts.indexed) {'beat': 'P${i + 1}', 'spoken': p, 'visual': '', 'onscreen': ''},
        ],
        'keyword': keyword.trim().toUpperCase(),
        'caption': {'first_line': lines.first, 'body': lines.skip(1).join('\n').trim(), 'hashtags': <String>[]},
        'pinned_comment': pinnedComment.trim(),
        'dm_reply': dmReply.trim(),
      },
      'guard': {'block': false, 'blocks': <Object>[], 'warnings': <Object>[]},
      'estimated_seconds': (text.split(RegExp(r'\s+')).length / 2.3).round(),
    });
  }

  @override
  Future<OwnPostSuggestion> suggestOwnPost({required String title, required String text}) async =>
      const OwnPostSuggestion(
        caption: "Comment CALM and I'll send you more on this 🌿\nSmall steps help.\n#mentalhealth #pune",
        keyword: 'CALM',
        pinnedComment: 'Comment CALM 🌿',
        dmReply: 'Thank you! One small step: breathe slowly for a minute. Book a call: {BOOKING_LINK}',
      );
}

/// One rule the Ethics Guard applied (server: app/growth/guard.py).
class GuardFinding {
  const GuardFinding({required this.rule, required this.field, required this.message, required this.fix, this.match});

  factory GuardFinding.fromJson(Map<String, dynamic> j) => GuardFinding(
    rule: '${j['rule']}',
    field: '${j['field']}',
    message: '${j['message']}',
    fix: '${j['fix']}',
    match: j['match'] as String?,
  );

  final String rule;
  final String field;
  final String message;
  final String fix;

  /// The phrase that matched (never an identifier value).
  final String? match;
}

/// The Ethics Guard's answer for one piece of content. Blocks stop export; warnings can be dismissed.
class GuardResult {
  const GuardResult({this.blocks = const [], this.warnings = const [], this.rulesVersion = ''});

  factory GuardResult.fromJson(Map<String, dynamic> j) => GuardResult(
    blocks: [
      for (final b in j['blocks'] as List? ?? const []) GuardFinding.fromJson(Map<String, dynamic>.from(b as Map)),
    ],
    warnings: [
      for (final w in j['warnings'] as List? ?? const []) GuardFinding.fromJson(Map<String, dynamic>.from(w as Map)),
    ],
    rulesVersion: '${j['rules_version'] ?? ''}',
  );

  final List<GuardFinding> blocks;
  final List<GuardFinding> warnings;
  final String rulesVersion;

  bool get blocked => blocks.isNotEmpty;
}
