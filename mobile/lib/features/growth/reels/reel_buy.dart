import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../../core/api/billing_models.dart';
import '../../../core/growth/credits.dart';
import '../../../core/theme/app_theme.dart';

/// Scale and BYOK Scale's credit top-up (owner, 26 Dec 2026: "4 credits · ₹39"), 1 to the server's limit at a time:
/// − / + or type the number. Used in AI Reel Studio and on Plans & credits; the price comes from the server's offer.
class ReelBuyRow extends StatefulWidget {
  const ReelBuyRow({super.key, required this.offer, required this.onBuy, this.enabled = true});

  final GrowthPackOffer offer;
  final Future<void> Function(int quantity) onBuy;
  final bool enabled;

  @override
  State<ReelBuyRow> createState() => _ReelBuyRowState();
}

class _ReelBuyRowState extends State<ReelBuyRow> {
  final _field = TextEditingController(text: '1');
  bool _buying = false;

  @override
  void dispose() {
    _field.dispose();
    super.dispose();
  }

  int get _max => widget.offer.maxQuantity < 1 ? 1 : widget.offer.maxQuantity;

  int get _qty => (int.tryParse(_field.text) ?? 0).clamp(0, _max);

  void _set(int q) => setState(() => _field.text = '${q.clamp(1, _max)}');

  @override
  Widget build(BuildContext context) {
    final o = widget.offer;
    final q = _qty;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Wrap(
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 4,
          runSpacing: 8,
          children: [
            IconButton(
              key: const ValueKey('rs-qty-minus'),
              tooltip: 'One less',
              onPressed: q > 1 ? () => _set(_qty - 1) : null,
              icon: const Icon(Icons.remove_circle_outline),
            ),
            SizedBox(
              width: 64,
              child: TextField(
                key: const ValueKey('rs-qty'),
                controller: _field,
                textAlign: TextAlign.center,
                keyboardType: TextInputType.number,
                inputFormatters: [FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(2)],
                decoration: const InputDecoration(isDense: true, labelText: 'Top-ups'),
                onChanged: (_) => setState(() {}),
              ),
            ),
            IconButton(
              key: const ValueKey('rs-qty-plus'),
              tooltip: 'One more',
              onPressed: q < _max ? () => _set(_qty + 1) : null,
              icon: const Icon(Icons.add_circle_outline),
            ),
            const SizedBox(width: 8),
            FilledButton.tonal(
              key: const ValueKey('rs-buy'),
              onPressed: !widget.enabled || _buying || q < 1
                  ? null
                  : () async {
                      setState(() => _buying = true);
                      await widget.onBuy(q);
                      if (mounted) setState(() => _buying = false);
                    },
              child: Text(
                q < 1 ? 'Enter how many' : 'Buy ${o.credits * q} credits · ${formatMoney(o.price * q, o.currency)}',
              ),
            ),
          ],
        ),
        Text(
          '${o.credits} credits · ${formatMoney(o.price, o.currency)} each top-up × ${q < 1 ? 0 : q}. Up to $_max in one '
          'payment.',
          key: const ValueKey('rs-qty-sum'),
          style: AppText.caption,
        ),
      ],
    );
  }
}
