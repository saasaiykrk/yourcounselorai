import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api/api_exceptions.dart';
import '../../core/growth/brand_kit.dart';
import '../../core/providers.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/surfaces.dart';
import '../../core/widgets/layout.dart';
import '../../core/widgets/brand_header.dart';
import 'growth_credits_card.dart';
import 'reels/reel_access.dart';
import 'reels/reel_studio_screen.dart';

/// Growth Studio's home (the Growth tab). Step 1 is the Brand Kit; the other tools follow
/// (growth-studio-kit/02-BUILD-ORDER.md) and stay locked until the kit is complete. With plans on, the credits
/// card shows today's free script (Scale) and Growth credits.
class GrowthHomeScreen extends ConsumerWidget {
  const GrowthHomeScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final kit = ref.watch(brandKitProvider);
    final brandKit = kit.when(
      data: (k) => _BrandKitCard(kit: k),
      loading: () => const AppCard(
        child: SizedBox(height: 56, child: Center(child: CircularProgressIndicator())),
      ),
      error: (e, _) => AppCard(
        child: Row(
          children: [
            Expanded(
              child: Text(e is BillingRefused ? e.message : "Couldn't load your Brand Kit.", style: AppText.smallMuted),
            ),
            TextButton(onPressed: () => ref.invalidate(brandKitProvider), child: const Text('Retry')),
          ],
        ),
      ),
    );
    return Scaffold(
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
          children: [
            // Owner, 27 Dec 2026: the same logo line as Consult.
            const BrandHeader(showLevel: false),
            const SizedBox(height: 12),
            const PageHeading(
              'Growth Studio',
              message:
                  'Make reels in your own voice, with free guides for the people who comment. Start with your '
                  'Brand Kit; everything you make uses it.',
            ),
            const SizedBox(height: 16),
            // A new counsellor finishes the Brand Kit first; after that it moves down out of the way.
            if (kit.value?.complete != true) brandKit,
            // Owner, 25 Dec 2026: one clear start, two paths. AI or by hand, each with its cost shown up front.
            _MakeReelCard(ready: kit.value?.complete == true),
            const SizedBox(height: 12),
            ListTile(
              key: const ValueKey('growth-scripts'),
              contentPadding: EdgeInsets.zero,
              enabled: kit.value?.complete == true,
              leading: const Icon(Icons.description_outlined, color: AppColors.royalPurple),
              title: const Text('My scripts', style: AppText.label),
              subtitle: const Text('Your drafts and approved scripts, with their videos.', style: AppText.caption),
              trailing: const Icon(Icons.chevron_right_rounded, color: AppColors.muted),
              onTap: () => context.push('/growth/scripts'),
            ),
            const SizedBox(height: 8),
            const _ReelStudioCard(),
            if (kit.value?.complete == true) brandKit,
            const SizedBox(height: 12),
            const GrowthCreditsCard(),
          ],
        ),
      ),
    );
  }
}

/// "Make a reel": do it with AI (a topic, AI writes the script) or by hand (paste your own words, free).
class _MakeReelCard extends StatelessWidget {
  const _MakeReelCard({required this.ready});

  final bool ready;

  @override
  Widget build(BuildContext context) => AppCard(
    key: const ValueKey('growth-make-reel'),
    color: AppColors.lavender,
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Text('Make a reel', style: AppText.sectionTitle),
        const SizedBox(height: 4),
        Text(
          ready
              ? 'Script → record with the teleprompter → edit → post. Choose how to write it:'
              : 'Opens when your Brand Kit is complete.',
          style: AppText.smallMuted,
        ),
        const SizedBox(height: 10),
        _PathTile(
          key: const ValueKey('growth-topics'),
          enabled: ready,
          icon: Icons.auto_awesome_rounded,
          title: 'Do it with AI',
          text:
              "Pick one of today's topics; AI writes the script in your voice. 1 credit, your daily script on "
              'Scale, or your own key on BYOK Scale.',
          onTap: () => context.push('/growth/topics'),
        ),
        const SizedBox(height: 8),
        _PathTile(
          key: const ValueKey('growth-paste'),
          enabled: ready,
          icon: Icons.edit_note_rounded,
          title: "I'll write it myself",
          text: 'Paste or type your own words. Free.',
          onTap: () => context.push('/growth/scripts/own'),
        ),
      ],
    ),
  );
}

class _PathTile extends StatelessWidget {
  const _PathTile({
    super.key,
    required this.enabled,
    required this.icon,
    required this.title,
    required this.text,
    required this.onTap,
  });

  final bool enabled;
  final IconData icon;
  final String title;
  final String text;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Material(
    color: Colors.white,
    borderRadius: BorderRadius.circular(14),
    child: ListTile(
      enabled: enabled,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      // The stars are the logo's pink, like the Growth tab (owner, 27 Dec 2026).
      leading: Icon(icon, color: icon == Icons.auto_awesome_rounded ? AppColors.brandPink : AppColors.royalPurple),
      title: Text(title, style: AppText.label),
      subtitle: Text(text, style: AppText.caption),
      trailing: Icon(enabled ? Icons.chevron_right_rounded : Icons.lock_outline, color: AppColors.muted),
      onTap: onTap,
    ),
  );
}

/// AI Reel Studio: always shown; when editing can't open, the tap says why (owner, 25 Dec 2026).
class _ReelStudioCard extends ConsumerWidget {
  const _ReelStudioCard();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    ref.watch(reelCreditsProvider);
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: AppCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('AI Reel Studio', style: AppText.sectionTitle),
            const SizedBox(height: 4),
            const Text(
              'Already have a video (up to 1 minute)? AI edits it: trimmed pauses, captions, graphics and music. '
              'Uses 1 reel edit.',
              style: AppText.smallMuted,
            ),
            const SizedBox(height: 10),
            FilledButton.icon(
              key: const ValueKey('growth-reel-studio'),
              icon: const Icon(Icons.auto_awesome_rounded),
              onPressed: () => openReelStudio(
                context,
                ref,
                () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const ReelStudioScreen())),
              ),
              label: const Text('Edit a video'),
            ),
          ],
        ),
      ),
    );
  }
}

class _BrandKitCard extends StatelessWidget {
  const _BrandKitCard({required this.kit});

  final BrandKit kit;

  @override
  Widget build(BuildContext context) {
    final options = kit.options ?? BrandKitOptions.fallback;
    return AppCard(
      key: const ValueKey('brand-kit-card'),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Icon(
                kit.complete ? Icons.check_circle_rounded : Icons.palette_outlined,
                color: kit.complete ? AppColors.checkInk : AppColors.royalPurple,
              ),
              const SizedBox(width: 8),
              const Expanded(child: Text('Brand Kit', style: AppText.label)),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            kit.complete
                ? 'Complete. Changes apply to new content only.'
                : kit.fields.isEmpty && !kit.hasPhoto
                ? 'About 3 minutes: your name, look, contact details and voice.'
                : 'Still needed: ${kit.missing.map(options.label).join(', ')}.',
            style: AppText.caption,
          ),
          const SizedBox(height: 12),
          FilledButton(
            key: const ValueKey('brand-kit-open'),
            onPressed: () => context.push('/growth/brand-kit'),
            child: Text(kit.complete ? 'Edit Brand Kit' : (kit.fields.isEmpty ? 'Set up Brand Kit' : 'Continue')),
          ),
        ],
      ),
    );
  }
}
