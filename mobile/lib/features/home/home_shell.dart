import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/providers.dart';
import '../history/history_screen.dart';

/// Bottom navigation between Consult, History, Calendar, Education and Account.
class HomeShell extends ConsumerStatefulWidget {
  const HomeShell({super.key, required this.shell});

  final StatefulNavigationShell shell;

  static const historyBranch = 1;
  static const calendarBranch = 2;
  static const educationBranch = 3;

  @override
  ConsumerState<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends ConsumerState<HomeShell> {
  @override
  void initState() {
    super.initState();
    // Load the calendar in the background as soon as the home screen opens (after the plan check), so
    // the Calendar tab is ready when tapped. Listening keeps it loaded; errors show on the tab itself.
    ref.listenManual(calendarHomeProvider, (_, _) {});
  }

  void _go(int i) {
    final shell = widget.shell;
    // History is re-read every time it is opened (a consult may have just finished).
    if (i == HomeShell.historyBranch) ref.read(historyRefreshProvider.notifier).bump();
    // The calendar too: bookings arrive from clients at any time.
    if (i == HomeShell.calendarBranch) ref.invalidate(calendarHomeProvider);
    // Education links are signed for a few hours: fetch fresh ones each time.
    if (i == HomeShell.educationBranch) ref.invalidate(educationPagesProvider);
    shell.goBranch(i, initialLocation: i == shell.currentIndex);
  }

  static const _tabs = [
    (Icons.chat_bubble_outline_rounded, Icons.chat_bubble_rounded, 'Consult'),
    (Icons.history_rounded, Icons.history_toggle_off_rounded, 'History'),
    (Icons.calendar_month_outlined, Icons.calendar_month_rounded, 'Calendar'),
    (Icons.school_outlined, Icons.school_rounded, 'Knowledge'),
    (Icons.person_outline_rounded, Icons.person_rounded, 'Account'),
  ];

  /// Wide windows (the web panel on a computer, a tablet): the tabs move to a side rail.
  static const wideFrom = 840.0;

  @override
  Widget build(BuildContext context) {
    final shell = widget.shell;
    if (MediaQuery.sizeOf(context).width >= wideFrom) {
      return Scaffold(
        body: Row(
          children: [
            NavigationRail(
              selectedIndex: shell.currentIndex,
              onDestinationSelected: _go,
              labelType: NavigationRailLabelType.all,
              destinations: [
                for (final (icon, selected, label) in _tabs)
                  NavigationRailDestination(icon: Icon(icon), selectedIcon: Icon(selected), label: Text(label)),
              ],
            ),
            const VerticalDivider(width: 1),
            Expanded(child: shell),
          ],
        ),
      );
    }
    return Scaffold(
      body: shell,
      bottomNavigationBar: NavigationBar(
        selectedIndex: shell.currentIndex,
        onDestinationSelected: _go,
        destinations: [
          for (final (icon, selected, label) in _tabs)
            NavigationDestination(icon: Icon(icon), selectedIcon: Icon(selected), label: label),
        ],
      ),
    );
  }
}
