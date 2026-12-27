import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api/api_models.dart';
import '../../core/config.dart';
import '../../core/providers.dart';
import '../../core/theme/app_colors.dart';
import '../../core/widgets/brand_header.dart';
import '../billing/renewal_reminder.dart';
import '../demo/demo_widgets.dart';
import '../history/history_screen.dart';

/// Bottom navigation between Consult, History, Calendar, Education, Growth Studio and Account. Growth shows only
/// when the admin has switched Growth Studio on and the account is verified; it is called "Growth" in the phone's
/// bottom bar (six full names don't fit) and "Growth Studio" in the side rail.
class HomeShell extends ConsumerStatefulWidget {
  const HomeShell({super.key, required this.shell});

  final StatefulNavigationShell shell;

  static const consultBranch = 0;
  static const historyBranch = 1;
  static const calendarBranch = 2;
  static const educationBranch = 3;
  static const growthBranch = 4;
  static const accountBranch = 5;

  /// Left to right: Growth · Calendar · Knowledge · Consult · History · Account (branch numbers stay as in the router).
  static const tabOrder = [consultBranch, growthBranch, calendarBranch, educationBranch, historyBranch, accountBranch];

  @override
  ConsumerState<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends ConsumerState<HomeShell> {
  bool _termsAsked = false;

  @override
  void initState() {
    super.initState();
    // Updated terms (e.g. prices follow AI costs): asked once, recorded on the server.
    ref.listenManual(meProvider, (_, next) {
      final me = next.asData?.value;
      if (_termsAsked || me == null || me.verificationStatus != 'verified') return;
      if (me.consentVersion == null || me.consentVersion == AppConfig.consentVersion) return;
      _termsAsked = true;
      WidgetsBinding.instance.addPostFrameCallback((_) => _askTerms());
    }, fireImmediately: true);
    // Owner, 26 Dec 2026: from 7 days before the plan ends, a renewal pop-up when the app opens (once a day).
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) maybeRemindRenewal(context, ref);
    });
    // Load the calendar in the background as soon as the home screen opens (after the plan check), so
    // the Calendar tab is ready when tapped. Listening keeps it loaded; errors show on the tab itself.
    ref.listenManual(calendarHomeProvider, (_, _) {});
  }

  Future<void> _askTerms() async {
    if (!mounted) return;
    final agreed = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (c) => AlertDialog(
        title: const Text("We've updated our terms"),
        content: const Text(
          'Prices and credits follow the cost of the AI and video services we use (they charge by usage). '
          'If those providers change their prices, our prices, credits or what a credit covers may change for '
          'new purchases. Credits you already bought keep their terms. The price is always shown before you pay.',
        ),
        actions: [
          TextButton(onPressed: () => context.push('/terms'), child: const Text('Read the Clinician Terms')),
          FilledButton(
            key: const ValueKey('terms-agree'),
            onPressed: () => Navigator.pop(c, true),
            child: const Text('I agree'),
          ),
        ],
      ),
    );
    if (agreed != true) return;
    try {
      await ref.read(acceptTermsProvider)(AppConfig.consentVersion);
      ref.invalidate(meProvider);
    } on Object {
      _termsAsked = false; // asked again next time
    }
  }

  /// The logo line above the tabs that have none of their own (owner, 27 Dec 2026): Consult and Growth
  /// Studio show the full one in their page.
  Widget _withLogo(Widget child) {
    final i = widget.shell.currentIndex;
    if (i == HomeShell.consultBranch || i == HomeShell.growthBranch) return child;
    return Column(
      children: [
        const ColoredBox(
          color: AppColors.background,
          child: SafeArea(
            bottom: false,
            child: Padding(
              padding: EdgeInsets.fromLTRB(20, 12, 20, 0),
              child: BrandHeader(showLevel: false), // the same size as on Consult and Growth Studio
            ),
          ),
        ),
        Expanded(
          child: MediaQuery.removePadding(context: context, removeTop: true, child: child),
        ),
      ],
    );
  }

  /// "Demo: N hours left · Choose a plan" above the screen while a webinar demo runs.
  Widget _withDemo(Me? me, Widget child) {
    if (me == null || me.isVerified || !(me.demoActive || me.demoEnded)) return child;
    final i = widget.shell.currentIndex;
    final locked = me.demoEnded && !me.demoOpen;
    final body = locked && i == HomeShell.growthBranch
        ? const UpgradeCard(need: UpgradeNeed.growth)
        : locked && i == HomeShell.calendarBranch
        ? const UpgradeCard(need: UpgradeNeed.calendar)
        : child;
    return Column(
      children: [
        DemoBanner(me: me),
        Expanded(
          child: MediaQuery.removePadding(context: context, removeTop: true, child: body),
        ),
      ],
    );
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

  /// Growth's stars are the logo's pink (owner, 27 Dec 2026); the other tabs stay purple.
  static Widget _selectedIcon(int i) =>
      Icon(_tabs[i].$2, color: i == HomeShell.growthBranch ? AppColors.brandPink : null);

  /// Wide windows (the web panel on a computer, a tablet): the tabs move to a side rail.
  static const wideFrom = 840.0;

  @override
  Widget build(BuildContext context) {
    final shell = widget.shell;
    final me = ref.watch(meProvider).value;
    final demo = me?.demoAccount == true;
    final growth = me?.growth == true && (me?.verificationStatus == 'verified' || demo);
    // The branches shown, left to right (owner, 27 Dec 2026: Consult first, then Growth); the Growth branch stays in
    // the router either way. A webinar demo account (not yet verified) has no Consult or History: those need
    // verification. When its demo ended without a plan, Growth and Calendar show the plan they need (owner, 27 Dec
    // 2026: Learn ₹599 for Growth Studio, Practice ₹999 for appointments); Knowledge and Account stay.
    final hidden = {
      if (demo) ...{HomeShell.consultBranch, HomeShell.historyBranch},
    };
    final shown = [
      for (final i in HomeShell.tabOrder)
        if ((i != HomeShell.growthBranch || growth || shell.currentIndex == i) && !hidden.contains(i)) i,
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
                    selectedIcon: _selectedIcon(i),
                    label: Text(_tabs[i].$4),
                  ),
              ],
            ),
            const VerticalDivider(width: 1),
            Expanded(child: _withDemo(me, _withLogo(shell))),
          ],
        ),
      );
    }
    return Scaffold(
      body: _withDemo(me, _withLogo(shell)),
      bottomNavigationBar: NavigationBar(
        selectedIndex: selected,
        onDestinationSelected: go,
        destinations: [
          for (final i in shown)
            NavigationDestination(icon: Icon(_tabs[i].$1), selectedIcon: _selectedIcon(i), label: _tabs[i].$3),
        ],
      ),
    );
  }
}
