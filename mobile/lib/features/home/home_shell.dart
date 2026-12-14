import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/providers.dart';
import '../history/history_screen.dart';

/// Bottom navigation between Consult, History, Calendar, Education, Growth Studio and Account. Growth shows only
/// when the admin has switched Growth Studio on and the account is verified; it is called "Growth" in the phone's
/// bottom bar (six full names don't fit) and "Growth Studio" in the side rail.
class HomeShell extends ConsumerStatefulWidget {
  const HomeShell({super.key, required this.shell});

  final StatefulNavigationShell shell;

  static const historyBranch = 1;
  static const calendarBranch = 2;
  static const educationBranch = 3;
  static const growthBranch = 4;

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

  /// Every tab in branch order: icon, selected icon, phone label, side-rail label.
  static const _tabs = [
    (Icons.chat_bubble_outline_rounded, Icons.chat_bubble_rounded, 'Consult', 'Consult'),
    (Icons.history_rounded, Icons.history_toggle_off_rounded, 'History', 'History'),
    (Icons.calendar_month_outlined, Icons.calendar_month_rounded, 'Calendar', 'Calendar'),
    (Icons.school_outlined, Icons.school_rounded, 'Knowledge', 'Knowledge'),
    (Icons.auto_awesome_outlined, Icons.auto_awesome, 'Growth', 'Growth Studio'),
    (Icons.person_outline_rounded, Icons.person_rounded, 'Account', 'Account'),
  ];

  /// Wide windows (the web panel on a computer, a tablet): the tabs move to a side rail.
  static const wideFrom = 840.0;

  @override
  Widget build(BuildContext context) {
    final shell = widget.shell;
    final me = ref.watch(meProvider).value;
    final growth = me?.growth == true && me?.verificationStatus == 'verified';
    // The branches shown, in order; the Growth branch stays in the router either way.
    final shown = [
      for (var i = 0; i < _tabs.length; i++)
        if (i != HomeShell.growthBranch || growth || shell.currentIndex == i) i,
    ];
    final selected = shown.indexOf(shell.currentIndex).clamp(0, shown.length - 1);
    void go(int i) => _go(shown[i]);
    if (MediaQuery.sizeOf(context).width >= wideFrom) {
      return Scaffold(
        body: Row(
          children: [
            NavigationRail(
              selectedIndex: selected,
              onDestinationSelected: go,
              labelType: NavigationRailLabelType.all,
              destinations: [
                for (final i in shown)
                  NavigationRailDestination(
                    icon: Icon(_tabs[i].$1),
                    selectedIcon: Icon(_tabs[i].$2),
                    label: Text(_tabs[i].$4),
                  ),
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
        selectedIndex: selected,
        onDestinationSelected: go,
        destinations: [
          for (final i in shown)
            NavigationDestination(icon: Icon(_tabs[i].$1), selectedIcon: Icon(_tabs[i].$2), label: _tabs[i].$3),
        ],
      ),
    );
  }
}
