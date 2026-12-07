import 'package:flutter/material.dart';

import '../theme/app_colors.dart';

/// The web panel on a wide screen: the whole app in a centred column of at most [maxWidth], so screens made
/// for a phone keep readable line lengths. Screens inside see the column's width as the screen width.
class WebFrame extends StatelessWidget {
  const WebFrame({super.key, required this.child});

  final Widget child;

  static const maxWidth = 1040.0;

  @override
  Widget build(BuildContext context) {
    final media = MediaQuery.of(context);
    if (media.size.width <= maxWidth) return child;
    return ColoredBox(
      color: AppColors.lavender,
      child: Center(
        child: SizedBox(
          width: maxWidth,
          child: MediaQuery(
            data: media.copyWith(size: Size(maxWidth, media.size.height)),
            child: Material(elevation: 1, child: child),
          ),
        ),
      ),
    );
  }
}
