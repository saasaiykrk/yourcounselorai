import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/api/api_exceptions.dart';
import '../../core/api/api_models.dart';
import '../../core/providers.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/layout.dart';
import '../../core/widgets/surfaces.dart';

/// Account → Crisis numbers → My local crisis numbers (owner, 28 Dec 2026): up to 3 numbers for the counsellor's own
/// area, shown on their clinical crisis card as "Added by you, not checked by YourCounselor".
class OwnCrisisNumbersScreen extends ConsumerStatefulWidget {
  const OwnCrisisNumbersScreen({super.key});

  static const max = 3;

  @override
  ConsumerState<OwnCrisisNumbersScreen> createState() => _OwnCrisisNumbersScreenState();
}

class _OwnCrisisNumbersScreenState extends ConsumerState<OwnCrisisNumbersScreen> {
  final _rows = <(TextEditingController, TextEditingController)>[];
  bool _loaded = false;
  bool _busy = false;
  String? _error;

  void _fill(List<CrisisNumber> own) {
    if (_loaded) return;
    _loaded = true;
    for (final l in own.take(OwnCrisisNumbersScreen.max)) {
      _rows.add((TextEditingController(text: l.service), TextEditingController(text: l.number)));
    }
    if (_rows.isEmpty) _add();
  }

  void _add() => _rows.add((TextEditingController(), TextEditingController()));

  @override
  void dispose() {
    for (final (a, b) in _rows) {
      a.dispose();
      b.dispose();
    }
    super.dispose();
  }

  List<CrisisNumber> get _lines => [
    for (final (s, n) in _rows)
      if (s.text.trim().isNotEmpty || n.text.trim().isNotEmpty) (service: s.text.trim(), number: n.text.trim()),
  ];

  Future<void> _save() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(saveOwnCrisisLinesProvider)(_lines);
      ref.invalidate(meProvider);
      if (mounted) context.pop();
    } on BillingRefused catch (e) {
      if (mounted) setState(() => _error = e.message);
    } on NetworkProblem {
      if (mounted) setState(() => _error = "Couldn't reach YourCounselor. Check your connection and try again.");
    } catch (_) {
      if (mounted) setState(() => _error = 'Check each name and number and try again.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final me = ref.watch(meProvider);
    if (me.value != null) _fill(me.value!.crisis?.own ?? const []);
    return Scaffold(
      appBar: AppBar(title: const Text('My local crisis numbers')),
      body: !_loaded
          ? const Center(child: CircularProgressIndicator())
          : PageBody(
              gap: 14,
              actions: [
                FilledButton(
                  key: const ValueKey('own-crisis-save'),
                  onPressed: _busy ? null : _save,
                  child: const Text('Save'),
                ),
              ],
              children: [
                const Text(
                  'Add up to 3 numbers for your area, for example a local crisis line or your hospital\'s emergency '
                  'desk. They show on your crisis card as "Added by you, not checked by YourCounselor". Only you see '
                  'them.',
                  style: AppText.small,
                ),
                for (final (i, (service, number)) in _rows.indexed)
                  AppCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        TextField(
                          key: ValueKey('own-crisis-service-$i'),
                          controller: service,
                          maxLength: 40,
                          textCapitalization: TextCapitalization.sentences,
                          decoration: const InputDecoration(labelText: 'Service name', counterText: ''),
                        ),
                        const SizedBox(height: 8),
                        TextField(
                          key: ValueKey('own-crisis-number-$i'),
                          controller: number,
                          maxLength: 24,
                          keyboardType: TextInputType.phone,
                          decoration: const InputDecoration(labelText: 'Phone number', counterText: ''),
                        ),
                        Align(
                          alignment: Alignment.centerRight,
                          child: TextButton(
                            key: ValueKey('own-crisis-remove-$i'),
                            onPressed: () => setState(() {
                              _rows.removeAt(i);
                            }),
                            child: const Text('Remove'),
                          ),
                        ),
                      ],
                    ),
                  ),
                if (_rows.length < OwnCrisisNumbersScreen.max)
                  OutlinedButton.icon(
                    key: const ValueKey('own-crisis-add'),
                    icon: const Icon(Icons.add_rounded),
                    onPressed: () => setState(_add),
                    label: const Text('Add a number'),
                  ),
                if (_error != null) Text(_error!, style: const TextStyle(color: AppColors.crisis)),
              ],
            ),
    );
  }
}
