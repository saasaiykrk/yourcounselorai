// Report a problem (owner, 27 Dec 2026): the link under an error opens a sheet that sends the screen, the error, the
// app version and the phone's system, plus an optional note, to /v1/support/tickets. The server adds who they are.
import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:your_counselor/core/api/api_client.dart';
import 'package:your_counselor/core/config.dart';
import 'package:your_counselor/core/providers.dart';
import 'package:your_counselor/core/support/report_problem.dart';
import 'package:your_counselor/core/theme/app_theme.dart';

class _Adapter implements HttpClientAdapter {
  _Adapter(this.status, this.body);

  final int status;
  final Object body;
  final requests = <RequestOptions>[];

  @override
  Future<ResponseBody> fetch(RequestOptions options, Stream<Uint8List>? _, Future<void>? _) async {
    requests.add(options);
    return ResponseBody.fromString(
      jsonEncode(body),
      status,
      headers: {
        Headers.contentTypeHeader: [Headers.jsonContentType],
      },
    );
  }

  @override
  void close({bool force = false}) {}
}

Future<void> _pump(WidgetTester tester, _Adapter adapter) async {
  final dio = Dio(BaseOptions(baseUrl: 'https://api.test'))..httpClientAdapter = adapter;
  final api = ApiClient(
    baseUrl: 'https://api.test',
    token: () async => 'tok',
    timeout: const Duration(seconds: 5),
    dio: dio,
  );
  await tester.pumpWidget(
    ProviderScope(
      overrides: [apiClientProvider.overrideWithValue(api)],
      child: MaterialApp(
        theme: buildAppTheme(),
        home: const Scaffold(
          body: Padding(
            padding: EdgeInsets.all(20),
            child: ReportProblemLink(screen: 'AI scripts: write', error: 'Something went wrong. Please try again.'),
          ),
        ),
      ),
    ),
  );
}

void main() {
  testWidgets('sends the screen, the error, the version and the phone system, then thanks them', (tester) async {
    final adapter = _Adapter(200, {'id': 't1', 'message': 'Thanks. Your report reached our team.'});
    await _pump(tester, adapter);
    await tester.tap(find.byKey(const ValueKey('report-problem')));
    await tester.pumpAndSettle();
    expect(find.text('Where: AI scripts: write'), findsOneWidget);
    expect(find.textContaining('We add your name, email and mobile number'), findsOneWidget);
    await tester.enterText(find.byKey(const ValueKey('report-problem-note')), 'I chose Marathi');
    await tester.tap(find.byKey(const ValueKey('report-problem-send')));
    await tester.pumpAndSettle();

    expect(adapter.requests.single.path, '/v1/support/tickets');
    final body = adapter.requests.single.data as Map<String, dynamic>;
    expect(body['screen'], 'AI scripts: write');
    expect(body['error_message'], 'Something went wrong. Please try again.');
    expect(body['note'], 'I chose Marathi');
    expect(body['app_version'], AppConfig.appVersion);
    expect((body['device'] as String).isNotEmpty, isTrue);
    expect(body.keys, isNot(contains('email')), reason: 'who they are comes from their account on the server');
    expect(find.text('Thanks. Your report reached our team.'), findsOneWidget);
    expect(find.text('Send to support'), findsNothing, reason: 'the sheet closed');
  });

  testWidgets("a note with client details is refused and the sheet stays open", (tester) async {
    final adapter = _Adapter(422, {
      'detail': {
        'error': 'identifiers_detected',
        'message': 'Please leave out names, phone numbers and other details about clients.',
      },
    });
    await _pump(tester, adapter);
    await tester.tap(find.byKey(const ValueKey('report-problem')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('report-problem-send')));
    await tester.pumpAndSettle();
    expect(find.textContaining('Please leave out names'), findsOneWidget);
    expect(find.text('Send to support'), findsOneWidget);
  });
}
