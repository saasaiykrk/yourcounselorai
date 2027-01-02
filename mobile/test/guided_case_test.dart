// History shows a past guided consultation in plain words, not the package sent to the AI.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/features/history/guided_case.dart';

const _input = '''[Guided consultation — case collected by the app]
Case type (as identified): Unresolved grief and emotional suppression
<case_snapshot>
{"age": "45", "gender": "Female", "duration": ">1 year", "past_psychiatric_history": "None", "education": {"status": "skipped"}}
</case_snapshot>
<case_text>
Female 45 , holding feelings since lost of father
</case_text>

Further facts from the case-specific questions:
- triggers: Actively avoids reminders of her father.
- maintaining_factors: Avoids expressing emotions.

Case-specific questions and answers:
Q: Are there places she avoids?
A: yes photos or watching old memories

Not known to the clinician: sleep_onset

[App note] <case_snapshot> holds the Case Snapshot the clinician completed in the app; treat it as the clinician's
information.''';

void main() {
  test('a guided case is read into plain parts; the note to the AI is left out', () {
    final g = GuidedCase.parse(_input)!;
    expect(g.caseType, 'Unresolved grief and emotional suppression');
    expect(g.caseText, 'Female 45 , holding feelings since lost of father');
    expect(g.snapshot, [
      ('Age', '45'),
      ('Gender', 'Female'),
      ('Duration', '>1 year'),
      ('Past psychiatric history', 'None'),
      ('Education', 'Skipped'),
    ]);
    expect(g.answers, [
      ('Triggers', 'Actively avoids reminders of her father.'),
      ('Maintaining factors', 'Avoids expressing emotions.'),
    ]);
    expect(g.questions, [('Are there places she avoids?', 'yes photos or watching old memories')]);
    expect(g.notKnown, ['Sleep onset']);
  });

  test('an older guided case (no snapshot) uses its summary and facts', () {
    final g = GuidedCase.parse(
      '[Guided consultation — case collected by the app]\nCase summary: 34F, panic\n\nFacts provided by the clinician:\n'
      '- duration: 3 months\n\nNot asked (report as not provided): risk',
    )!;
    expect(g.caseText, '34F, panic');
    expect(g.answers, [('Duration', '3 months')]);
  });

  test('an ordinary consult is not a guided case', () {
    expect(GuidedCase.parse('A 6 year old boy came'), isNull);
  });

  testWidgets('on screen: no tags, no JSON', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(body: SingleChildScrollView(child: GuidedCaseView(GuidedCase.parse(_input)!))),
      ),
    );
    expect(find.text('Your case'), findsOneWidget);
    expect(find.text('Case Snapshot'), findsOneWidget);
    expect(find.text('Past psychiatric history'), findsOneWidget);
    expect(find.text('Answers to the follow-up questions'), findsOneWidget);
    for (final raw in ['<case_snapshot>', '<case_text>', '{"age"', '[App note]', '[Guided consultation']) {
      expect(find.textContaining(raw), findsNothing, reason: raw);
    }
  });
}
