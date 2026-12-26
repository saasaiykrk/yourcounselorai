import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/growth/post_kit.dart';
import '../../../core/growth/reels.dart';
import '../../../core/growth/scripts.dart';
import '../../../core/providers.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/surfaces.dart';
import '../guide_pdf.dart';
import '../share_message.dart';
import '../growth_credits_card.dart';
import 'reel_access.dart';
import 'reel_review_screen.dart';
import 'reel_studio_screen.dart';
import 'teleprompter_screen.dart';

/// The free guide made for a script, if any. Re-read with `ref.invalidate(scriptGuideProvider(id))` (the free guide
/// card does this after any change).
final scriptGuideProvider = FutureProvider.autoDispose.family<GrowthHandout?, String>((ref, scriptId) async {
  final all = await ref.watch(growthRepositoryProvider).handouts();
  return all.where((h) => h.scriptId == scriptId).firstOrNull;
});

/// The Reel workspace at the top of a script: what's ready (from the saved data), and the actions to record, open the
/// PDF and share the video. The Reel is the script; its PDF, DM keyword and reply, and video are all linked to it.
class ReelWorkspaceCard extends ConsumerWidget {
  const ReelWorkspaceCard({super.key, required this.script, required this.onEditScript});

  final GrowthScript script;

  /// Takes the user to the editable script below (drafts).
  final VoidCallback onEditScript;

  static String dmReply(GrowthScript s) => '${s.script['dm_reply'] ?? ''}'.trim();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final store = ref.watch(reelVideoStoreProvider);
    final guide = ref.watch(scriptGuideProvider(script.id)).value;
    final video = ref.watch(reelVideoProvider(script.id)).value;
    final hasText = teleprompterText(script).trim().isNotEmpty;
    final pdfReady = guide != null;
    final dmReady = script.keyword.isNotEmpty && dmReply(script).isNotEmpty;
    final canRecord = script.approved && store.supported && hasText;
    ref.watch(reelCreditsProvider); // checked when "Edit with AI" is tapped

    String? recordHint;
    if (!script.approved) {
      recordHint = 'Approve the script below to record it with the teleprompter.';
    } else if (!store.supported) {
      recordHint =
          'Recording with the teleprompter is in the YourCounselor Android app. Recorded it another way? '
          'Use "Edit a video with AI" to send any video with this script.';
    } else if (!hasText) {
      recordHint = 'This script has no spoken words to read.';
    }

    Future<void> record() async {
      final saved = await Navigator.of(context)
          .push<bool>(MaterialPageRoute(builder: (_) => TeleprompterScreen(script: script)));
      if (saved == true) ref.invalidate(reelVideoProvider(script.id));
    }

    Future<void> openPdf() async {
      final messenger = ScaffoldMessenger.of(context);
      if (guide == null) {
        messenger.showSnackBar(const SnackBar(content: Text('Make your free guide first (below).')));
        return;
      }
      try {
        if (await openGuidePdf(context, ref, guide) != null) ref.invalidate(scriptGuideProvider(script.id));
      } catch (_) {
        messenger.showSnackBar(const SnackBar(content: Text("Couldn't open the PDF. Check your connection.")));
      }
    }

    Future<void> toGallery() async {
      final messenger = ScaffoldMessenger.of(context);
      if (video == null || !await ownFeaturesOpen(context, ref)) return;
      try {
        await ref.read(reelPosterProvider).save(video.path, video: true);
        messenger.showSnackBar(const SnackBar(content: Text('Saved to your gallery (album YourCounselor).')));
      } catch (_) {
        messenger.showSnackBar(
          const SnackBar(content: Text("Couldn't save to the gallery. Allow photo access and try again.")),
        );
      }
    }

    Future<void> shareVideo() async {
      final messenger = ScaffoldMessenger.of(context);
      if (video == null) {
        messenger.showSnackBar(const SnackBar(content: Text('Record and save a video first.')));
        return;
      }
      if (!await ownFeaturesOpen(context, ref)) return;
      if (!context.mounted) return;
      final message = await askShareMessage(context, initial: shareCaption(script), what: 'video');
      if (message == null) return;
      try {
        final r = await ref.read(reelSharerProvider).shareVideo(video.path, text: message, subject: script.title);
        if (r == ShareOutcome.unavailable) {
          messenger.showSnackBar(
            const SnackBar(content: Text("This phone couldn't open the share menu. Your video stays saved.")),
          );
        }
      } catch (_) {
        messenger.showSnackBar(
          const SnackBar(content: Text("Couldn't share the video. It stays saved here; please try again.")),
        );
      }
    }

    // Any video (the teleprompter's, or one recorded another way) goes to the AI editor with this script: its
    // words are compared with what was said, and its caption, pinned comment and keyword reply fill the Post kit.
    Future<void> aiEdit() => openReelStudio(context, ref, () async {
      await Navigator.of(context).push<void>(
        MaterialPageRoute(
          builder: (_) => ReelStudioScreen(initialPath: video?.path, script: script),
        ),
      );
    });

    void editScript() {
      if (!script.approved) {
        onEditScript();
        return;
      }
      showDialog<void>(
        context: context,
        builder: (c) => AlertDialog(
          title: const Text('This script is approved'),
          content: Text(
            script.own
                ? 'Its words are locked because you approved them. To change the words, paste the new version as a '
                      'new script (Growth Studio → Paste my own script) and approve that one.'
                : 'Its words are locked: they were checked by the Ethics Guard and approved by you. To change the '
                      'words, write a new script on the same topic and approve that one.',
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c), child: const Text('Keep this one')),
            FilledButton(
              key: const ValueKey('rw-new-script'),
              onPressed: () {
                Navigator.pop(c);
                context.push(script.own ? '/growth/scripts/own' : '/growth/topics');
              },
              child: Text(script.own ? 'Paste a new version' : 'Choose the topic'),
            ),
          ],
        ),
      );
    }

    Future<void> openVideo() async {
      await Navigator.of(context).push<ReviewResult>(
        MaterialPageRoute(
          builder: (_) => ReelReviewScreen(script: script, saved: video),
        ),
      );
      ref.invalidate(reelVideoProvider(script.id));
    }

    Widget status(String key, String label, bool done) => Container(
      key: ValueKey('rw-status-$key'),
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: done ? AppColors.doneBg : AppColors.quiet,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: done ? AppColors.doneBorder : AppColors.line),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            done ? Icons.check_circle_rounded : Icons.radio_button_unchecked,
            size: 15,
            color: done ? AppColors.doneInk : AppColors.muted,
            semanticLabel: done ? 'done' : 'not yet',
          ),
          const SizedBox(width: 4),
          Text(
            label,
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w600,
              color: done ? AppColors.doneInk : AppColors.muted,
            ),
          ),
        ],
      ),
    );

    return AppCard(
      key: const ValueKey('rw-card'),
      color: AppColors.lavender,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(Icons.movie_creation_outlined, color: AppColors.deepPurple),
              SizedBox(width: 8),
              Text('Reel workspace', style: AppText.label),
            ],
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              status('script', script.approved ? 'Script ready' : 'Script: draft', script.approved),
              if (!script.own) status('pdf', pdfReady ? 'PDF ready' : 'PDF not ready', pdfReady),
              status('dm', dmReady ? 'DM reply ready' : 'DM reply missing', dmReady),
              status('video', video != null ? 'Video recorded' : 'No video yet', video != null),
            ],
          ),
          if (!script.approved) ...[
            const SizedBox(height: 8),
            Text(recordHint ?? '', key: const ValueKey('rw-record-hint'), style: AppText.caption),
          ] else ...[
            const SizedBox(height: 12),
            if (script.keyword.isNotEmpty) Text('DM keyword: ${script.keyword}', style: AppText.small),
            if (dmReady)
              Row(
                children: [
                  Expanded(
                    child: Text(
                      'Reply: ${dmReply(script)}',
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: AppText.caption,
                    ),
                  ),
                  TextButton.icon(
                    key: const ValueKey('rw-copy-reply'),
                    icon: const Icon(Icons.copy_rounded, size: 16),
                    label: const Text('Copy reply'),
                    onPressed: () {
                      Clipboard.setData(ClipboardData(text: dmReply(script)));
                      ScaffoldMessenger.of(context)
                          .showSnackBar(const SnackBar(content: Text('Reply copied. Paste it into Instagram.')));
                    },
                  ),
                ],
              ),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                // Owner, 25 Dec 2026: the next step is the big button: record first, then edit once recorded.
                if (video == null) ...[
                  FilledButton.icon(
                    key: const ValueKey('rw-record'),
                    icon: const Icon(Icons.videocam_rounded, size: 18),
                    onPressed: canRecord ? record : null,
                    label: const Text('Record with teleprompter'),
                  ),
                  FilledButton.tonalIcon(
                    key: const ValueKey('rw-ai-edit'),
                    icon: const Icon(Icons.auto_awesome_rounded, size: 18),
                    onPressed: aiEdit,
                    label: const Text('Edit a video with AI'),
                  ),
                ] else ...[
                  FilledButton.icon(
                    key: const ValueKey('rw-ai-edit'),
                    icon: const Icon(Icons.auto_awesome_rounded, size: 18),
                    onPressed: aiEdit,
                    label: const Text('Edit this video with AI'),
                  ),
                  OutlinedButton.icon(
                    key: const ValueKey('rw-record'),
                    icon: const Icon(Icons.videocam_rounded, size: 18),
                    onPressed: canRecord ? record : null,
                    label: const Text('Record again'),
                  ),
                ],
                OutlinedButton.icon(
                  key: const ValueKey('rw-edit'),
                  icon: const Icon(Icons.edit_outlined, size: 18),
                  onPressed: editScript,
                  label: const Text('Edit script'),
                ),
                if (!script.own)
                  OutlinedButton.icon(
                    key: const ValueKey('rw-pdf'),
                    icon: const Icon(Icons.picture_as_pdf_outlined, size: 18),
                    onPressed: openPdf,
                    label: const Text('Open PDF'),
                  ),
                if (!kIsWeb)
                  OutlinedButton.icon(
                    key: const ValueKey('rw-gallery'),
                    icon: const Icon(Icons.download_rounded, size: 18),
                    onPressed: video == null ? null : toGallery,
                    label: const Text('Download video'),
                  ),
                OutlinedButton.icon(
                  key: const ValueKey('rw-share'),
                  icon: const Icon(Icons.share_rounded, size: 18),
                  onPressed: video == null ? null : shareVideo,
                  label: Text(kIsWeb ? 'Download video' : 'Share video'),
                ),
              ],
            ),
            if (recordHint != null) ...[
              const SizedBox(height: 6),
              Text(recordHint, key: const ValueKey('rw-record-hint'), style: AppText.caption),
            ],
          ],
          if (video != null) ...[
            const SizedBox(height: 10),
            Material(
              color: AppColors.surface,
              borderRadius: BorderRadius.circular(12),
              child: ListTile(
                key: const ValueKey('rw-video'),
                leading: const Icon(Icons.play_circle_fill_rounded, color: AppColors.royalPurple, size: 36),
                title: const Text('Your recorded video'),
                subtitle: Text(
                  [
                    if (video.duration != null) formatDuration(video.duration!),
                    if (video.bytes != null) formatBytes(video.bytes!),
                    kIsWeb ? 'kept in this browser tab until you close or reload it' : 'saved on this phone',
                  ].join(' · '),
                ),
                trailing: const Icon(Icons.chevron_right),
                onTap: openVideo,
              ),
            ),
          ],
        ],
      ),
    );
  }
}
