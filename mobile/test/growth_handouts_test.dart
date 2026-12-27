// Growth Studio step 6, free guides v2: the guide card on an approved script. Choose type, look, angle and language
// (regional languages show as coming soon); make the guide; the PDF waits for "My take" to be confirmed; change the
// look and the booking line; see sources to check; the server's message (e.g. a language not yet available).
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/api/api_exceptions.dart';
import 'package:your_counselor/core/growth/brand_kit.dart';
import 'package:your_counselor/core/growth/scripts.dart';
import 'package:your_counselor/core/growth/topics.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/consult/report_pdf.dart';
import 'package:your_counselor/features/growth/free_guide_card.dart';
import 'package:your_counselor/features/growth/guide_pdf.dart';

class _Repo extends PreviewGrowthRepository {
  bool refuse = false;
  bool dropConnection = false; // the server saves the guide, but the reply never reaches the phone
  bool clientDetails = false;
  final made = <Map<String, Object?>>[];

  @override
  Future<GrowthHandout> handout(
    String scriptId, {
    bool remake = false,
    String? type,
    String? look,
    String? angle,
    String? language,
  }) async {
    if (refuse) {
      throw const BillingRefused(code: 'language_not_supported', message: 'Guides in Tamil come later.');
    }
    made.add({'remake': remake, 'type': type, 'look': look, 'angle': angle, 'language': language});
    final g = await super.handout(scriptId, remake: remake, type: type, look: look, angle: angle, language: language);
    if (dropConnection) throw const NetworkProblem(timedOut: true);
    return g;
  }

  @override
  Future<GrowthHandout> setHandoutTake(String id, String text) async {
    if (clientDetails) throw const IdentifiersDetected(['PERSON']);
    return super.setHandoutTake(id, text);
  }
}

Future<(_Repo, List<String>)> _pump(
  WidgetTester tester, {
  List<Override> extra = const [],
  String language = 'en',
}) async {
  tester.view.physicalSize = const Size(430, 2600) * 3;
  tester.view.devicePixelRatio = 3;
  addTearDown(tester.view.reset);
  final repo = _Repo();
  final s = await repo.approveScript(
    (await repo.createScript(topicId: kPreviewTopics.first.id, language: language)).id,
  );
  final exported = <String>[];
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        growthRepositoryProvider.overrideWithValue(repo),
        reportPdfExporterProvider.overrideWithValue((Uint8List bytes, String name) async => exported.add(name)),
        ...extra,
      ],
      child: MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(child: FreeGuideCard(script: s)),
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
  return (repo, exported);
}

Future<void> _pick(WidgetTester tester, String key, String item) async {
  await tester.tap(find.byKey(ValueKey(key)));
  await tester.pumpAndSettle();
  await tester.tap(find.text(item).last);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('my own script: a guide needs its comment keyword first', (tester) async {
    tester.view.physicalSize = const Size(430, 1600) * 3;
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
    final repo = _Repo();
    Future<void> show(String keyword) async {
      final s = GrowthScript.fromJson({
        ...previewScriptJson('own-$keyword', 'OWN-000', status: 'approved'),
        'own': true,
        'keyword': keyword,
      });
      await tester.pumpWidget(
        ProviderScope(
          key: UniqueKey(),
          overrides: [growthRepositoryProvider.overrideWithValue(repo)],
          child: MaterialApp(
            home: Scaffold(
              body: SingleChildScrollView(child: FreeGuideCard(script: s)),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
    }

    await show('');
    expect(find.byKey(const ValueKey('fg-keyword-first')), findsOneWidget);
    expect(find.byKey(const ValueKey('fg-make')), findsNothing);
    await show('SUNDAY');
    expect(find.byKey(const ValueKey('fg-make')), findsOneWidget, reason: 'own scripts get free guides too');
    expect(find.textContaining('main points of your own script'), findsOneWidget);
  });

  testWidgets('an approved own script gets its keyword right on the guide card', (tester) async {
    // Owner, 26 Dec 2026: an approved script can't be edited, so the keyword is added here; then the guide opens.
    tester.view.physicalSize = const Size(430, 1600) * 3;
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
    final repo = _Repo();
    final draft = await repo.saveOwnScript(title: 'Sunday blues', text: 'One.\n\nTwo.');
    var script = await repo.approveScript(draft.id);
    expect(script.keyword, isEmpty);
    Widget card() => ProviderScope(
      overrides: [growthRepositoryProvider.overrideWithValue(repo)],
      child: MaterialApp(
        home: Scaffold(
          body: StatefulBuilder(
            builder: (context, setState) => SingleChildScrollView(
              child: FreeGuideCard(script: script, onScript: (s) => setState(() => script = s)),
            ),
          ),
        ),
      ),
    );
    await tester.pumpWidget(card());
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const ValueKey('fg-keyword')), 'ab');
    await tester.tap(find.byKey(const ValueKey('fg-keyword-save')));
    await tester.pumpAndSettle();
    expect(find.textContaining('3 to 10 letters'), findsOneWidget);
    await tester.enterText(find.byKey(const ValueKey('fg-keyword')), 'calm');
    await tester.tap(find.byKey(const ValueKey('fg-keyword-save')));
    await tester.pumpAndSettle();
    expect((script.keyword, script.approved), ('CALM', true));
    expect(find.byKey(const ValueKey('fg-keyword-first')), findsNothing);
    expect(find.byKey(const ValueKey('fg-make')), findsOneWidget);
    expect(find.textContaining('comment "CALM"'), findsOneWidget);
  });

  for (final code in ['mr', 'de']) {
    testWidgets('a script in $code gets its guide in $code, and English can be chosen', (tester) async {
      // Owner, 27 Dec 2026: "I made 2 scripts in Marathi… the PDF is in English only."
      final (repo, _) = await _pump(tester, language: code);
      await tester.tap(find.byKey(const ValueKey('fg-make')));
      await tester.pumpAndSettle();
      expect(repo.made.single['language'], code);
    });
  }

  testWidgets('the connection drops but the guide was made: the app waits for it, no error', (tester) async {
    // Owner, 27 Dec 2026: "it said couldn't reach YourCounselor, but the PDF was ready".
    final (repo, _) = await _pump(tester);
    repo.dropConnection = true;
    await tester.tap(find.byKey(const ValueKey('fg-make')));
    await tester.pump();
    await tester.pump();
    expect(find.byKey(const ValueKey('fg-waiting')), findsOneWidget);
    await tester.pump(const Duration(seconds: 11));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('fg-title')), findsOneWidget);
    expect(find.textContaining("Couldn't reach"), findsNothing);
    expect(repo.made, hasLength(1), reason: 'made once, never twice');
  });

  testWidgets('choose, make, confirm My take, then open the PDF', (tester) async {
    final (repo, exported) = await _pump(tester);
    expect(find.byKey(const ValueKey('fg-make')), findsOneWidget, reason: 'one button, suggested settings');
    await tester.tap(find.text('Change style (optional)'));
    await tester.pumpAndSettle();
    await _pick(tester, 'fg-type', 'What-to-say cards');
    await _pick(tester, 'fg-look', 'Soft calm');
    await _pick(tester, 'fg-angle', 'Story first');
    await _pick(tester, 'fg-language', 'Hinglish');
    await tester.tap(find.byKey(const ValueKey('fg-make')));
    await tester.pumpAndSettle();
    expect(repo.made.single, {
      'remake': false,
      'type': 'say_cards',
      'look': 'calm',
      'angle': 'story',
      'language': 'hinglish',
    });
    expect(find.byKey(const ValueKey('fg-title')), findsOneWidget);
    expect(find.textContaining('What-to-say cards · Hinglish · 2 pages'), findsOneWidget);
    expect(find.text('My take (in your words; edit it if you like)'), findsOneWidget);
    expect(
      tester.widget<OutlinedButton>(find.byKey(const ValueKey('fg-open'))).onPressed,
      isNotNull,
      reason: 'no My take step: the PDF is ready at once',
    );
    expect(find.byKey(const ValueKey('fg-references')), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('fg-take-edit')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const ValueKey('fg-text-field')), 'I see this every week. Start small.');
    await tester.tap(find.byKey(const ValueKey('fg-text-save')));
    await tester.pumpAndSettle();
    expect(find.text('I see this every week. Start small.'), findsOneWidget);

    // First open: read the note and agree (once per guide); "Not now" opens nothing.
    await tester.tap(find.byKey(const ValueKey('fg-open')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('guide-agree-dialog')), findsOneWidget);
    expect(find.textContaining('you are responsible for every word'), findsOneWidget);
    await tester.tap(find.text('Not now'));
    await tester.pumpAndSettle();
    expect(exported, isEmpty);
    await tester.tap(find.byKey(const ValueKey('fg-open')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('guide-agree')));
    await tester.pumpAndSettle();
    expect(exported, ['LISTEN-free-guide.pdf']);
    // Agreed once: the next open goes straight to the PDF.
    await tester.tap(find.byKey(const ValueKey('fg-open')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('guide-agree-dialog')), findsNothing);
    expect(exported, ['LISTEN-free-guide.pdf', 'LISTEN-free-guide.pdf']);
  });

  testWidgets('share the PDF with a message: the keyword reply, changeable for this share', (tester) async {
    final sent = <(String, String)>[];
    await _pump(
      tester,
      extra: [guideFileSharerProvider.overrideWithValue((bytes, name, message) async => sent.add((name, message)))],
    );
    await tester.tap(find.byKey(const ValueKey('fg-make')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('fg-share')));
    await tester.tap(find.byKey(const ValueKey('fg-share')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('guide-agree')));
    await tester.pumpAndSettle();
    final box = tester.widget<TextField>(find.byKey(const ValueKey('share-message')));
    expect(box.controller!.text, isNotEmpty, reason: "the script's keyword reply, or a thank-you");
    await tester.enterText(find.byKey(const ValueKey('share-message')), 'Thank you for replying. Please find the PDF.');
    await tester.tap(find.byKey(const ValueKey('share-message-go')));
    await tester.pumpAndSettle();
    expect(sent, [('LISTEN-free-guide.pdf', 'Thank you for replying. Please find the PDF.')]);
  });

  testWidgets('look and booking line change without a new guide; client details refused', (tester) async {
    final (repo, _) = await _pump(tester);
    await tester.tap(find.byKey(const ValueKey('fg-make')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('fg-look-bold')));
    await tester.pumpAndSettle();
    expect(tester.widget<ChoiceChip>(find.byKey(const ValueKey('fg-look-bold'))).selected, isTrue);
    expect(repo.made, hasLength(1), reason: 'no new guide for a look');

    await tester.tap(find.byKey(const ValueKey('fg-message-edit')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const ValueKey('fg-text-field')), 'Comment LISTEN for my next guide.');
    await tester.tap(find.byKey(const ValueKey('fg-text-save')));
    await tester.pumpAndSettle();
    expect(find.text('Comment LISTEN for my next guide.'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('fg-message-reset')));
    await tester.pumpAndSettle();
    expect(find.text('Booking box line (your default)'), findsOneWidget);

    repo.clientDetails = true;
    await tester.tap(find.byKey(const ValueKey('fg-take-edit')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('fg-text-save')));
    await tester.pumpAndSettle();
    expect(find.textContaining('client details'), findsOneWidget);
  });

  testWidgets('the language list: the script\'s language, English and the Brand Kit\'s; the server message is shown', (
    tester,
  ) async {
    final (repo, _) = await _pump(tester, language: 'mr');
    await tester.tap(find.text('Change style (optional)'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('fg-language')));
    await tester.pumpAndSettle();
    expect(find.text('Marathi'), findsWidgets);
    expect(find.text('Tamil'), findsNothing, reason: 'not their script\'s language nor in their Brand Kit');
    expect(find.textContaining('coming soon'), findsNothing);
    await tester.tap(find.text('English').last);
    await tester.pumpAndSettle();
    repo.refuse = true;
    await tester.tap(find.byKey(const ValueKey('fg-make')));
    await tester.pumpAndSettle();
    expect(find.text('Guides in Tamil come later.'), findsOneWidget);
  });
}
