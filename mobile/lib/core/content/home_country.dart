import 'package:flutter/material.dart';

import 'countries.dart';

/// The country a counsellor chooses at sign-up (owner, 27 Dec 2026): India → prices in ₹; any other → US dollars.
/// The server decides (billing.currency_for), and locks it after a first payment. It also sets Growth Studio's
/// helpline country when the Brand Kit has none.
String countryNote(String iso) =>
    iso == 'IN' ? 'Prices in ₹, paid with an Indian card or UPI.' : 'Prices in US dollars, paid with your card.';

/// The country dropdown (sign-up and Edit profile): India first, then every country by name.
class CountryField extends StatelessWidget {
  const CountryField({super.key, required this.value, required this.onChanged});

  final String value;
  final ValueChanged<String> onChanged;

  @override
  Widget build(BuildContext context) => DropdownButtonFormField<String>(
    key: const ValueKey('country'),
    initialValue: kCountries.any((c) => c.iso == value) ? value : 'IN',
    isExpanded: true,
    menuMaxHeight: 420,
    items: [for (final c in kCountries) DropdownMenuItem(value: c.iso, child: Text('${c.flag}  ${c.name}'))],
    onChanged: (v) => onChanged(v ?? 'IN'),
  );
}
