// The Post kit: everything that goes with a finished reel when it is posted. The words come from the approved
// script (caption, pinned comment, the reply to people who comment the keyword, title) when the reel was made from
// one; otherwise from the caption the editor wrote from the counsellor's own words. Instagram and YouTube take only
// the video from another app, so the kit saves the video and covers to the gallery, copies the text, and opens the
// share menu; the counsellor pastes the caption and picks the cover there.
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:gal/gal.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';

import 'reel_studio.dart';
import 'reels.dart';
import 'scripts.dart';

class PostKit {
  const PostKit({
    required this.caption,
    this.title = '',
    this.pinnedComment = '',
    this.dmReply = '',
    this.keyword = '',
    this.fromScript = false,
    this.vertical = true,
  });

  factory PostKit.of(ReelJob job, GrowthScript? script) {
    final vertical = job.vertical;
    if (script != null) {
      return PostKit(
        caption: shareCaption(script),
        title: script.title.trim().isNotEmpty ? script.title.trim() : (job.cover?.headline ?? ''),
        pinnedComment: '${script.script['pinned_comment'] ?? ''}'.trim(),
        dmReply: '${script.script['dm_reply'] ?? ''}'.trim(),
        keyword: script.keyword,
        fromScript: true,
        vertical: vertical,
      );
    }
    return PostKit(caption: job.postCaption.trim(), title: job.cover?.headline ?? '', vertical: vertical);
  }

  final String caption;
  final String title;
  final String pinnedComment;

  /// The reply to send to people who comment the keyword (they fill in their guide link).
  final String dmReply;
  final String keyword;
  final bool fromScript;
  final bool vertical;

  /// YouTube: the caption, and #Shorts for a vertical reel (all reels are 3 minutes or less).
  String get youtubeDescription =>
      [caption, if (vertical && !caption.contains('#Shorts')) '#Shorts'].where((s) => s.trim().isNotEmpty).join('\n\n');
}

/// Saving to the gallery and the share menu, behind an interface so screens can be tested.
abstract class ReelPoster {
  /// False on the web (a browser cannot add to the gallery): the kit downloads the files instead.
  bool get canSave;

  /// Downloads [url] to a temporary file called [name]; returns its path.
  Future<String> fetch(String url, String name);

  /// Adds a downloaded file to the phone's gallery (asks for permission the first time).
  Future<void> save(String path, {required bool video});

  /// Opens the share menu with the video.
  Future<ShareOutcome> share(String path, {required String text});
}

class _GalPoster implements ReelPoster {
  @override
  bool get canSave => !kIsWeb;

  @override
  Future<String> fetch(String url, String name) async {
    final path = '${(await getTemporaryDirectory()).path}/$name';
    await Dio().download(url, path);
    return path;
  }

  @override
  Future<void> save(String path, {required bool video}) =>
      video ? Gal.putVideo(path, album: 'YourCounselor') : Gal.putImage(path, album: 'YourCounselor');

  @override
  Future<ShareOutcome> share(String path, {required String text}) async {
    final r = await SharePlus.instance.share(ShareParams(files: [XFile(path)], text: text));
    return switch (r.status) {
      ShareResultStatus.success => ShareOutcome.chosen,
      ShareResultStatus.dismissed => ShareOutcome.dismissed,
      ShareResultStatus.unavailable => ShareOutcome.unavailable,
    };
  }
}

final reelPosterProvider = Provider<ReelPoster>((ref) => _GalPoster());
