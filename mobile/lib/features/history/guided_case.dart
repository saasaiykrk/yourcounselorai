import 'dart:convert';

import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';

/// A guided consultation's saved input (the compact case the report was written from) in plain words for History:
/// the case type, the clinician's own case text, the Case Snapshot as a table, and the answers to the follow-up
/// questions. Display only: the saved text is not changed, and none of the report is in it.
class GuidedCase {
  const GuidedCase({
    required this.caseType,
    required this.caseText,
    required this.snapshot,
    required this.answers,
    required this.questions,
    required this.notKnown,
  });

  static const label = '[Guided consultation — case collected by the app]';

  final String? caseType;
  final String caseText;
  final List<(String, String)> snapshot;
  final List<(String, String)> answers;
  final List<(String, String)> questions;
  final List<String> notKnown;

  /// Null when [input] is not a guided consultation's case (an ordinary consult is shown as it is).
  static GuidedCase? parse(String input) {
    if (!input.startsWith(label)) return null;
    final lines = input.split('\n');
    String? caseType;
    var caseText = '';
    final snapshot = <(String, String)>[];
    final answers = <(String, String)>[];
    final questions = <(String, String)>[];
    final notKnown = <String>[];
    String? question;
    var section = '';
    for (var i = 1; i < lines.length; i++) {
      final l = lines[i].trim();
      if (l.startsWith('[App note]')) break; // the note to the AI is not the clinician's
      if (l.startsWith('Case type (as identified): ')) {
        caseType = l.substring('Case type (as identified): '.length).trim();
      } else if (l.startsWith('Case summary: ')) {
        final s = l.substring('Case summary: '.length).trim();
        if (s != '(not provided)') caseText = s;
      } else if (l == '<case_snapshot>') {
        final json = StringBuffer();
        while (++i < lines.length && lines[i].trim() != '</case_snapshot>') {
          json.writeln(lines[i]);
        }
        snapshot.addAll(_snapshotRows(json.toString()));
      } else if (l == '<case_text>') {
        final text = <String>[];
        while (++i < lines.length && lines[i].trim() != '</case_text>') {
          text.add(lines[i]);
        }
        caseText = text.join('\n').trim();
      } else if (l.startsWith('Further facts') || l.startsWith('Facts provided')) {
        section = 'facts';
      } else if (l.endsWith('questions and answers:')) {
        section = 'qa';
      } else if (l.startsWith('Not known to the clinician: ')) {
        notKnown.addAll(_list(l.substring('Not known to the clinician: '.length)));
      } else if (l.startsWith('Not asked (report as not provided): ')) {
        continue;
      } else if (section == 'facts' && l.startsWith('- ') && l != '- (none)') {
        final at = l.indexOf(': ');
        if (at > 2) answers.add((_words(l.substring(2, at)), l.substring(at + 2).trim()));
      } else if (section == 'qa' && l.startsWith('Q: ')) {
        question = l.substring(3).trim();
      } else if (section == 'qa' && l.startsWith('A: ')) {
        questions.add((question ?? '', l.substring(3).trim()));
        question = null;
      } else if (section == 'qa' && l.startsWith('Additional information: ')) {
        questions.add(('Additional information', l.substring('Additional information: '.length).trim()));
      }
    }
    return GuidedCase(
      caseType: caseType,
      caseText: caseText,
      snapshot: snapshot,
      answers: answers,
      questions: questions,
      notKnown: notKnown,
    );
  }

  static List<(String, String)> _snapshotRows(String json) {
    try {
      final map = jsonDecode(json);
      if (map is! Map) return const [];
      return [
        for (final e in map.entries)
          (_words('${e.key}'), e.value is Map ? _status('${(e.value as Map)['status'] ?? ''}') : '${e.value}'),
      ];
    } catch (_) {
      return const [];
    }
  }

  static String _status(String s) => switch (s) {
    'skipped' => 'Skipped',
    'not_yet_asked' => 'Not yet asked',
    'not_known' => 'Not known',
    'not_applicable' => 'Not applicable',
    _ => _words(s),
  };

  static List<String> _list(String s) => [
    for (final p in s.split(','))
      if (p.trim().isNotEmpty) _words(p.trim()),
  ];

  /// "past_psychiatric_history" → "Past psychiatric history".
  static String _words(String key) {
    final w = key.replaceAll('_', ' ').trim();
    return w.isEmpty ? w : w[0].toUpperCase() + w.substring(1);
  }
}

/// [GuidedCase] on screen, in the History card where the raw input used to be.
class GuidedCaseView extends StatelessWidget {
  const GuidedCaseView(this.g, {super.key});

  final GuidedCase g;

  @override
  Widget build(BuildContext context) {
    Widget heading(String t) => Padding(
      padding: const EdgeInsets.only(top: 14, bottom: 6),
      child: Text(t, style: AppText.overline),
    );
    Widget row(String k, String v) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(flex: 2, child: Text(k, style: AppText.smallMuted)),
          const SizedBox(width: 10),
          Expanded(flex: 3, child: SelectableText(v, style: AppText.small)),
        ],
      ),
    );
    return Column(
      key: const ValueKey('guided-case'),
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (g.caseType != null && g.caseType!.isNotEmpty) ...[
          const Text('Case identified', style: AppText.overline),
          const SizedBox(height: 4),
          SelectableText(g.caseType!, style: AppText.small.copyWith(fontWeight: FontWeight.w700)),
        ],
        if (g.caseText.isNotEmpty) ...[heading('Your case'), SelectableText(g.caseText, style: AppText.small)],
        if (g.snapshot.isNotEmpty) ...[heading('Case Snapshot'), for (final (k, v) in g.snapshot) row(k, v)],
        if (g.answers.isNotEmpty || g.questions.isNotEmpty) ...[
          heading('Answers to the follow-up questions'),
          for (final (k, v) in g.answers) row(k, v),
          for (final (q, a) in g.questions)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (q.isNotEmpty) Text(q, style: AppText.smallMuted),
                  SelectableText(a, style: AppText.small),
                ],
              ),
            ),
        ],
        if (g.notKnown.isNotEmpty) ...[heading('Not known'), Text(g.notKnown.join(', '), style: AppText.small)],
      ],
    );
  }
}
