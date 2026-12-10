import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../../core/theme/app_colors.dart';

/// "#6A11BA" → Color; [fallback] when the text isn't a colour yet.
Color hexColor(String? hex, Color fallback) {
  final v = int.tryParse((hex ?? '').replaceFirst('#', ''), radix: 16);
  return v == null || (hex ?? '').length != 7 ? fallback : Color(0xFF000000 | v);
}

/// What the Brand Kit looks like on a free guide's header and on the lead page, as the counsellor types.
class BrandPreview extends StatelessWidget {
  const BrandPreview({
    super.key,
    required this.name,
    required this.qualification,
    required this.city,
    required this.offer,
    required this.primary,
    required this.accent,
    this.photo,
  });

  final String name;
  final String qualification;
  final String city;
  final String offer;
  final String? primary;
  final String? accent;
  final Uint8List? photo;

  @override
  Widget build(BuildContext context) {
    final p = hexColor(primary, AppColors.royalPurple);
    final a = hexColor(accent, AppColors.brandPink);
    final shownName = name.trim().isEmpty ? 'Your name' : name.trim();
    final avatar = CircleAvatar(
      radius: 22,
      backgroundColor: Colors.white24,
      backgroundImage: photo == null ? null : MemoryImage(photo!),
      child: photo == null ? const Icon(Icons.person_outline, color: Colors.white) : null,
    );
    return Column(
      key: const ValueKey('brand-preview'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Text('Preview: free guide header', style: TextStyle(fontSize: 12, color: AppColors.muted)),
        const SizedBox(height: 6),
        ClipRRect(
          borderRadius: BorderRadius.circular(12),
          child: Container(
            color: p,
            padding: const EdgeInsets.all(14),
            child: Row(
              children: [
                avatar,
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        shownName,
                        style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w800, fontSize: 15),
                      ),
                      if (qualification.trim().isNotEmpty)
                        Text(qualification.trim(), style: const TextStyle(color: Colors.white70, fontSize: 12)),
                    ],
                  ),
                ),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                  decoration: BoxDecoration(color: a, borderRadius: BorderRadius.circular(20)),
                  child: const Text(
                    'FREE GUIDE',
                    style: TextStyle(color: Colors.white, fontWeight: FontWeight.w800, fontSize: 10),
                  ),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        const Text('Preview: your lead page', style: TextStyle(fontSize: 12, color: AppColors.muted)),
        const SizedBox(height: 6),
        Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: AppColors.line),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                shownName,
                style: TextStyle(color: p, fontWeight: FontWeight.w800, fontSize: 15),
              ),
              if (city.trim().isNotEmpty)
                Text(city.trim(), style: const TextStyle(color: AppColors.muted, fontSize: 12)),
              const SizedBox(height: 10),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.symmetric(vertical: 10),
                decoration: BoxDecoration(color: a, borderRadius: BorderRadius.circular(10)),
                child: Text(
                  offer.trim().isEmpty ? 'Your offer' : offer.trim(),
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}
