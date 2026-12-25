import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api/api_exceptions.dart';
import '../../core/growth/brand_kit.dart';
import '../../core/providers.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/surfaces.dart';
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
    return Scaffold(
      appBar: AppBar(title: const Text('Growth Studio')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
        children: [
          const Text(
            'Grow your practice with your own content: scripts in your voice, reels, free guides and a lead page. '
            'Start with your Brand Kit; everything you make uses it.',
            style: AppText.bodyMuted,
          ),
          const SizedBox(height: 16),
          const GrowthCreditsCard(),
          const _ReelStudioCard(),
          kit.when(
            data: (k) => _BrandKitCard(kit: k),
            loading: () => const AppCard(
              child: SizedBox(height: 56, child: Center(child: CircularProgressIndicator())),
            ),
            error: (e, _) => AppCard(
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      e is BillingRefused ? e.message : "Couldn't load your Brand Kit.",
                      style: AppText.smallMuted,
                    ),
                  ),
                  TextButton(onPressed: () => ref.invalidate(brandKitProvider), child: const Text('Retry')),
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),
          ListTile(
            key: const ValueKey('growth-topics'),
            contentPadding: EdgeInsets.zero,
            enabled: kit.value?.complete == true,
            leading: const Icon(Icons.lightbulb_outline, color: AppColors.royalPurple),
            title: const Text("Today's topics", style: AppText.label),
            subtitle: Text(
              kit.value?.complete == true
                  ? 'Five topics for your specialties every day, and search across 1,200.'
                  : 'Opens when your Brand Kit is complete.',
              style: AppText.caption,
            ),
            trailing: Icon(
              kit.value?.complete == true ? Icons.chevron_right_rounded : Icons.lock_outline,
              color: AppColors.muted,
            ),
            onTap: () => context.push('/growth/topics'),
          ),
          ListTile(
            key: const ValueKey('growth-scripts'),
            contentPadding: EdgeInsets.zero,
            enabled: kit.value?.complete == true,
            leading: const Icon(Icons.description_outlined, color: AppColors.royalPurple),
            title: const Text('My scripts', style: AppText.label),
            subtitle: const Text('Drafts and approved reel scripts.', style: AppText.caption),
            trailing: const Icon(Icons.chevron_right_rounded, color: AppColors.muted),
            onTap: () => context.push('/growth/scripts'),
          ),
          ListTile(
            key: const ValueKey('growth-paste'),
            contentPadding: EdgeInsets.zero,
            enabled: kit.value?.complete == true,
            leading: const Icon(Icons.content_paste_rounded, color: AppColors.royalPurple),
            title: const Text('Paste my own script', style: AppText.label),
            subtitle: const Text('Your own words, for Reels or any channel. Free.', style: AppText.caption),
            trailing: const Icon(Icons.chevron_right_rounded, color: AppColors.muted),
            onTap: () => context.push('/growth/scripts/own'),
          ),
          const SizedBox(height: 8),
          const Text('Coming next', style: AppText.sectionTitle),
          const SizedBox(height: 8),
          for (final (icon, title, text) in const [
            (Icons.link_rounded, 'Lead page', 'Your bio link that turns viewers into enquiries.'),
          ])
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(icon, color: AppColors.muted),
              title: Text(title, style: AppText.label),
              subtitle: Text(text, style: AppText.caption),
              trailing: const Icon(Icons.lock_outline, size: 18, color: AppColors.muted),
            ),
        ],
      ),
    );
  }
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
              'Turn any video into a professional reel: trimmed pauses, captions, graphics and music, '
              'from your own words.',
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
