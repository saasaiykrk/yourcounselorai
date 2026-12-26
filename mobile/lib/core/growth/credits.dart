/// Growth Studio credits as the server sends them (GET /v1/growth/credits; app/billing_api.py growth_status).
/// Scale's daily pack: 1 script and 1 extra guide PDF a day (India time); BYOK Scale writes on its own Gemini key.
/// More come from a Growth pack. Learn is locked.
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
    this.own = true,
    this.pdfDaily = false,
    this.pdfDailyUsed = false,
    this.ownKey = false,
    this.ownKeyLeft = 0,
    this.ownKeyReady = false,
  });

  factory GrowthCredits.fromJson(Map<String, dynamic> j) => GrowthCredits(
    pricing: j['pricing'] == true,
    locked: j['locked'] == true,
    daily: j['daily'] == true,
    dailyUsed: j['daily_used'] == true,
    credits: _int(j['credits']),
    offer: j['offer'] is Map ? GrowthPackOffer.fromJson((j['offer'] as Map).cast<String, dynamic>()) : null,
    message: j['message'] as String?,
    own: j['own'] != false,
    pdfDaily: j['pdf_daily'] == true,
    pdfDailyUsed: j['pdf_daily_used'] == true,
    ownKey: j['own_key'] == true,
    ownKeyLeft: _int(j['own_key_left']),
    ownKeyReady: j['own_key_ready'] == true,
  );

  /// Plans are switched on (otherwise Growth Studio is free and nothing is shown).
  final bool pricing;

  /// Learn (or no plan): Growth Studio is in Scale; Practice can buy credits.
  final bool locked;

  /// Scale: one free script a day.
  final bool daily;
  final bool dailyUsed;
  final int credits;
  final GrowthPackOffer? offer;
  final String? message;

  /// Pasting your own script and downloading or sharing a recorded video (owner, 24 Dec 2026): Scale or BYOK
  /// Scale, or any credits left.
  final bool own;

  /// Scale's daily pack (owner, 26 Dec 2026): one more free-guide PDF a day (own script or a remake).
  final bool pdfDaily;
  final bool pdfDailyUsed;

  /// BYOK Scale: scripts and guides run on the counsellor's own Gemini key, no credits, up to 30 a day.
  final bool ownKey;
  final int ownKeyLeft;

  /// BYOK Scale's own Gemini key is saved and working. Without it nothing AI runs (owner, 26 Dec 2026).
  final bool ownKeyReady;

  /// Something can be written right now without paying.
  bool get canWrite => !pricing || (ownKey ? ownKeyReady && ownKeyLeft > 0 : (daily && !dailyUsed) || credits > 0);
}

/// Why own scripts and raw video downloads are closed (server: app/growth/scripts_api.OWN_LOCKED).
const ownLockedMessage =
    'Pasting your own script and downloading your recorded videos are in Scale and BYOK Scale, or open while you '
    'have credits. Buy a pack or choose a plan to use them.';
