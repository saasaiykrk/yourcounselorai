// Renewal reminder (owner, 26 Dec 2026): from 7 days before a plan ends, a pop-up when the app opens, at most once a
// day: renew by the month or the year right there, or "I'll do it later" (asked again the next day). Nothing is shown
// once the next period is already bought, while plans are off, or for a plan the counsellor cannot buy again.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:go_router/go_router.dart';

import '../../core/api/billing_models.dart';
import '../../core/billing/purchase.dart';
import '../../core/providers.dart';

/// Remembers the day the reminder was last shown (on this device).
abstract class RenewalReminderStore {
  Future<String?> lastShown();
  Future<void> shown(String day);
}

class SecureRenewalReminderStore implements RenewalReminderStore {
  static const _storage = FlutterSecureStorage();
  static const _key = 'renewal_reminder_day';

  @override
  Future<String?> lastShown() async {
    try {
      return await _storage.read(key: _key);
    } on Object {
      return null;
    }
  }

  @override
  Future<void> shown(String day) async {
    try {
      await _storage.write(key: _key, value: day);
    } on Object {
      // Not saved: at worst it is shown again on the next open.
    }
  }
}

final renewalReminderStoreProvider = Provider<RenewalReminderStore>((ref) => SecureRenewalReminderStore());

/// The day as "2026-12-26" (the phone's own date).
String reminderDay(DateTime now) =>
    '${now.year}-${now.month.toString().padLeft(2, '0')}-${now.day.toString().padLeft(2, '0')}';

/// What to say, or null when nothing is due: the plan ends within 7 days and no next period is bought yet.
String? renewalMessage(BillingStatus s, DateTime now) {
  final plan = s.plan;
  final ends = plan?.expiresAt;
  if (!s.enabled || plan == null || ends == null || plan.id == 'launch') return null;
  if (s.subscriptions.any((e) => e.state == 'scheduled')) return null; // already renewed
  final left = ends.toLocal().difference(now);
  if (left.isNegative || left > const Duration(days: 7)) return null;
  final what = plan.trial ? 'Your free months' : 'Your ${plan.name} plan';
  final day = MaterialLocalizationsDay.format(ends.toLocal());
  // Calendar days, so the number always agrees with the date shown.
  final e = ends.toLocal();
  final days = DateTime(e.year, e.month, e.day).difference(DateTime(now.year, now.month, now.day)).inDays;
  final when = switch (days) {
    <= 0 => 'today',
    1 => 'tomorrow',
    _ => 'in $days days',
  };
  return '$what ends $when ($day). Renew now so nothing stops.';
}

/// "3 Jan 2027".
class MaterialLocalizationsDay {
  static const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  static String format(DateTime d) => '${d.day} ${_months[d.month - 1]} ${d.year}';
}

/// Shows the reminder if it is due and not yet shown today. The plan to renew is the current one (on free months,
/// the plan they are on, e.g. Learn), by the month or the year, at the server's prices.
Future<void> maybeRemindRenewal(BuildContext context, WidgetRef ref, {DateTime? now}) async {
  final at = now ?? DateTime.now();
  final BillingStatus status;
  try {
    status = await ref.read(billingStatusProvider.future);
  } on Object {
    return;
  }
  final message = renewalMessage(status, at);
  if (message == null) return;
  final store = ref.read(renewalReminderStoreProvider);
  final today = reminderDay(at);
  if (await store.lastShown() == today) return;
  PlanOffer? offer;
  try {
    final plans = await ref.read(billingPlansProvider.future);
    offer = plans.plans.where((p) => p.id == status.plan!.id).firstOrNull;
  } on Object {
    offer = null;
  }
  await store.shown(today);
  if (!context.mounted) return;
  final currency = status.currency;
  final choice = await showDialog<String>(
    context: context,
    builder: (d) => AlertDialog(
      key: const ValueKey('renew-reminder'),
      title: const Text('Time to renew'),
      content: Text(message),
      actions: [
        TextButton(
          key: const ValueKey('renew-later'),
          onPressed: () => Navigator.pop(d),
          child: const Text("I'll do it later"),
        ),
        if (offer != null && offer.periods.contains('month'))
          OutlinedButton(
            key: const ValueKey('renew-month'),
            onPressed: () => Navigator.pop(d, 'month'),
            child: Text('Renew monthly · ${formatMoney(offer.priceMonth, currency)}'),
          ),
        if (offer != null && offer.periods.contains('year'))
          FilledButton(
            key: const ValueKey('renew-year'),
            onPressed: () => Navigator.pop(d, 'year'),
            child: Text('Renew yearly · ${formatMoney(offer.priceYear, currency)}'),
          ),
        if (offer == null)
          FilledButton(
            key: const ValueKey('renew-plans'),
            onPressed: () => Navigator.pop(d, 'plans'),
            child: const Text('See plans'),
          ),
      ],
    ),
  );
  if (choice == null || !context.mounted) return;
  if (choice == 'plans') {
    context.push('/pricing');
    return;
  }
  final flow = PurchaseFlow(ref.read(billingRepositoryProvider), ref.read(paymentGatewayProvider));
  final outcome = await flow.buy(plan: offer!.id, period: choice);
  ref.invalidate(billingStatusProvider);
  if (!context.mounted) return;
  final text = switch (outcome) {
    PurchaseDone() => 'Payment received. Your plan is renewed.',
    PurchaseCancelled() => 'Payment cancelled. Nothing was charged.',
    PurchasePending() => "Your payment is still being confirmed. You won't be charged twice.",
    PurchaseFailed(:final message) => message,
  };
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
}
