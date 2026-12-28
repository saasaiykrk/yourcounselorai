import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

/// A licence from outside India (owner, 28 Dec 2026): the licensing body's name and the licence number, both needed.
/// Our team checks it on that body's own register; the level comes only from that check.
class LicenceAbroadFields extends StatelessWidget {
  const LicenceAbroadFields({super.key, required this.authority, required this.number, required this.onChanged});

  final TextEditingController authority;
  final TextEditingController number;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text('Licensing body', style: AppText.label),
        const SizedBox(height: 8),
        TextField(
          key: const ValueKey('licence-authority'),
          controller: authority,
          maxLength: 80,
          textCapitalization: TextCapitalization.words,
          decoration: const InputDecoration(
            hintText: 'For example: Dubai Health Authority (DHA), DOH, MOHAP or a state board',
            counterText: '',
          ),
          onChanged: (_) => onChanged(),
        ),
        const SizedBox(height: 12),
        const Text('Licence number', style: AppText.label),
        const SizedBox(height: 8),
        TextField(
          key: const ValueKey('licence-number'),
          controller: number,
          maxLength: 40,
          autocorrect: false,
          decoration: const InputDecoration(hintText: 'As shown on that body\'s register', counterText: ''),
          onChanged: (_) => onChanged(),
        ),
        const SizedBox(height: 4),
        const Text(
          'Our team checks your licence on that body\'s register before the clinical assistant opens.',
          style: AppText.caption,
        ),
      ],
    );
  }
}
