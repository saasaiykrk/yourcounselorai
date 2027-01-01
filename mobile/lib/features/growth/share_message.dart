import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../core/theme/app_theme.dart';

/// The message that goes with a shared video or guide (owner, 26 Dec 2026). The counsellor can change it for this
/// share only; Share copies it first, because Instagram and YouTube drop text sent with a file: there it is pasted.
/// Returns the message (maybe empty), or null when cancelled.
Future<String?> askShareMessage(BuildContext context, {required String initial, required String what}) async {
  final text = await showModalBottomSheet<String>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (_) => SafeArea(
      top: false,
      child: _ShareMessageSheet(initial: initial, what: what),
    ),
  );
  // Sent before the share menu opens; not awaited, so a clipboard that never answers can't block the share.
  if (text != null && text.isNotEmpty) unawaited(Clipboard.setData(ClipboardData(text: text)).catchError((_) {}));
  return text;
}

class _ShareMessageSheet extends StatefulWidget {
  const _ShareMessageSheet({required this.initial, required this.what});

  final String initial;
  final String what;

  @override
  State<_ShareMessageSheet> createState() => _ShareMessageSheetState();
}

class _ShareMessageSheetState extends State<_ShareMessageSheet> {
  late final _c = TextEditingController(text: widget.initial);

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Padding(
    padding: EdgeInsets.fromLTRB(20, 0, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
    child: Column(
      key: const ValueKey('share-message-sheet'),
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text('Message with your ${widget.what}', style: AppText.sectionTitle),
        const SizedBox(height: 4),
        const Text(
          'Goes with it on WhatsApp. For Instagram or YouTube it is copied: long-press the text box and tap Paste.',
          style: AppText.caption,
        ),
        const SizedBox(height: 12),
        TextField(
          key: const ValueKey('share-message'),
          controller: _c,
          minLines: 3,
          maxLines: 8,
          maxLength: 2200,
          textCapitalization: TextCapitalization.sentences,
          decoration: const InputDecoration(labelText: 'Message', alignLabelWithHint: true),
        ),
        const SizedBox(height: 8),
        FilledButton.icon(
          key: const ValueKey('share-message-go'),
          icon: const Icon(Icons.ios_share_rounded, size: 18),
          onPressed: () => Navigator.pop(context, _c.text.trim()),
          label: const Text('Share'),
        ),
      ],
    ),
  );
}
