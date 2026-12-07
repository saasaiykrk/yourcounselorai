/// What the browser version (the web panel at /web/) does differently from the phone app: Razorpay's web
/// checkout, downloading PDFs, and showing education pages in a frame. On Android and iOS these are
/// never called (see [kIsWeb] checks at each use); the stub only keeps the phone build compiling.
library;

export 'web_bridge_stub.dart' if (dart.library.js_interop) 'web_bridge_web.dart';
