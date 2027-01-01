import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../theme/app_colors.dart';
import '../theme/app_theme.dart';

// Owner, 1 Jan 2027: a wait should feel like a journey, not a spinner.
// - the journey shows only steps that really happen (never a made-up percentage, rule: nothing invented);
// - psychology concept cards from the owner's list (name and one sentence), never repeated until every card
//   has been shown, then starting again; where this phone has got to is kept on the phone only;
// - now and then a one-tap quiz made from the same cards, and a 1-minute breathing pause.
// Nothing here shows the report itself: it reaches the phone only after the safety check (rule 6).

/// One stop on the journey.
class WaitStop {
  const WaitStop(this.label, this.icon);

  final String label;
  final IconData icon;
}

/// The stops of a Consult reply or an AI-Guided report, as they really happen. The first three are done
/// before the request leaves the phone.
const kReportStops = [
  WaitStop('Your phone', Icons.smartphone_rounded),
  WaitStop('Names and details removed', Icons.cleaning_services_rounded),
  WaitStop('Sent securely', Icons.lock_rounded),
  WaitStop('Writing your report', Icons.edit_note_rounded),
  WaitStop('Safety check', Icons.verified_user_rounded),
  WaitStop('Ready', Icons.flag_rounded),
];

/// While the server works, the journey waits on "Writing your report" (the safety check runs in the same call).
const kReportWritingStop = 3;

/// Growth Studio: an AI script (the Ethics Guard checks every script before it is shown).
const kScriptStops = [
  WaitStop('Your topic', Icons.lightbulb_rounded),
  WaitStop('Writing in your voice', Icons.edit_note_rounded),
  WaitStop('Ethics check', Icons.verified_user_rounded),
  WaitStop('Ready', Icons.flag_rounded),
];

/// Growth Studio: a free guide PDF.
const kGuideStops = [
  WaitStop('Your script', Icons.description_rounded),
  WaitStop('Writing the guide', Icons.edit_note_rounded),
  WaitStop('Ethics check', Icons.verified_user_rounded),
  WaitStop('Making the PDF', Icons.picture_as_pdf_rounded),
  WaitStop('Ready', Icons.flag_rounded),
];

/// Growth Studio: 4 points on the counsellor's own topic.
const kPointsStops = [
  WaitStop('Your topic', Icons.lightbulb_rounded),
  WaitStop('Writing 4 points', Icons.edit_note_rounded),
  WaitStop('Ethics check', Icons.verified_user_rounded),
  WaitStop('Ready', Icons.flag_rounded),
];

// --- concept cards ----------------------------------------------------------------------------------

class Concept {
  const Concept(this.name, this.line);

  final String name;
  final String line;
}

/// Where this phone has got to in the cards.
abstract class ConceptStore {
  Future<int> position();
  Future<void> save(int position);
}

class SecureConceptStore implements ConceptStore {
  static const _storage = FlutterSecureStorage();
  static const _key = 'concept_position';

  @override
  Future<int> position() async {
    try {
      return int.tryParse(await _storage.read(key: _key) ?? '') ?? 0;
    } catch (_) {
      return 0;
    }
  }

  @override
  Future<void> save(int position) async {
    try {
      await _storage.write(key: _key, value: '$position');
    } catch (_) {
      // not saved: the next wait may show a card again, nothing worse
    }
  }
}

class MemoryConceptStore implements ConceptStore {
  int value = 0;

  @override
  Future<int> position() async => value;

  @override
  Future<void> save(int position) async => value = position;
}

final conceptStoreProvider = Provider<ConceptStore>((ref) => SecureConceptStore());

/// The cards in a fixed mixed order (the same on every phone), so one category never comes in a long run.
List<Concept> conceptOrder(List<Concept> concepts) => [...concepts]..shuffle(Random(20270101));

List<Concept> parseConcepts(String json) {
  final items = (jsonDecode(json) as Map<String, dynamic>)['items'] as List;
  return [
    for (final i in items.cast<List<dynamic>>())
      if (i.length >= 2 && '${i[0]}'.trim().isNotEmpty && '${i[1]}'.trim().isNotEmpty)
        Concept('${i[0]}'.trim(), '${i[1]}'.trim()),
  ];
}

final conceptsProvider = FutureProvider<List<Concept>>((ref) async {
  try {
    return conceptOrder(parseConcepts(await rootBundle.loadString('assets/concepts/concepts.json')));
  } catch (_) {
    return const []; // no cards: the journey still shows
  }
});

/// Owner, 1 Jan 2027: the cards in full brand pink with white text, set apart from the journey. Berry, the deeper
/// brand pink, so white text stays easy to read (the logo pink is for large text and graphics only).
const _cardTint = AppColors.berry;
const _cardEdge = AppColors.berry;
const _ink = Colors.white;
final _inkSoft = Colors.white.withValues(alpha: 0.85);

/// Every [kQuizEvery]th card is a quiz: the sentence as the clue, three names to choose from.
const kQuizEvery = 4;

/// How long each card stays.
const kCardSeconds = 25;

/// The cards, one at a time, changing every [kCardSeconds] seconds or on "Next".
class ConceptCards extends ConsumerStatefulWidget {
  const ConceptCards({super.key, this.onUseTopic});

  /// Growth Studio: "Make a reel on this" opens Your own topic with the concept's name.
  final void Function(String name)? onUseTopic;

  @override
  ConsumerState<ConceptCards> createState() => _ConceptCardsState();
}

class _ConceptCardsState extends ConsumerState<ConceptCards> {
  Timer? _timer;
  int? _position; // the card shown, in the mixed order
  int _shown = 0; // cards shown in this wait (every kQuizEvery-th is a quiz)
  List<String>? _choices;
  String? _picked;
  bool _breathing = false;

  @override
  void initState() {
    super.initState();
    _start();
  }

  Future<void> _start() async {
    final concepts = await ref.read(conceptsProvider.future);
    if (!mounted || concepts.isEmpty) return;
    final store = ref.read(conceptStoreProvider);
    final at = (await store.position()) % concepts.length;
    if (!mounted) return;
    setState(() => _position = at);
    await store.save((at + 1) % concepts.length); // this card is used: the next wait starts after it
    _timer = Timer.periodic(const Duration(seconds: kCardSeconds), (_) => _next());
  }

  Future<void> _next() async {
    final concepts = ref.read(conceptsProvider).value ?? const [];
    if (!mounted || concepts.isEmpty || _position == null || _breathing) return;
    final store = ref.read(conceptStoreProvider);
    final at = (await store.position()) % concepts.length;
    if (!mounted) return;
    setState(() {
      _position = at;
      _shown++;
      _picked = null;
      _choices = _shown % kQuizEvery == kQuizEvery - 1 && concepts.length >= 3 ? _quizChoices(concepts, at) : null;
    });
    await store.save((at + 1) % concepts.length);
  }

  List<String> _quizChoices(List<Concept> concepts, int at) {
    final random = Random();
    final names = <String>{concepts[at].name};
    while (names.length < 3) {
      names.add(concepts[random.nextInt(concepts.length)].name);
    }
    return names.toList()..shuffle(random);
  }

  void _restartTimer() {
    _timer?.cancel();
    _timer = Timer.periodic(const Duration(seconds: kCardSeconds), (_) => _next());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final concepts = ref.watch(conceptsProvider).value ?? const [];
    if (_breathing) {
      return BreathingPause(
        onDone: () {
          setState(() => _breathing = false);
          _restartTimer();
        },
      );
    }
    if (_position == null || concepts.isEmpty) return const SizedBox.shrink();
    final c = concepts[_position! % concepts.length];
    final quiz = _choices;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        AnimatedSwitcher(
          duration: const Duration(milliseconds: 350),
          child: Container(
            key: ValueKey('concept-$_position-${quiz != null}'),
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 12),
            decoration: BoxDecoration(
              color: _cardTint,
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: _cardEdge),
            ),
            child: quiz == null ? _card(c) : _quiz(c, quiz),
          ),
        ),
        const SizedBox(height: 4),
        Row(
          children: [
            TextButton.icon(
              key: const ValueKey('breathe'),
              onPressed: () {
                _timer?.cancel();
                setState(() => _breathing = true);
              },
              icon: const Icon(Icons.air_rounded, size: 18),
              label: const Text('1-minute breathing pause'),
            ),
            const Spacer(),
            TextButton(
              key: const ValueKey('concept-next'),
              onPressed: () {
                _restartTimer();
                _next();
              },
              child: const Text('Next'),
            ),
          ],
        ),
      ],
    );
  }

  Widget _card(Concept c) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(
        'DID YOU KNOW?',
        style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, letterSpacing: 0.8, color: _inkSoft),
      ),
      const SizedBox(height: 6),
      Text(
        c.name,
        key: const ValueKey('concept-name'),
        style: AppText.label.copyWith(fontSize: 18, fontWeight: FontWeight.w800, color: _ink),
      ),
      const SizedBox(height: 4),
      Text(
        c.line,
        key: const ValueKey('concept-line'),
        style: AppText.body.copyWith(color: _ink, fontWeight: FontWeight.w600),
      ),
      if (widget.onUseTopic != null)
        Align(
          alignment: Alignment.centerLeft,
          child: TextButton(
            key: const ValueKey('concept-use'),
            style: TextButton.styleFrom(padding: EdgeInsets.zero, foregroundColor: _ink),
            onPressed: () => widget.onUseTopic!(c.name),
            child: const Text('Make a reel on this'),
          ),
        ),
    ],
  );

  Widget _quiz(Concept c, List<String> choices) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(
        'QUICK QUIZ',
        style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, letterSpacing: 0.8, color: _inkSoft),
      ),
      const SizedBox(height: 6),
      Text(
        '"${c.line}"',
        style: AppText.body.copyWith(color: _ink, fontWeight: FontWeight.w600),
      ),
      const SizedBox(height: 4),
      Text('Which idea is this?', style: AppText.smallMuted.copyWith(color: _inkSoft)),
      const SizedBox(height: 8),
      for (final name in choices)
        Padding(
          padding: const EdgeInsets.only(bottom: 6),
          child: OutlinedButton(
            key: ValueKey('quiz-$name'),
            style: OutlinedButton.styleFrom(
              alignment: Alignment.centerLeft,
              side: const BorderSide(color: _ink, width: 1.5),
              foregroundColor: _ink,
              disabledForegroundColor: _picked != null && name == c.name ? AppColors.berry : _inkSoft,
              backgroundColor: _picked != null && name == c.name ? _ink : null,
            ),
            onPressed: _picked == null ? () => setState(() => _picked = name) : null,
            child: Text(name, style: const TextStyle(fontSize: 15, height: 1.5, fontWeight: FontWeight.w700)),
          ),
        ),
      if (_picked != null)
        Text(
          _picked == c.name ? 'Right!' : 'It was ${c.name}.',
          key: const ValueKey('quiz-result'),
          style: AppText.label.copyWith(color: _ink),
        ),
    ],
  );
}

/// A calm circle: breathe in for 4 seconds, out for 6, for one minute.
class BreathingPause extends StatefulWidget {
  const BreathingPause({super.key, required this.onDone});

  final VoidCallback onDone;

  @override
  State<BreathingPause> createState() => _BreathingPauseState();
}

class _BreathingPauseState extends State<BreathingPause> with SingleTickerProviderStateMixin {
  late final _c = AnimationController(vsync: this, duration: const Duration(seconds: 10));
  Timer? _end;

  @override
  void initState() {
    super.initState();
    _c.repeat();
    _end = Timer(const Duration(minutes: 1), widget.onDone);
  }

  @override
  void dispose() {
    _end?.cancel();
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      key: const ValueKey('breathing'),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: _cardTint,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: _cardEdge),
      ),
      child: AnimatedBuilder(
        animation: _c,
        builder: (context, _) {
          final t = _c.value; // 0–0.4 in, 0.4–1 out
          final inhale = t < 0.4;
          final size = inhale
              ? 0.55 + 0.45 * Curves.easeInOut.transform(t / 0.4)
              : 1 - 0.45 * Curves.easeInOut.transform((t - 0.4) / 0.6);
          return Column(
            children: [
              SizedBox(
                height: 120,
                child: Center(
                  child: Container(
                    width: 120 * size,
                    height: 120 * size,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: _ink.withValues(alpha: 0.25),
                      border: Border.all(color: _ink, width: 2),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 8),
              Text(inhale ? 'Breathe in…' : 'Breathe out…', style: AppText.label.copyWith(color: _ink)),
              TextButton(
                style: TextButton.styleFrom(foregroundColor: _ink),
                onPressed: widget.onDone,
                child: const Text('Back to the cards'),
              ),
            ],
          );
        },
      ),
    );
  }
}

// --- the journey -------------------------------------------------------------------------------------

/// A track with a stop for each real step; a small brain travels along it and rests, glowing, on the step
/// now running. Steps before it are ticked.
class WaitJourney extends StatefulWidget {
  const WaitJourney({super.key, required this.stops, required this.current, this.traveller = JourneyTraveller.brain});

  final List<WaitStop> stops;

  /// The step now running (stops before it are done); `stops.length` when all are done.
  final int current;
  final JourneyTraveller traveller;

  @override
  State<WaitJourney> createState() => _WaitJourneyState();
}

enum JourneyTraveller { brain, dot }

/// What travels along the journey everywhere in the app (the owner chooses from the mock-ups).
const kJourneyTraveller = JourneyTraveller.brain;

class _WaitJourneyState extends State<WaitJourney> with TickerProviderStateMixin {
  late final _pulse = AnimationController(vsync: this, duration: const Duration(milliseconds: 1400));

  /// The pink ping around the brain and the pink light heading to the next stop (loops; never a progress fill).
  late final _flow = AnimationController(vsync: this, duration: const Duration(milliseconds: 1800));

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // Respect "remove animations" in the phone's accessibility settings.
    if (MediaQuery.maybeDisableAnimationsOf(context) ?? false) {
      _pulse.stop();
      _flow.stop();
    } else if (!_pulse.isAnimating) {
      _pulse.repeat(reverse: true);
      _flow.repeat();
    }
  }

  @override
  void dispose() {
    _pulse.dispose();
    _flow.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final n = widget.stops.length;
    final at = widget.current.clamp(0, n - 1);
    final done = widget.current >= n;
    const dot = 28.0;
    const traveller = 40.0;
    return Semantics(
      label: done ? 'All steps done' : 'Step ${at + 1} of $n: ${widget.stops[at].label}',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ExcludeSemantics(
            child: SizedBox(
              height: traveller + 8,
              child: LayoutBuilder(
                builder: (context, box) {
                  final w = box.maxWidth - dot;
                  double x(int i) => n == 1 ? 0 : w * i / (n - 1);
                  return Stack(
                    clipBehavior: Clip.none,
                    children: [
                      Positioned(
                        left: dot / 2,
                        right: dot / 2,
                        top: (traveller + 8) / 2 - 2,
                        child: Container(height: 4, color: AppColors.line),
                      ),
                      AnimatedPositioned(
                        duration: const Duration(milliseconds: 700),
                        curve: Curves.easeInOut,
                        left: dot / 2,
                        width: x(at),
                        top: (traveller + 8) / 2 - 2,
                        child: Container(height: 4, color: AppColors.royalPurple),
                      ),
                      for (var i = 0; i < n; i++)
                        Positioned(
                          left: x(i),
                          top: (traveller + 8 - dot) / 2,
                          child: Container(
                            width: dot,
                            height: dot,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              color: i < at || done ? AppColors.royalPurple : AppColors.surface,
                              border: Border.all(color: i <= at ? AppColors.royalPurple : AppColors.line, width: 2),
                            ),
                            child: Icon(
                              i < at || done ? Icons.check_rounded : widget.stops[i].icon,
                              size: 15,
                              color: i < at || done ? Colors.white : AppColors.muted,
                            ),
                          ),
                        ),
                      // The pink light (the lighter logo pink; the cards are berry): from the brain towards the next stop, fading as it gets there, again and again.
                      if (!done && at < n - 1)
                        AnimatedBuilder(
                          animation: _flow,
                          builder: (context, _) {
                            final t = Curves.easeInOut.transform(_flow.value);
                            final from = x(at) + dot / 2;
                            final to = x(at + 1) + dot / 2;
                            return Positioned(
                              left: from + (to - from) * t - 8,
                              top: (traveller + 8) / 2 - 8,
                              child: Opacity(
                                opacity: _flow.value < 0.7
                                    ? 1.0
                                    : ((1 - _flow.value) / 0.3).clamp(0.0, 1.0), // fades only at the stop
                                child: Container(
                                  key: const ValueKey('journey-light'),
                                  width: 16,
                                  height: 16,
                                  decoration: BoxDecoration(
                                    shape: BoxShape.circle,
                                    color: AppColors.brandPink,
                                    boxShadow: [
                                      BoxShadow(
                                        color: AppColors.brandPink.withValues(alpha: 0.7),
                                        blurRadius: 10,
                                        spreadRadius: 3,
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                            );
                          },
                        ),
                      // The ping: a pink ring grows out of the brain and fades.
                      if (!done)
                        AnimatedBuilder(
                          animation: _flow,
                          builder: (context, _) {
                            final size = traveller * (1 + 0.7 * _flow.value);
                            return Positioned(
                              left: x(at) + dot / 2 - size / 2,
                              top: traveller / 2 - size / 2,
                              child: IgnorePointer(
                                child: Container(
                                  key: const ValueKey('journey-ping'),
                                  width: size,
                                  height: size,
                                  decoration: BoxDecoration(
                                    shape: BoxShape.circle,
                                    border: Border.all(
                                      color: AppColors.brandPink.withValues(alpha: 1 - _flow.value),
                                      width: 3.5,
                                    ),
                                  ),
                                ),
                              ),
                            );
                          },
                        ),
                      if (!done)
                        AnimatedPositioned(
                          duration: const Duration(milliseconds: 700),
                          curve: Curves.easeInOut,
                          left: x(at) + dot / 2 - traveller / 2,
                          top: 0,
                          child: AnimatedBuilder(
                            animation: _pulse,
                            builder: (context, child) => Transform.translate(
                              offset: Offset(0, -3 * _pulse.value),
                              child: Container(
                                key: const ValueKey('journey-traveller'),
                                width: traveller,
                                height: traveller,
                                decoration: BoxDecoration(
                                  shape: BoxShape.circle,
                                  color: AppColors.royalPurple,
                                  boxShadow: [
                                    BoxShadow(
                                      color: AppColors.royalPurple.withValues(alpha: 0.25 + 0.3 * _pulse.value),
                                      blurRadius: 8 + 10 * _pulse.value,
                                      spreadRadius: 1 + 3 * _pulse.value,
                                    ),
                                  ],
                                ),
                                child: child,
                              ),
                            ),
                            child: widget.traveller == JourneyTraveller.brain
                                ? const Icon(Icons.psychology_rounded, color: Colors.white, size: 26)
                                : const Center(
                                    child: SizedBox(
                                      width: 12,
                                      height: 12,
                                      child: DecoratedBox(
                                        decoration: BoxDecoration(color: Colors.white, shape: BoxShape.circle),
                                      ),
                                    ),
                                  ),
                          ),
                        ),
                    ],
                  );
                },
              ),
            ),
          ),
          const SizedBox(height: 10),
          Text(done ? 'Done' : 'Step ${at + 1} of $n', key: const ValueKey('journey-step'), style: AppText.caption),
          const SizedBox(height: 2),
          Text(
            done ? 'Ready' : widget.stops[at].label,
            key: const ValueKey('journey-label'),
            style: AppText.sectionTitle,
          ),
        ],
      ),
    );
  }
}

/// The whole wait: journey, an honest time note with a clock, the cards, and (when given) a way to use the
/// rest of the app meanwhile.
class WaitPanel extends StatefulWidget {
  const WaitPanel({
    super.key,
    required this.title,
    required this.stops,
    required this.current,
    required this.timeNote,
    this.onLeave,
    this.leaveLabel = 'Use the app while you wait',
    this.leaveNote = "We'll tell you when it's ready.",
    this.onUseTopic,
    this.showClock = true,
    this.cards = true,
    this.traveller = kJourneyTraveller,
  });

  final String title;
  final List<WaitStop> stops;
  final int current;
  final String timeNote;
  final VoidCallback? onLeave;
  final String leaveLabel;
  final String leaveNote;
  final void Function(String name)? onUseTopic;
  final bool showClock;
  final bool cards;
  final JourneyTraveller traveller;

  @override
  State<WaitPanel> createState() => _WaitPanelState();
}

class _WaitPanelState extends State<WaitPanel> {
  Timer? _ticker;
  int _elapsed = 0;

  @override
  void initState() {
    super.initState();
    if (widget.showClock) {
      _ticker = Timer.periodic(const Duration(seconds: 1), (_) => setState(() => _elapsed++));
    }
  }

  @override
  void dispose() {
    _ticker?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final clock = '${_elapsed ~/ 60}:${(_elapsed % 60).toString().padLeft(2, '0')}';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(widget.title, style: AppText.caption.copyWith(letterSpacing: 0.4)),
        const SizedBox(height: 12),
        WaitJourney(stops: widget.stops, current: widget.current, traveller: widget.traveller),
        const SizedBox(height: 6),
        Text(
          widget.showClock ? '${widget.timeNote} · $clock' : widget.timeNote,
          key: const ValueKey('wait-time'),
          style: AppText.smallMuted.copyWith(fontFeatures: const [FontFeature.tabularFigures()]),
        ),
        if (widget.onLeave != null) ...[
          const SizedBox(height: 12),
          OutlinedButton.icon(
            key: const ValueKey('wait-leave'),
            onPressed: widget.onLeave,
            icon: const Icon(Icons.notifications_active_outlined, size: 18),
            label: Text(widget.leaveLabel),
          ),
          const SizedBox(height: 4),
          Text(widget.leaveNote, textAlign: TextAlign.center, style: AppText.caption),
        ],
        if (widget.cards) ...[const SizedBox(height: 18), ConceptCards(onUseTopic: widget.onUseTopic)],
      ],
    );
  }
}
