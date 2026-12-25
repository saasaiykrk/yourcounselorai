/// The 16 languages scripts can be written in (owner, 25 December 2026). Same list as the server's
/// app/growth/languages.py: English, Hindi and Hinglish first (topic banks, key-word captions and free guides cover
/// them), then the others.
library;

import 'package:flutter/widgets.dart';

typedef ScriptLanguage = ({String id, String name, String native, bool rtl});

const scriptLanguages = <ScriptLanguage>[
  (id: 'en', name: 'English', native: 'English', rtl: false),
  (id: 'hi', name: 'Hindi', native: 'हिन्दी', rtl: false),
  (id: 'hinglish', name: 'Hinglish', native: 'Hinglish', rtl: false),
  (id: 'mr', name: 'Marathi', native: 'मराठी', rtl: false),
  (id: 'gu', name: 'Gujarati', native: 'ગુજરાતી', rtl: false),
  (id: 'bn', name: 'Bengali', native: 'বাংলা', rtl: false),
  (id: 'ta', name: 'Tamil', native: 'தமிழ்', rtl: false),
  (id: 'te', name: 'Telugu', native: 'తెలుగు', rtl: false),
  (id: 'kn', name: 'Kannada', native: 'ಕನ್ನಡ', rtl: false),
  (id: 'ml', name: 'Malayalam', native: 'മലയാളം', rtl: false),
  (id: 'pa', name: 'Punjabi', native: 'ਪੰਜਾਬੀ', rtl: false),
  (id: 'ur', name: 'Urdu', native: 'اردو', rtl: true),
  (id: 'or', name: 'Odia', native: 'ଓଡ଼ିଆ', rtl: false),
  (id: 'de', name: 'German', native: 'Deutsch', rtl: false),
  (id: 'fr', name: 'French', native: 'Français', rtl: false),
  (id: 'ar', name: 'Arabic', native: 'العربية', rtl: true),
];

const coreLanguages = ['en', 'hi', 'hinglish'];

/// Language id → English name ("ta" → "Tamil").
final languageNames = {for (final l in scriptLanguages) l.id: l.name};

/// "Tamil · தமிழ்" (just "English" when the two are the same).
String languageLabel(String id) {
  final l = scriptLanguages.where((x) => x.id == id).firstOrNull;
  if (l == null) return id;
  return l.name == l.native ? l.name : '${l.name} · ${l.native}';
}

final _rtlLetters = RegExp(r'[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]');

/// Right to left for Urdu and Arabic text (the teleprompter and script screens), left to right otherwise.
TextDirection textDirectionOf(String text) => _rtlLetters.hasMatch(text) ? TextDirection.rtl : TextDirection.ltr;
