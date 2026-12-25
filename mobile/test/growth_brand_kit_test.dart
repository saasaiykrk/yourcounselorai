// Growth Studio step 1: the Brand Kit wizard saves each page, uploads the photo, shows the live preview and the
// contrast warning, shows the server's refusal, and the home card says what is still missing.
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/api/api_exceptions.dart';
import 'package:your_counselor/core/growth/brand_kit.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/features/growth/brand_kit_screen.dart';
import 'package:your_counselor/features/growth/growth_home_screen.dart';

// A real 1×1 PNG (the preview decodes it).
final _png = base64Decode(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
);

/// The preview repository, plus the server's refusal of promise-like offers.
class _Repo extends PreviewGrowthRepository {
  final saves = <Map<String, dynamic>>[];

  @override
  Future<BrandKit> saveBrandKit(Map<String, dynamic> changes) async {
    saves.add(Map.of(changes));
    if ('${changes['offer']}'.toLowerCase().contains('cure')) {
      throw const BillingRefused(
        code: 'invalid',
        message: 'Offer: no promises about results (such as "cure", "guaranteed" or "100%").',
      );
    }
    return super.saveBrandKit(changes);
  }
}

Future<_Repo> _pump(WidgetTester tester, Widget home) async {
  tester.view.physicalSize = const Size(430, 1400) * 3;
  tester.view.devicePixelRatio = 3;
  addTearDown(tester.view.reset);
  final repo = _Repo();
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        growthRepositoryProvider.overrideWithValue(repo),
        growthImagePickerProvider.overrideWithValue(() async => _png),
      ],
      child: MaterialApp(home: home),
    ),
  );
  await tester.pumpAndSettle();
  return repo;
}

Future<void> _type(WidgetTester tester, String field, String text) async {
  await tester.enterText(find.byKey(ValueKey('bk-$field')), text);
  await tester.pump();
}

Future<void> _next(WidgetTester tester) async {
  FocusManager.instance.primaryFocus?.unfocus();
  await tester.pump();
  await tester.tap(find.byKey(const ValueKey('bk-next')));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('the four pages save as you go and the kit becomes complete', (tester) async {
    final repo = await _pump(
      tester,
      Builder(
        builder: (context) => Scaffold(
          body: TextButton(
            onPressed: () =>
                Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const BrandKitScreen())),
            child: const Text('open'),
          ),
        ),
      ),
    );
    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();

    // You
    expect(find.text('Brand Kit · You'), findsOneWidget);
    await _type(tester, 'display_name', 'Meera Shah');
    await _type(tester, 'qualification', 'M.A. Clinical Psychology');
    await _type(tester, 'city', 'Pune');
    for (final id in ['relationship', 'counselling', 'career', 'school']) {
      await tester.tap(find.byKey(ValueKey('bk-chip-$id')));
      await tester.pump();
    }
    await tester.tap(find.byKey(const ValueKey('bk-chip-en')));
    await _next(tester);
    expect(repo.saves.last['specialties'], ['relationship', 'counselling', 'career'], reason: 'at most 3');
    expect(repo.saves.last['display_name'], 'Meera Shah');
    expect(repo.saves.last['country'], 'IN', reason: 'India unless they choose another country');

    // Look: photo, a light colour warns, a preset fixes it; the preview follows.
    expect(find.text('Brand Kit · Look'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('bk-photo')));
    await tester.pumpAndSettle();
    expect(await repo.image('photo'), _png);
    await _type(tester, 'colour_primary', '#F5E663');
    expect(find.byKey(const ValueKey('bk-contrast')), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('bk-preset-Deep teal')));
    await tester.pump();
    expect(find.byKey(const ValueKey('bk-contrast')), findsNothing);
    expect(find.byKey(const ValueKey('brand-preview')), findsOneWidget);
    expect(find.text('Meera Shah'), findsWidgets);
    await _next(tester);
    expect(repo.saves.last, {'colour_primary': '#0F5F63', 'colour_accent': '#F2A65A'});

    // Contact
    expect(find.text('Brand Kit · Contact'), findsOneWidget);
    await tester.enterText(find.byKey(const ValueKey('bk-whatsapp')), '98765 43210');
    await _type(tester, 'instagram_handle', 'meera.shah');
    await _next(tester);
    expect(repo.saves.last['whatsapp'], '+919876543210');

    // Voice: a promise is refused with the server's words; a plain offer saves and closes the wizard.
    expect(find.text('Brand Kit · Voice'), findsOneWidget);
    await _type(tester, 'offer', 'Cure your anxiety');
    await tester.tap(find.byKey(const ValueKey('bk-tone-warm')));
    await _next(tester);
    expect(find.byKey(const ValueKey('bk-error')), findsOneWidget);
    expect(find.text('Brand Kit · Voice'), findsOneWidget, reason: 'stays on the page');
    await _type(tester, 'offer', 'Free 15-minute discovery call');
    await tester.enterText(find.byKey(const ValueKey('bk-never-say')), 'cure, crazy');
    // Free guides: branding, series name, the booking line and a paid session.
    Future<void> tapKey(String key) async {
      await tester.scrollUntilVisible(find.byKey(ValueKey(key)), 200, scrollable: find.byType(Scrollable).first);
      await tester.tap(find.byKey(ValueKey(key)));
      await tester.pumpAndSettle();
    }

    await tapKey('bk-branding-mixed');
    await tester.scrollUntilVisible(
      find.byKey(const ValueKey('bk-series_name')),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await _type(tester, 'series_name', 'Calm Notes by Meera');
    await _type(tester, 'guide_message', "Feeling burnt out? Let's talk it through.");
    await tapKey('bk-session-paid');
    await tester.scrollUntilVisible(
      find.byKey(const ValueKey('bk-session-price')),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.enterText(find.byKey(const ValueKey('bk-session-price')), '₹500');
    await tester.enterText(find.byKey(const ValueKey('bk-session-minutes')), '20');
    await tapKey('bk-mode-both');
    await _next(tester);
    expect(repo.saves.last['never_say'], ['cure', 'crazy']);
    expect(
      {
        for (final k in [
          'pdf_branding',
          'series_name',
          'guide_message',
          'session_kind',
          'session_minutes',
          'session_price',
          'session_mode',
        ])
          k: repo.saves.last[k],
      },
      {
        'pdf_branding': 'mixed',
        'series_name': 'Calm Notes by Meera',
        'guide_message': "Feeling burnt out? Let's talk it through.",
        'session_kind': 'paid',
        'session_minutes': 20,
        'session_price': 500,
        'session_mode': 'both',
      },
    );
    expect(find.text('open'), findsOneWidget, reason: 'back where it was opened');
    expect(find.text('Brand Kit saved. Everything you make will use it.'), findsOneWidget);
    expect((await repo.brandKit()).complete, isTrue);
  });

  testWidgets('the country where they practise is saved (crisis lines follow it)', (tester) async {
    final repo = await _pump(tester, const BrandKitScreen());
    await tester.ensureVisible(find.byKey(const ValueKey('kit-country')));
    await tester.tap(find.byKey(const ValueKey('kit-country')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('United Kingdom').last);
    await tester.pumpAndSettle();
    await _type(tester, 'display_name', 'Meera Shah');
    await _type(tester, 'qualification', 'M.A. Clinical Psychology');
    await _type(tester, 'city', 'London');
    await tester.tap(find.byKey(const ValueKey('bk-chip-relationship')));
    await tester.tap(find.byKey(const ValueKey('bk-chip-en')));
    await tester.pump();
    await _next(tester);
    expect(repo.saves.last['country'], 'GB');
  });

  testWidgets('empty required fields turn red and the page waits (owner, 25 Dec 2026)', (tester) async {
    final repo = await _pump(tester, const BrandKitScreen());
    await tester.pumpAndSettle();
    final before = repo.saves.length;
    await _type(tester, 'display_name', 'Meera Shah');
    await _next(tester);
    expect(find.text('Brand Kit · You'), findsOneWidget, reason: 'does not move on');
    expect(repo.saves.length, before, reason: 'nothing half-done is sent');
    expect(find.textContaining('Please fill the fields marked in red'), findsOneWidget);
    expect(find.text('Required: please fill this in'), findsWidgets);
    expect(find.byKey(const ValueKey('bk-need-specialties')), findsOneWidget);
    await _type(tester, 'qualification', 'M.A. Clinical Psychology');
    await _type(tester, 'city', 'Pune');
    await tester.tap(find.byKey(const ValueKey('bk-chip-counselling')));
    await tester.tap(find.byKey(const ValueKey('bk-chip-en')));
    await tester.pump();
    await tester.pumpAndSettle(); // the red fades out
    expect(find.text('Required: please fill this in'), findsNothing, reason: 'red goes once filled');
    await _next(tester);
    expect(find.text('Brand Kit · Look'), findsOneWidget);
  });

  testWidgets('the home card says what is still missing', (tester) async {
    final repo = await _pump(tester, const GrowthHomeScreen());
    expect(find.text('Set up Brand Kit'), findsOneWidget);
    await repo.saveBrandKit({'display_name': 'Meera Shah', 'city': 'Pune'});
    final container = ProviderScope.containerOf(tester.element(find.byType(GrowthHomeScreen)));
    container.invalidate(brandKitProvider);
    await tester.pumpAndSettle();
    expect(find.textContaining('Still needed: Qualification, Specialties'), findsOneWidget);
    expect(find.text('Continue'), findsOneWidget);
    // Owner, 25 Dec 2026: one clear start with two paths, each with its cost; locked until the kit is complete.
    expect(find.text('Make a reel'), findsOneWidget);
    expect(find.text('Do it with AI'), findsOneWidget);
    expect(find.text("I'll write it myself"), findsOneWidget);
    expect(find.textContaining('1 credit'), findsOneWidget);
    expect(find.text('Paste or type your own words. Free.'), findsOneWidget);
    expect(
      tester
          .widget<ListTile>(
            find.descendant(of: find.byKey(const ValueKey('growth-topics')), matching: find.byType(ListTile)),
          )
          .enabled,
      isFalse,
    );
    expect(find.text('Coming next'), findsNothing);
  });

  test('contrast matches the server', () {
    expect(contrastWithWhite('#6A11BA'), closeTo(8.74, 0.01));
    expect(contrastWithWhite('#F5E663'), lessThan(4.5));
  });
}
