import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';

import '../../core/api/api_exceptions.dart';
import '../../core/growth/brand_kit.dart';
import '../../core/providers.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/mobile_number_field.dart';
import '../../core/widgets/surfaces.dart';
import '../account/demo_screen.dart';
import 'brand_preview.dart';

/// Picks a photo or logo, already made small on the device (at most 600 px, JPEG). Tests replace it.
final growthImagePickerProvider = Provider<Future<Uint8List?> Function()>(
  (ref) => () async {
    final f = await ImagePicker().pickImage(
      source: ImageSource.gallery,
      maxWidth: 600,
      maxHeight: 600,
      imageQuality: 85,
    );
    return f?.readAsBytes();
  },
);

const _imageMaxBytes = 400 * 1024;

/// The Brand Kit wizard (growth-studio-kit/phase-1/P1-01): You, Look, Contact, Voice. Each page is saved when
/// the counsellor moves on, so nothing is lost; the same screen edits the kit later.
class BrandKitScreen extends ConsumerWidget {
  const BrandKitScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final kit = ref.watch(brandKitProvider);
    return kit.when(
      data: (k) => _Wizard(kit: k),
      loading: () => Scaffold(
        appBar: AppBar(title: const Text('Brand Kit')),
        body: const Center(child: CircularProgressIndicator()),
      ),
      error: (e, _) => Scaffold(
        appBar: AppBar(title: const Text('Brand Kit')),
        body: Center(
          child: TextButton(
            onPressed: () => ref.invalidate(brandKitProvider),
            child: Text(e is BillingRefused ? e.message : "Couldn't load your Brand Kit. Retry"),
          ),
        ),
      ),
    );
  }
}

class _Wizard extends ConsumerStatefulWidget {
  const _Wizard({required this.kit});

  final BrandKit kit;

  @override
  ConsumerState<_Wizard> createState() => _WizardState();
}

class _WizardState extends ConsumerState<_Wizard> {
  static const _pages = ['You', 'Look', 'Contact', 'Voice'];
  static const _textFields = [
    'display_name',
    'qualification',
    'registration_no',
    'city',
    'colour_primary',
    'colour_accent',
    'booking_url',
    'website_url',
    'instagram_handle',
    'facebook_url',
    'youtube_url',
    'google_maps_url',
    'offer',
    'guide_message',
    'series_name',
  ];

  late final BrandKitOptions _options = widget.kit.options ?? BrandKitOptions.fallback;
  late final Map<String, TextEditingController> _c = {
    for (final f in _textFields) f: TextEditingController(text: widget.kit.text(f)),
  };
  late final _mustSay = TextEditingController(text: widget.kit.list('must_say').join(', '));
  late final _neverSay = TextEditingController(text: widget.kit.list('never_say').join(', '));
  late List<String> _specialties = widget.kit.list('specialties');
  late List<String> _languages = widget.kit.list('languages');
  late String _country = (widget.kit.fields['country'] as String?) ?? 'IN';
  late String? _tone = widget.kit.fields['tone'] as String?;

  // Free guides: branding, and the session offered in the booking box on every guide.
  late String _branding = (widget.kit.fields['pdf_branding'] as String?) ?? 'own';
  late String _sessionKind = (widget.kit.fields['session_kind'] as String?) ?? 'free';
  late String _sessionMode = (widget.kit.fields['session_mode'] as String?) ?? 'online';
  late final _minutes = TextEditingController(text: '${widget.kit.fields['session_minutes'] ?? 15}');
  late final _price = TextEditingController(text: '${widget.kit.fields['session_price'] ?? ''}');
  late MobileInput _whatsapp = (
    value: widget.kit.fields['whatsapp'] as String?,
    typed: widget.kit.fields['whatsapp'] != null,
  );
  late BrandKit _saved = widget.kit;
  Uint8List? _photo;
  Uint8List? _logo;
  int _page = 0;
  bool _busy = false;
  String? _error;

  /// Required fields left empty after the counsellor pressed Save: marked in red until filled (owner, 25 Dec 2026).
  Set<String> _red = {};

  static const _pageOf = {
    'display_name': 0,
    'qualification': 0,
    'specialties': 0,
    'languages': 0,
    'city': 0,
    'photo': 1,
    'colour_primary': 1,
    'colour_accent': 1,
    'whatsapp': 2,
    'offer': 3,
    'tone': 3,
  };

  bool _filled(String f) => switch (f) {
    'specialties' => _specialties.isNotEmpty,
    'languages' => _languages.isNotEmpty,
    'photo' => _photo != null || widget.kit.hasPhoto,
    'whatsapp' => _whatsapp.value != null,
    'tone' => (_tone ?? '').isNotEmpty,
    _ => _c.containsKey(f) && _t(f).isNotEmpty,
  };

  /// Still red: asked for and not yet filled.
  bool _isRed(String f) => _red.contains(f) && !_filled(f);

  Widget _need(String f) => _isRed(f)
      ? Padding(
          padding: const EdgeInsets.only(top: 4, bottom: 4),
          child: Text(
            'Required: please fill this in',
            key: ValueKey('bk-need-$f'),
            style: const TextStyle(color: AppColors.crisis, fontSize: 12),
          ),
        )
      : const SizedBox.shrink();

  /// Stops on this page when one of its required fields is empty, marking them; true when the page is complete.
  bool _checkPage(int page) {
    final gaps = [
      for (final e in _pageOf.entries)
        if (e.value == page && !_filled(e.key)) e.key,
    ];
    if (gaps.isEmpty) return true;
    setState(() {
      _red = {..._red, ...gaps};
      _error = 'Please fill the fields marked in red: ${gaps.map(_label).join(', ')}.';
    });
    return false;
  }

  String _label(String f) => f == 'photo' ? 'Photo' : _options.label(f);

  @override
  void initState() {
    super.initState();
    for (final c in _c.values) {
      c.addListener(() => setState(() {}));
    }
    final repo = ref.read(growthRepositoryProvider);
    if (widget.kit.hasPhoto) repo.image('photo').then((b) => mounted ? setState(() => _photo = b) : null);
    if (widget.kit.hasLogo) repo.image('logo').then((b) => mounted ? setState(() => _logo = b) : null);
  }

  @override
  void dispose() {
    for (final c in [..._c.values, _mustSay, _neverSay, _minutes, _price]) {
      c.dispose();
    }
    super.dispose();
  }

  String _t(String f) => _c[f]!.text.trim();

  List<String> _items(TextEditingController c) => [
    for (final s in c.text.split(RegExp(r'[,\n]')))
      if (s.trim().isNotEmpty) s.trim(),
  ];

  /// A whole number, or the typed text so the server can say what's wrong; empty clears it.
  Object _number(TextEditingController c) {
    final s = c.text.trim().replaceAll(',', '').replaceAll('₹', '');
    return s.isEmpty ? '' : (int.tryParse(s) ?? s);
  }

  Widget _choice<T>(String keyPrefix, Map<String, String> options, String value, ValueChanged<String> onChanged) =>
      Wrap(
        spacing: 8,
        runSpacing: 4,
        children: [
          for (final e in options.entries)
            ChoiceChip(
              key: ValueKey('$keyPrefix-${e.key}'),
              label: Text(e.value),
              selected: value == e.key,
              onSelected: (_) => setState(() => onChanged(e.key)),
            ),
        ],
      );

  Map<String, dynamic> _fieldsOf(int page) => switch (page) {
    0 => {
      for (final f in ['display_name', 'qualification', 'registration_no', 'city']) f: _t(f),
      'specialties': _specialties,
      'languages': _languages,
      'country': _country,
    },
    1 => {'colour_primary': _t('colour_primary'), 'colour_accent': _t('colour_accent')},
    2 => {
      'whatsapp': _whatsapp.value ?? (_whatsapp.typed ? 'invalid' : ''),
      for (final f in [
        'booking_url',
        'website_url',
        'instagram_handle',
        'facebook_url',
        'youtube_url',
        'google_maps_url',
      ])
        f: _t(f),
    },
    _ => {
      'offer': _t('offer'),
      'guide_message': _t('guide_message'),
      'series_name': _t('series_name'),
      'pdf_branding': _branding,
      'session_kind': _sessionKind,
      'session_mode': _sessionMode,
      'session_minutes': _number(_minutes),
      'session_price': _sessionKind == 'paid' ? _number(_price) : '',
      'tone': _tone ?? '',
      'must_say': _items(_mustSay),
      'never_say': _items(_neverSay),
    },
  };

  Future<void> _saveAndGo(int to) async {
    if (!_checkPage(_page)) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      _saved = await ref.read(growthRepositoryProvider).saveBrandKit(_fieldsOf(_page));
      if (!mounted) return;
      if (to >= _pages.length) {
        ref.invalidate(brandKitProvider);
        if (!_saved.complete) {
          // Never leave silently with gaps: go to the first page that has one and mark them in red.
          final gaps = _saved.missing;
          setState(() {
            _red = {..._red, ...gaps};
            _page = gaps.map((g) => _pageOf[g] ?? 0).reduce((a, b) => a < b ? a : b);
            _error = 'Saved. Still needed (marked in red): ${gaps.map(_label).join(', ')}.';
          });
          return;
        }
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Brand Kit saved. Everything you make will use it.')));
        // Owner, 28 Dec 2026: the first time the Brand Kit is finished, offer the demo once (Watch or Skip for now).
        final watch = !widget.kit.complete && await offerDemoOnce(context, ref);
        if (!mounted) return;
        final router = GoRouter.maybeOf(context);
        Navigator.of(context).pop();
        if (watch) router?.push('/demo');
        return;
      }
      setState(() => _page = to);
    } on IdentifiersDetected {
      if (mounted) setState(() => _error = 'That looks like client details (a name, number or similar).');
    } on BillingRefused catch (e) {
      if (mounted) setState(() => _error = e.message);
    } on ApiException {
      if (mounted) setState(() => _error = "Couldn't save. Check your connection and try again.");
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _pickImage(String which) async {
    final bytes = await ref.read(growthImagePickerProvider)();
    if (bytes == null || !mounted) return;
    if (bytes.length > _imageMaxBytes) {
      setState(() => _error = 'That image is too large (at most 400 KB). Choose a smaller one.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(growthRepositoryProvider).setImage(which, bytes);
      if (mounted) setState(() => which == 'photo' ? _photo = bytes : _logo = bytes);
    } on BillingRefused catch (e) {
      if (mounted) setState(() => _error = e.message);
    } on ApiException {
      if (mounted) setState(() => _error = "Couldn't upload. Check your connection and try again.");
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _removeLogo() async {
    await ref.read(growthRepositoryProvider).setImage('logo', null);
    if (mounted) setState(() => _logo = null);
  }

  // --- pages --------------------------------------------------------------------------------------------

  Widget _field(String f, String label, {String? hint, int maxLines = 1, TextInputType? keyboard, String? help}) =>
      Padding(
        padding: const EdgeInsets.only(bottom: 14),
        child: TextField(
          key: ValueKey('bk-$f'),
          controller: _c[f],
          maxLines: maxLines,
          keyboardType: keyboard,
          decoration: InputDecoration(
            labelText: label,
            hintText: hint,
            helperText: help,
            helperMaxLines: 2,
            errorText: _isRed(f) ? 'Required: please fill this in' : null,
          ),
        ),
      );

  Widget _chips(List<BrandChoice> choices, List<String> selected, ValueChanged<List<String>> onChanged, {int? max}) =>
      Wrap(
        spacing: 8,
        runSpacing: 8,
        children: [
          for (final c in choices)
            FilterChip(
              key: ValueKey('bk-chip-${c.id}'),
              label: Text(c.name),
              selected: selected.contains(c.id),
              onSelected: (on) {
                final next = [...selected];
                if (on && !next.contains(c.id) && (max == null || next.length < max)) next.add(c.id);
                if (!on) next.remove(c.id);
                onChanged(next);
              },
            ),
        ],
      );

  Widget _preview() => BrandPreview(
    name: _t('display_name'),
    qualification: _t('qualification'),
    city: _t('city'),
    offer: _t('offer'),
    primary: _t('colour_primary').isEmpty ? null : _t('colour_primary'),
    accent: _t('colour_accent').isEmpty ? null : _t('colour_accent'),
    photo: _photo,
  );

  List<Widget> _you() => [
    _field('display_name', 'Display name', hint: 'Meera Shah, Counselling Psychologist'),
    _field(
      'qualification',
      'Qualification',
      hint: 'M.A. Clinical Psychology',
      help: 'As you want it shown. Never written for you.',
    ),
    _field(
      'registration_no',
      'Registration number (optional)',
      hint: 'RCI CRR A12345',
      help: 'Shown only if you enter it.',
    ),
    const Text('Specialties (1 to 3)', style: AppText.label),
    const SizedBox(height: 8),
    _chips(_options.specialties, _specialties, (v) => setState(() => _specialties = v), max: 3),
    _need('specialties'),
    const SizedBox(height: 16),
    const Text('Languages you create in', style: AppText.label),
    const SizedBox(height: 8),
    _chips(_options.languages, _languages, (v) => setState(() => _languages = v)),
    _need('languages'),
    const SizedBox(height: 16),
    _field('city', 'City', hint: 'Pune'),
    const SizedBox(height: 16),
    // Owner, 25 Dec 2026: crisis lines in reels, captions and guides follow the counsellor's country.
    DropdownButtonFormField<String>(
      key: const ValueKey('kit-country'),
      initialValue: _options.countries.any((c) => c.id == _country) ? _country : 'IN',
      isExpanded: true,
      decoration: const InputDecoration(
        labelText: 'Country where you practise',
        helperText: "Your reels, captions and guides show this country's crisis helpline.",
        helperMaxLines: 2,
      ),
      items: [
        for (final c in _options.countries)
          DropdownMenuItem(value: c.id, key: ValueKey('kit-country-${c.id}'), child: Text(c.name)),
      ],
      onChanged: (v) => setState(() => _country = v ?? 'IN'),
    ),
  ];

  List<Widget> _look() {
    final primary = _t('colour_primary');
    final light = RegExp(r'^#[0-9A-Fa-f]{6}$').hasMatch(primary) && contrastWithWhite(primary) < 4.5;
    return [
      Row(
        children: [
          CircleAvatar(
            radius: 30,
            backgroundColor: AppColors.lavender,
            backgroundImage: _photo == null ? null : MemoryImage(_photo!),
            child: _photo == null ? const Icon(Icons.person_outline, color: AppColors.royalPurple) : null,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Photo (required)', style: AppText.label),
                const Text('A clear, square photo of you.', style: AppText.caption),
                TextButton(
                  key: const ValueKey('bk-photo'),
                  onPressed: _busy ? null : () => _pickImage('photo'),
                  child: Text(_photo == null ? 'Choose photo' : 'Change photo'),
                ),
                _need('photo'),
              ],
            ),
          ),
        ],
      ),
      const SizedBox(height: 8),
      Row(
        children: [
          Container(
            width: 60,
            height: 60,
            decoration: BoxDecoration(color: AppColors.quiet, borderRadius: BorderRadius.circular(10)),
            child: _logo == null ? const Icon(Icons.image_outlined, color: AppColors.muted) : Image.memory(_logo!),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Logo (optional)', style: AppText.label),
                const Text('Without one, your name is used.', style: AppText.caption),
                Wrap(
                  children: [
                    TextButton(
                      onPressed: _busy ? null : () => _pickImage('logo'),
                      child: Text(_logo == null ? 'Add logo' : 'Change'),
                    ),
                    if (_logo != null) TextButton(onPressed: _busy ? null : _removeLogo, child: const Text('Remove')),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
      const SizedBox(height: 16),
      const Text('Colours', style: AppText.label),
      const SizedBox(height: 8),
      Wrap(
        spacing: 10,
        runSpacing: 10,
        children: [
          for (final p in _options.presets)
            Tooltip(
              message: p.name,
              child: InkWell(
                key: ValueKey('bk-preset-${p.name}'),
                borderRadius: BorderRadius.circular(24),
                onTap: () => setState(() {
                  _c['colour_primary']!.text = p.primary;
                  _c['colour_accent']!.text = p.accent;
                }),
                child: Container(
                  padding: const EdgeInsets.all(3),
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    border: Border.all(
                      color: _t('colour_primary').toUpperCase() == p.primary ? AppColors.ink : Colors.transparent,
                      width: 2,
                    ),
                  ),
                  child: CircleAvatar(
                    radius: 16,
                    backgroundColor: hexColor(p.primary, AppColors.royalPurple),
                    child: CircleAvatar(radius: 6, backgroundColor: hexColor(p.accent, AppColors.brandPink)),
                  ),
                ),
              ),
            ),
        ],
      ),
      const SizedBox(height: 14),
      Row(
        children: [
          Expanded(child: _field('colour_primary', 'Brand colour', hint: '#6A11BA')),
          const SizedBox(width: 12),
          Expanded(child: _field('colour_accent', 'Accent colour', hint: '#E83C7D')),
        ],
      ),
      if (light)
        const Padding(
          padding: EdgeInsets.only(bottom: 12),
          child: NoticeBanner(
            key: ValueKey('bk-contrast'),
            icon: Icons.contrast_rounded,
            tone: Tone.check,
            text: 'Your brand colour is light: white text on it will be hard to read. Choose a darker shade.',
          ),
        ),
      _preview(),
    ];
  }

  List<Widget> _contact() => [
    const Text('WhatsApp number', style: AppText.label),
    const SizedBox(height: 6),
    MobileNumberField(
      fieldKey: const ValueKey('bk-whatsapp'),
      initial: widget.kit.fields['whatsapp'] as String?,
      onChanged: (v) => setState(() => _whatsapp = v),
    ),
    _need('whatsapp'),
    const SizedBox(height: 4),
    const Text('Used on your free guides and lead page so people can reach you.', style: AppText.caption),
    const SizedBox(height: 16),
    _field(
      'booking_url',
      'Booking link (optional)',
      hint: 'https://app.yourcounselor.in/your-name',
      keyboard: TextInputType.url,
      help: 'Your YourCounselor booking page, or another booking link.',
    ),
    _field('website_url', 'Website (optional)', hint: 'https://', keyboard: TextInputType.url),
    _field('instagram_handle', 'Instagram (optional)', hint: 'meera.shah'),
    _field('facebook_url', 'Facebook page (optional)', hint: 'https://facebook.com/…', keyboard: TextInputType.url),
    _field('youtube_url', 'YouTube channel (optional)', hint: 'https://youtube.com/@…', keyboard: TextInputType.url),
    _field(
      'google_maps_url',
      'Google Maps link (optional)',
      hint: 'https://maps.app.goo.gl/…',
      keyboard: TextInputType.url,
      help: 'Needed later for the Google profile coach.',
    ),
  ];

  List<Widget> _voice() => [
    _field(
      'offer',
      'Your offer',
      hint: 'Free 15-minute discovery call',
      help: 'Something you do for people, never a promise about results ("cure", "guaranteed").',
    ),
    const Text('Tone', style: AppText.label),
    const SizedBox(height: 8),
    Wrap(
      spacing: 8,
      children: [
        for (final t in _options.tones)
          ChoiceChip(
            key: ValueKey('bk-tone-${t.id}'),
            label: Text(t.name),
            selected: _tone == t.id,
            onSelected: (_) => setState(() => _tone = t.id),
          ),
      ],
    ),
    _need('tone'),
    const SizedBox(height: 16),
    TextField(
      key: const ValueKey('bk-must-say'),
      controller: _mustSay,
      decoration: const InputDecoration(labelText: 'Always say (optional)', hintText: 'Separate with commas'),
    ),
    const SizedBox(height: 14),
    TextField(
      key: const ValueKey('bk-never-say'),
      controller: _neverSay,
      decoration: const InputDecoration(labelText: 'Never say (optional)', hintText: 'For example: cure, crazy'),
    ),
    const SizedBox(height: 24),
    const Text('Your free guides', style: AppText.sectionTitle),
    const SizedBox(height: 4),
    const Text(
      'How your 2-page guides look, and the session you offer in the booking box at the end of each one.',
      style: AppText.smallMuted,
    ),
    const SizedBox(height: 12),
    const Text('Branding', style: AppText.label),
    const SizedBox(height: 6),
    _choice(
      'bk-branding',
      const {
        'own': 'My brand (my colours)',
        'yc': 'YourCounselor series',
        'mixed': 'My colours + YourCounselor Verified',
      },
      _branding,
      (v) => _branding = v,
    ),
    const SizedBox(height: 14),
    _field('series_name', 'Guide series name (optional)', hint: 'Calm Notes by Meera'),
    _field(
      'guide_message',
      'Line in the booking box (optional)',
      hint: "Feeling burnt out? Let's talk it through.",
      maxLines: 2,
      help: 'On every guide, up to 220 characters. You can change it on any one guide.',
    ),
    const Text('Session you offer', style: AppText.label),
    const SizedBox(height: 6),
    _choice('bk-session', const {'free': 'Free', 'paid': 'Paid'}, _sessionKind, (v) => _sessionKind = v),
    const SizedBox(height: 10),
    Row(
      children: [
        Expanded(
          child: TextField(
            key: const ValueKey('bk-session-minutes'),
            controller: _minutes,
            keyboardType: TextInputType.number,
            decoration: const InputDecoration(labelText: 'Minutes', hintText: '15'),
          ),
        ),
        if (_sessionKind == 'paid') ...[
          const SizedBox(width: 12),
          Expanded(
            child: TextField(
              key: const ValueKey('bk-session-price'),
              controller: _price,
              keyboardType: TextInputType.number,
              decoration: const InputDecoration(labelText: 'Price (₹)', hintText: '500'),
            ),
          ),
        ],
      ],
    ),
    const SizedBox(height: 10),
    _choice(
      'bk-mode',
      const {'online': 'Online (video)', 'in_person': 'In person', 'both': 'Both'},
      _sessionMode,
      (v) => _sessionMode = v,
    ),
    const SizedBox(height: 6),
    const Text(
      'The booking box links to your YourCounselor booking page (with its QR code) when booking is switched on, '
      'otherwise to your booking link or WhatsApp.',
      style: AppText.caption,
    ),
    const SizedBox(height: 16),
    _preview(),
  ];

  @override
  Widget build(BuildContext context) {
    final last = _page == _pages.length - 1;
    return Scaffold(
      appBar: AppBar(title: Text('Brand Kit · ${_pages[_page]}')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
        children: [
          Row(
            children: [
              for (var i = 0; i < _pages.length; i++)
                Expanded(
                  child: Container(
                    margin: const EdgeInsets.symmetric(horizontal: 2),
                    height: 4,
                    decoration: BoxDecoration(
                      color: i <= _page ? AppColors.royalPurple : AppColors.line,
                      borderRadius: BorderRadius.circular(2),
                    ),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 16),
          ...switch (_page) {
            0 => _you(),
            1 => _look(),
            2 => _contact(),
            _ => _voice(),
          },
        ],
      ),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 12),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              // Shown above the buttons, so it is seen however long the page is.
              if (_error != null)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Text(
                    _error!,
                    key: const ValueKey('bk-error'),
                    style: const TextStyle(color: AppColors.crisis),
                  ),
                ),
              Row(
                children: [
                  if (_page > 0)
                    Expanded(
                      child: OutlinedButton(
                        onPressed: _busy
                            ? null
                            : () => setState(() {
                                _page--;
                                _error = null;
                              }),
                        child: const Text('Back'),
                      ),
                    ),
                  if (_page > 0) const SizedBox(width: 12),
                  Expanded(
                    flex: 2,
                    child: FilledButton(
                      key: const ValueKey('bk-next'),
                      onPressed: _busy ? null : () => _saveAndGo(_page + 1),
                      child: Text(last ? 'Save Brand Kit' : 'Save and continue'),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
