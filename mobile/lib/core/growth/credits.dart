/// Growth Studio credits as the server sends them (GET /v1/growth/credits; app/billing_api.py growth_status).
/// One wallet (owner, 26 Dec 2026): an AI script, a free-guide PDF, a remake and "Write these with AI" use 1 credit
/// each; an AI video edit 2 credits a minute. Scale gets 4 free credits a day, BYOK Scale 2 once its key is connected
/// (India time, used first, no carry-over). Anyone can buy: Scale and BYOK Scale top-ups and member packs, everyone
/// else packs of 50.
library;

int _int(Object? v) => (v as num?)?.toInt() ?? 0;

/// Something to buy: [credits] for [price] (paise or cents), valid [days]. [plan] "reel_pack" is the members' top-up
/// (1 to [maxQuantity] at a time); "growth_pack" a pack of 50 ([quantity] 1) or 100 ([quantity] 2).
class GrowthPackOffer {
  const GrowthPackOffer({
    required this.price,
    required this.credits,
    required this.days,
    this.currency = 'INR',
    this.name = 'Credits',
    this.plan = 'growth_pack',
    this.quantity = 1,
    this.maxQuantity = 1,
    this.best = false,
  });

  factory GrowthPackOffer.fromJson(Map<String, dynamic> j) => GrowthPackOffer(
    price: _int(j['price']),
    credits: _int(j['credits']),
    days: _int(j['days']),
    currency: '${j['currency'] ?? 'INR'}',
    name: '${j['name'] ?? 'Credits'}',
    plan: '${j['plan'] ?? 'growth_pack'}',
    quantity: j['quantity'] is num ? _int(j['quantity']) : 1,
    maxQuantity: j['max_quantity'] is num ? _int(j['max_quantity']) : 1,
    best: j['best'] == true,
  );

  final int price;
  final int credits;
  final int days;
  final String currency;
  final String name;
  final String plan;
  final int quantity;
  final int maxQuantity;

  /// The 100-credit pack for Scale and BYOK Scale: the lowest price per credit.
  final bool best;

  /// The members' top-up, bought 1 to [maxQuantity] at a time.
  bool get topUp => plan == 'reel_pack';

  /// "12 months" for 365 days, otherwise "N days".
  String get validity => days == 365 ? '12 months' : '$days days';
}

List<GrowthPackOffer> offersFrom(Object? list) => list is List
    ? [
        for (final o in list)
          if (o is Map) GrowthPackOffer.fromJson(o.cast<String, dynamic>()),
      ]
    : const [];

/// What each action uses (fixed in code on the server: app/billing.py CREDIT_COSTS).
class CreditCosts {
  const CreditCosts({this.script = 1, this.remake = 1, this.guide = 1, this.postTexts = 1, this.videoPerMinute = 2});

  factory CreditCosts.fromJson(Object? j) {
    if (j is! Map) return const CreditCosts();
    int v(String k, int d) => j[k] is num ? (j[k] as num).toInt() : d;
    return CreditCosts(
      script: v('script', 1),
      remake: v('remake', 1),
      guide: v('guide', 1),
      postTexts: v('post_texts', 1),
      videoPerMinute: v('video_per_minute', 2),
    );
  }

  final int script;
  final int remake;
  final int guide;
  final int postTexts;
  final int videoPerMinute;
}

/// "1 credit", "6 credits".
String creditsText(int n) => '$n credit${n == 1 ? '' : 's'}';

/// Credits for an AI video edit of [seconds]: 2 a minute, every started minute after a 10-second grace
/// (1:10 = 2, 1:11 = 4, 3:00 = 6). Mirrors app/billing.py video_credits; the server decides.
int videoCredits(num seconds, {int perMinute = 2, int graceSeconds = 10}) {
  final s = seconds < 0 ? 0 : seconds;
  final minutes = ((s - graceSeconds) / 60).ceil();
  return perMinute * (minutes < 1 ? 1 : minutes);
}

class GrowthCredits {
  const GrowthCredits({
    this.pricing = false,
    this.locked = false,
    this.daily = false,
    this.dailyUsed = false,
    this.dailyTotal = 0,
    this.dailyLeft = 0,
    this.credits = 0,
    this.offers = const [],
    this.message,
    this.own = true,
    this.ownKey = false,
    this.ownKeyLeft = 0,
    this.ownKeyReady = false,
    this.member = false,
    this.costs = const CreditCosts(),
  });

  factory GrowthCredits.fromJson(Map<String, dynamic> j) => GrowthCredits(
    pricing: j['pricing'] == true,
    locked: j['locked'] == true,
    daily: j['daily'] == true,
    dailyUsed: j['daily_used'] == true,
    dailyTotal: _int(j['daily_total']),
    dailyLeft: _int(j['daily_left']),
    credits: _int(j['credits']),
    offers: j['offers'] is List
        ? offersFrom(j['offers'])
        : [if (j['offer'] is Map) GrowthPackOffer.fromJson((j['offer'] as Map).cast<String, dynamic>())],
    message: j['message'] as String?,
    own: j['own'] != false,
    ownKey: j['own_key'] == true,
    ownKeyLeft: _int(j['own_key_left']),
    ownKeyReady: j['own_key_ready'] == true,
    member: j['member'] == true,
    costs: CreditCosts.fromJson(j['costs']),
  );

  /// Plans are switched on (otherwise Growth Studio is free and nothing is shown).
  final bool pricing;

  /// Nothing on sale and no credits: only the plans can open Growth Studio.
  final bool locked;

  /// Free credits every day (Scale 4; BYOK Scale 2 once its key is connected), and whether today's are all used.
  final bool daily;
  final bool dailyUsed;
  final int dailyTotal;
  final int dailyLeft;

  /// Every credit they can use now: today's free ones and bought ones.
  final int credits;
  final List<GrowthPackOffer> offers;
  final String? message;

  /// Pasting your own script and downloading or sharing a recorded video (owner, 24 Dec 2026): Scale or BYOK
  /// Scale, or any credits left.
  final bool own;

  /// BYOK Scale: scripts and guides run on the counsellor's own Gemini key, no credits, up to 30 a day.
  final bool ownKey;
  final int ownKeyLeft;

  /// BYOK Scale's own Gemini key is saved and working. Without it nothing AI runs on it (owner, 26 Dec 2026).
  final bool ownKeyReady;

  /// Scale or BYOK Scale: top-ups and member prices.
  final bool member;
  final CreditCosts costs;

  /// The first thing on sale (members: the top-up; others: 50 credits).
  GrowthPackOffer? get offer => offers.isEmpty ? null : offers.first;

  /// Bought credits (what is left after today's free ones).
  int get bought => (credits - dailyLeft).clamp(0, credits);

  /// Something can be written right now without paying.
  bool get canWrite => !pricing || (ownKey ? ownKeyReady && ownKeyLeft > 0 : credits > 0);

  /// After an action: "Used 1 credit · 5 left".
  String usedNote(int used) => 'Used ${creditsText(used)} · $credits left';
}

/// Why own scripts and raw video downloads are closed (server: app/growth/scripts_api.OWN_LOCKED).
const ownLockedMessage =
    'Pasting your own script and downloading your recorded videos are in Scale and BYOK Scale, or open while you '
    'have credits. Buy credits or choose a plan to use them.';
