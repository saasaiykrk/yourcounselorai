// "Post texts" of an approved own script (owner, 26 Dec 2026): written by hand and saved (free); the spoken words
// stay; AI is optional.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/growth/brand_kit.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/growth/post_texts_card.dart';

void main() {
  testWidgets('an approved own script gets its caption, pinned comment and keyword reply', (tester) async {
    tester.view.physicalSize = const Size(430, 1600) * 3;
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
    final repo = PreviewGrowthRepository();
    final draft = await repo.saveOwnScript(title: 'Sunday blues', text: 'One.\n\nTwo.');
    var script = await repo.approveScript(draft.id);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [growthRepositoryProvider.overrideWithValue(repo)],
        child: MaterialApp(
          home: Scaffold(
            body: StatefulBuilder(
              builder: (context, setState) => SingleChildScrollView(
                child: PostTextsCard(script: script, onScript: (s) => setState(() => script = s)),
              ),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('write them yourself, free'), findsOneWidget);
    expect(find.text('Or write these with AI (optional)'), findsOneWidget, reason: 'plans off: no credit shown');
    await tester.enterText(find.byKey(const ValueKey('pt-caption')), 'Sunday feels heavy?\nComment CALM.');
    await tester.enterText(find.byKey(const ValueKey('pt-pinned')), 'Comment CALM for the guide.');
    await tester.enterText(find.byKey(const ValueKey('pt-dm')), 'Thank you for replying. Please find the PDF.');
    await tester.tap(find.byKey(const ValueKey('pt-save')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('pt-done')), findsOneWidget);
    expect(script.captionText, 'Sunday feels heavy?\n\nComment CALM.');
    expect(script.script['dm_reply'], 'Thank you for replying. Please find the PDF.');
    expect(script.script['pinned_comment'], 'Comment CALM for the guide.');
    expect([for (final b in script.beats) b['spoken']], ['One.', 'Two.'], reason: 'the spoken words stay');
    expect(script.approved, isTrue);
  });
}
