import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'core/auth/auth_service.dart';
import 'core/config.dart';
import 'core/providers.dart';
import 'core/theme/app_theme.dart';
import 'core/widgets/keyboard.dart';
import 'core/web/web_frame.dart';
import 'router.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  AppConfig.validate();
  await initAuthBackend();
  await SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp]);
  runApp(
    ProviderScope(
      retry: noAutomaticRetry,
      child: YourCounselorApp(router: buildRouter()),
    ),
  );
}

class YourCounselorApp extends StatelessWidget {
  const YourCounselorApp({super.key, required this.router});

  final GoRouter router;

  @override
  Widget build(BuildContext context) {
    return MaterialApp.router(
      title: 'YourCounselor',
      debugShowCheckedModeBanner: false,
      theme: buildAppTheme(),
      routerConfig: router,
      builder: (context, child) {
        // Owner, 2 Jan 2027: a tap outside a text box closes the keyboard, on every screen.
        final app = TapOutsideClosesKeyboard(child: child ?? const SizedBox.shrink());
        // The web panel on a wide screen: the app in a centred column, so lines stay readable.
        return kIsWeb ? WebFrame(child: app) : app;
      },
    );
  }
}
