/// Growth Studio credits as the server sends them (GET /v1/growth/credits; app/billing_api.py growth_status).
/// Scale and BYOK Scale get one free script a day (India time); more come from a Growth pack. Learn is locked.
library;

int _int(Object? v) => (v as num?)?.toInt() ?? 0;

/// A Growth pack on sale: [credits] for [price] (paise or cents), valid [days].
class GrowthPackOffer {
  const GrowthPackOffer({
    required this.price,
    required this.credits,
    required this.days,
    this.currency = 'INR',
    this.name = 'Growth Studio credits',
  });

  factory GrowthPackOffer.fromJson(Map<String, dynamic> j) => GrowthPackOffer(
    price: _int(j['price']),
    credits: _int(j['credits']),
    days: _int(j['days']),
    currency: '${j['currency'] ?? 'INR'}',
    name: '${j['name'] ?? 'Growth Studio credits'}',
  );

  final int price;
  final int credits;
  final int days;
  final String currency;
  final String name;

  /// "12 months" for 365 days, otherwise "N days".
  String get validity => days == 365 ? '12 months' : '$days days';
}

class GrowthCredits {
  const GrowthCredits({
    this.pricing = false,
    this.locked = false,
    this.daily = false,
    this.dailyUsed = false,
    this.credits = 0,
    this.offer,
    this.message,
  });

  factory GrowthCredits.fromJson(Map<String, dynamic> j) => GrowthCredits(
    pricing: j['pricing'] == true,
    locked: j['locked'] == true,
    daily: j['daily'] == true,
    dailyUsed: j['daily_used'] == true,
    credits: _int(j['credits']),
    offer: j['offer'] is Map ? GrowthPackOffer.fromJson((j['offer'] as Map).cast<String, dynamic>()) : null,
    message: j['message'] as String?,
  );

  /// Plans are switched on (otherwise Growth Studio is free and nothing is shown).
  final bool pricing;

  /// Learn (or no plan): Growth Studio is in Scale; Practice can buy credits.
  final bool locked;

  /// Scale / BYOK Scale: one free script a day.
  final bool daily;
  final bool dailyUsed;
  final int credits;
  final GrowthPackOffer? offer;
  final String? message;

  /// Something can be written right now without paying.
  bool get canWrite => !pricing || (daily && !dailyUsed) || credits > 0;
}
