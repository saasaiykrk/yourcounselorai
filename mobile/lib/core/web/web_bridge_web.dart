import 'dart:async';
import 'dart:js_interop';
import 'dart:js_interop_unsafe';
import 'dart:typed_data';

import 'package:flutter/widgets.dart';
import 'package:web/web.dart' as web;

import '../api/billing_models.dart';
import '../billing/payment_gateway.dart';

// --- Razorpay Standard Checkout for the web -----------------------------------------------------------

const _checkoutJs = 'https://checkout.razorpay.com/v1/checkout.js';
Future<void>? _checkoutLoading;

Future<void> _loadCheckout() => _checkoutLoading ??= () {
  final done = Completer<void>();
  final script = web.HTMLScriptElement()
    ..src = _checkoutJs
    ..async = true;
  script.onload = ((web.Event _) => done.complete()).toJS;
  script.onerror = ((web.Event _) {
    _checkoutLoading = null; // allow another try
    if (!done.isCompleted) done.completeError(StateError('checkout.js did not load'));
  }).toJS;
  web.document.head!.append(script);
  return done.future;
}();

@JS('Razorpay')
extension type _Razorpay._(JSObject _) implements JSObject {
  external factory _Razorpay(JSObject options);
  external void open();
  external void on(String event, JSFunction callback);
}

String? _str(JSObject o, String key) {
  final v = o.getProperty<JSAny?>(key.toJS);
  return v != null && v.isA<JSString>() ? (v as JSString).toDart : null;
}

/// Opens Razorpay's checkout in the page. Like the phone version, what it reports is never proof of
/// payment: the server checks the signature and asks Razorpay itself.
Future<CheckoutResult> razorpayWebCheckout(CheckoutDetails d) async {
  try {
    await _loadCheckout();
  } catch (_) {
    return const CheckoutFailed("Couldn't open the payment screen. Check your connection and try again.");
  }
  final done = Completer<CheckoutResult>();
  var failedOnce = false;
  void finish(CheckoutResult r) {
    if (!done.isCompleted) done.complete(r);
  }

  final options =
      <String, Object?>{
            'key': d.key,
            'order_id': d.orderId,
            'amount': d.amount,
            'currency': d.currency,
            'name': d.name,
            'description': d.description,
            'theme': {'color': '#6A11BA'},
            'retry': {'enabled': true, 'max_count': 2},
          }.jsify()!
          as JSObject;
  options.setProperty(
    'handler'.toJS,
    ((JSObject r) {
      final (order, payment, signature) = (
        _str(r, 'razorpay_order_id'),
        _str(r, 'razorpay_payment_id'),
        _str(r, 'razorpay_signature'),
      );
      finish(
        order == null || payment == null || signature == null
            ? const CheckoutFailed('The payment screen returned an incomplete answer.')
            : CheckoutCompleted(orderId: order, paymentId: payment, signature: signature),
      );
    }).toJS,
  );
  final modal = JSObject();
  // Closed without paying. With retries on, a failed attempt keeps the window open; closing it after one
  // counts as a failure, not a cancel.
  modal.setProperty(
    'ondismiss'.toJS,
    (() => finish(
      failedOnce
          ? const CheckoutFailed('The payment did not go through. You have not been charged for this attempt.')
          : const CheckoutCancelled(),
    )).toJS,
  );
  options.setProperty('modal'.toJS, modal);
  try {
    final rzp = _Razorpay(options);
    rzp.on('payment.failed', ((JSAny? _) => failedOnce = true).toJS);
    rzp.open();
  } catch (_) {
    finish(const CheckoutFailed("Couldn't open the payment screen."));
  }
  return done.future;
}

// --- files ----------------------------------------------------------------------------------------------

/// Saves the PDF through the browser's download (it can be printed from there). Nothing is kept by the page.
Future<void> downloadPdf(Uint8List bytes, String fileName) async {
  final blob = web.Blob([bytes.toJS].toJS, web.BlobPropertyBag(type: 'application/pdf'));
  final url = web.URL.createObjectURL(blob);
  final a = web.HTMLAnchorElement()
    ..href = url
    ..download = fileName.endsWith('.pdf') ? fileName : '$fileName.pdf'
    ..style.display = 'none';
  web.document.body!.append(a);
  a.click();
  a.remove();
  Timer(const Duration(minutes: 1), () => web.URL.revokeObjectURL(url));
}

// --- education pages ------------------------------------------------------------------------------------

/// An education page in a frame. The pages come from this same server (/learn/), which lets them be
/// framed by the web panel only. When printing is locked, the page's own button asks for the purchase
/// ("yc:buy", see app/education.py) and [onBuy] runs.
Widget educationFrame({required Uri url, required void Function(Uri? page) onBuy, Key? key}) =>
    _EducationFrame(url: url, onBuy: onBuy, key: key);

class _EducationFrame extends StatefulWidget {
  const _EducationFrame({required this.url, required this.onBuy, super.key});

  final Uri url;
  final void Function(Uri? page) onBuy;

  @override
  State<_EducationFrame> createState() => _EducationFrameState();
}

class _EducationFrameState extends State<_EducationFrame> {
  web.HTMLIFrameElement? _frame;
  late final JSFunction _listener = ((web.MessageEvent e) {
    final frame = _frame;
    if (frame == null || e.origin != web.window.location.origin) return;
    if (!identical(e.source, frame.contentWindow)) return;
    final data = e.data;
    if (data != null && data.isA<JSObject>() && _str(data as JSObject, 'yc') == 'yc:buy') {
      widget.onBuy(Uri.tryParse(_str(data, 'page') ?? ''));
    }
  }).toJS;

  @override
  void initState() {
    super.initState();
    web.window.addEventListener('message', _listener);
  }

  @override
  void dispose() {
    web.window.removeEventListener('message', _listener);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => HtmlElementView.fromTagName(
    tagName: 'iframe',
    onElementCreated: (element) {
      final frame = element as web.HTMLIFrameElement;
      frame
        ..src = widget.url.toString()
        ..title = 'Education page'
        ..referrerPolicy = 'no-referrer'
        ..style.border = 'none'
        ..style.width = '100%'
        ..style.height = '100%';
      _frame = frame;
    },
  );
}
