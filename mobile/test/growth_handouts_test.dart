// Growth Studio step 6: the free guide card on an approved script. Make the guide, see the references to check,
// open the PDF, change this guide's message and go back to the default, and see the server's message (Hindi).
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/api/api_exceptions.dart';
import 'package:your_counselor/core/growth/brand_kit.dart';
import 'package:your_counselor/core/growth/scripts.dart';
import 'package:your_counselor/core/growth/topics.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/consult/report_pdf.dart';
import 'package:your_counselor/features/growth/free_guide_card.dart';

class _Repo extends PreviewGrowthRepository {
  bool hindi = false;
  bool clientDetails = false;
  int made = 0;

  @override
  Future<GrowthHandout> handout(String scriptId, {bool remake = false}) async {
    if (hindi) {
      throw const BillingRefused(
        code: 'language_not_supported',
        message: 'Free guides in Hindi script come in a later update.',
      );
    }
    made++;
    return super.handout(scriptId, remake: remake);
  }

  @override
  Future<GrowthHandout> setHandoutMessage(String id, String message) async {
    if (clientDetails) throw const IdentifiersDetected(['PERSON']);
    return super.setHandoutMessage(id, message);
  }
}

Future<(_Repo, List<String>)> _pump(WidgetTester tester, {bool hindi = false}) async {
  tester.view.physicalSize = const Size(430, 1800) * 3;
  tester.view.devicePixelRatio = 3;
  addTearDown(tester.view.reset);
  final repo = _Repo()..hindi = hindi;
  final s = await repo.approveScript((await repo.createScript(topicId: kPreviewTopics.first.id, language: 'en')).id);
  final exported = <String>[];
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        growthRepositoryProvider.overrideWithValue(repo),
        reportPdfExporterProvider.overrideWithValue((Uint8List bytes, String name) async => exported.add(name)),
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

void main() {
  testWidgets('make the guide, check references, open the PDF', (tester) async {
    final (repo, exported) = await _pump(tester);
    expect(find.byKey(const ValueKey('fg-title')), findsNothing);
    await tester.tap(find.byKey(const ValueKey('fg-make')));
    await tester.pumpAndSettle();
    expect(find.text('Active Listening'), findsOneWidget);
    expect(find.textContaining('3 pages'), findsOneWidget);
    expect(find.byKey(const ValueKey('fg-references')), findsOneWidget);
    expect(find.textContaining('Rogers, C. R.'), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('fg-open')));
    await tester.pumpAndSettle();
    expect(exported, ['LISTEN-free-guide.pdf']);

    await tester.tap(find.byKey(const ValueKey('fg-remake')));
    await tester.pumpAndSettle();
    expect(repo.made, 2);
  });

  testWidgets('change this guide\'s message, then go back to the default', (tester) async {
    final (repo, _) = await _pump(tester);
    await tester.tap(find.byKey(const ValueKey('fg-make')));
    await tester.pumpAndSettle();
    expect(find.text('Your message (your default)'), findsOneWidget);
    expect(find.byKey(const ValueKey('fg-message-reset')), findsNothing);

    await tester.tap(find.byKey(const ValueKey('fg-message-edit')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const ValueKey('fg-message-field')), 'Comment LISTEN for my next guide.');
    await tester.tap(find.byKey(const ValueKey('fg-message-save')));
    await tester.pumpAndSettle();
    expect(find.text('Comment LISTEN for my next guide.'), findsOneWidget);
    expect(find.text('Your message on this guide'), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('fg-message-reset')));
    await tester.pumpAndSettle();
    expect(find.text('Your message (your default)'), findsOneWidget);
    expect(find.text('Comment LISTEN for my next guide.'), findsNothing);

    repo.clientDetails = true;
    await tester.tap(find.byKey(const ValueKey('fg-message-edit')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const ValueKey('fg-message-field')), 'My client Ravi got better.');
    await tester.tap(find.byKey(const ValueKey('fg-message-save')));
    await tester.pumpAndSettle();
    expect(find.textContaining('client details'), findsOneWidget);
  });

  testWidgets('a Hindi script shows the server\'s message', (tester) async {
    await _pump(tester, hindi: true);
    await tester.tap(find.byKey(const ValueKey('fg-make')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('fg-error')), findsOneWidget);
    expect(find.textContaining('Hindi script'), findsOneWidget);
  });
}
