// Counsellors outside India (owner, 28 Dec 2026): the country's crisis numbers on the clinical card and the report,
// the counsellor's own numbers, and the Indian-law note before Consult and AI-Guided Case Taking.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/api/api_models.dart';
import 'package:your_counselor/core/auth/auth_service.dart';
import 'package:your_counselor/core/content/safety_content.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/core/widgets/safety_widgets.dart';
import 'package:your_counselor/features/consult/report_pdf.dart';
import 'package:your_counselor/main.dart';
import 'package:your_counselor/router.dart';

CrisisCard _card(
  String source, {
  String country = 'AE',
  String? name,
  List<Map> lines = const [],
  List<Map> own = const [],
}) => CrisisCard.fromJson({'source': source, 'country': country, 'country_name': name, 'lines': lines, 'own': own});

final _uae = _card(
  'listed',
  name: 'United Arab Emirates',
  lines: [
    {'service': 'Emergency', 'number': '999'},
    {'service': 'National mental support line', 'number': '800 4673'},
  ],
);

Me _me({String country = 'AE', CrisisCard? crisis}) => Me.fromJson({
  'verification_status': 'verified',
  'level': 'L2',
  'role': 'psychologist',
  'country': country,
  'features': {'consultation': true, 'unlocked': <String>[]},
}).copyCrisis(crisis);

extension on Me {
  Me copyCrisis(CrisisCard? c) => Me(
    verificationStatus: verificationStatus,
    level: level,
    role: role,
    country: country,
    guidedConsultation: guidedConsultation,
    unlocked: unlocked,
    crisis: c,
  );
}

Future<void> _pumpCard(WidgetTester tester, CrisisCard? card) => tester.pumpWidget(
  ProviderScope(
    overrides: [meProvider.overrideWith((_) async => _me())],
    child: MaterialApp(
      home: Scaffold(
        body: SingleChildScrollView(child: CrisisNumbersCard(card: card)),
      ),
    ),
  ),
);

void main() {
  testWidgets("a counsellor in the UAE sees the UAE's numbers, not India's", (tester) async {
    await _pumpCard(tester, _uae);
    expect(find.text('999'), findsOneWidget);
    expect(find.text('800 4673'), findsOneWidget);
    expect(find.text('14416'), findsNothing);
    expect(find.textContaining('United Arab Emirates'), findsOneWidget);
  });

  testWidgets('India, or no card yet, shows the clinical register', (tester) async {
    for (final card in [null, _card('india', country: 'IN')]) {
      await _pumpCard(tester, card);
      for (final l in kCrisisLines) {
        expect(find.text(l.number), findsOneWidget);
      }
    }
  });

  testWidgets("a country we have no numbers for: 'call your local emergency number', never India's", (tester) async {
    await _pumpCard(tester, _card('unlisted', country: 'JP'));
    expect(find.byKey(const ValueKey('crisis-local-emergency')), findsOneWidget);
    expect(find.text('14416'), findsNothing);
    expect(find.text('112'), findsNothing);
  });

  testWidgets('own numbers are shown, marked as not checked by us', (tester) async {
    await _pumpCard(
      tester,
      _card(
        'unlisted',
        country: 'JP',
        own: [
          {'service': 'Local clinic line', 'number': '03 1234 5678'},
        ],
      ),
    );
    expect(find.text('Added by you, not checked by YourCounselor'), findsOneWidget);
    expect(find.text('03 1234 5678'), findsOneWidget);
  });

  test("the report's emergency line follows the counsellor's country", () {
    expect(reportCrisisLine(null), contains('(India)'));
    expect(reportCrisisLine(null), contains('14416'));
    final uae = reportCrisisLine(_uae);
    expect(uae, contains('(United Arab Emirates): Emergency 999 · National mental support line 800 4673'));
    expect(uae, isNot(contains('14416')));
    final jp = reportCrisisLine(
      _card(
        'unlisted',
        country: 'JP',
        own: [
          {'service': 'Clinic', 'number': '03 1234 5678'},
        ],
      ),
    );
    expect(jp, startsWith('In an emergency: call your local emergency number.'));
    expect(jp, contains('Added by you, not checked by YourCounselor: Clinic 03 1234 5678'));
    expect(jp, isNot(contains('14416')));
  });

  Future<void> pumpApp(WidgetTester tester, Me me, String at, {List<List<CrisisNumber>>? saved}) async {
    final auth = DevAuthService('dev-L2');
    await auth.verifyCode('a@b.c', '123456');
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          authServiceProvider.overrideWithValue(auth),
          meProvider.overrideWith((_) async => me),
          if (saved != null) saveOwnCrisisLinesProvider.overrideWithValue((lines) async => saved.add(lines)),
        ],
        child: YourCounselorApp(router: buildRouter(initialLocation: at)),
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets('outside India the consult screen carries the Indian-law note', (tester) async {
    await pumpApp(tester, _me(crisis: _uae), '/consult');
    expect(find.text(kIndianLawNote), findsOneWidget);
  });

  testWidgets('in India the consult screen has no such note', (tester) async {
    await pumpApp(tester, _me(country: 'IN'), '/consult');
    expect(find.text(kIndianLawNote), findsNothing);
  });

  testWidgets('My local crisis numbers: add one and save', (tester) async {
    final saved = <List<CrisisNumber>>[];
    await pumpApp(tester, _me(crisis: _uae), '/safety/mine', saved: saved);
    await tester.enterText(find.byKey(const ValueKey('own-crisis-service-0')), 'Local clinic line');
    await tester.enterText(find.byKey(const ValueKey('own-crisis-number-0')), '04 123 4567');
    await tester.tap(find.byKey(const ValueKey('own-crisis-save')));
    await tester.pumpAndSettle();
    expect(saved.single, [(service: 'Local clinic line', number: '04 123 4567')]);
  });
}
