import 'dart:typed_data';

import 'package:flutter/widgets.dart';

import '../api/billing_models.dart';
import '../billing/payment_gateway.dart';

/// Phone builds: never called (each use is behind kIsWeb).
Future<CheckoutResult> razorpayWebCheckout(CheckoutDetails d) async =>
    const CheckoutFailed('Payments in the browser are only available in the web panel.');

/// Phone builds: never called (each use is behind kIsWeb).
Future<void> downloadPdf(Uint8List bytes, String fileName) async {}

/// Phone builds: never called (each use is behind kIsWeb).
Widget educationFrame({required Uri url, required void Function(Uri? page) onBuy, Key? key}) => const SizedBox.shrink();
