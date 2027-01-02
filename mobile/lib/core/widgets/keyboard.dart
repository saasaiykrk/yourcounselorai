import 'package:flutter/material.dart';
import 'package:flutter/gestures.dart' show kTouchSlop;

/// Owner, 2 Jan 2027: a tap outside the text box being typed in closes the keyboard (on Android it used to stay up
/// until the phone's back button). It only listens, so it never takes a tap or a scroll from anything else: after
/// a tap (a short press that did not move) outside the focused text box, that text box lets go of the focus.
class TapOutsideClosesKeyboard extends StatefulWidget {
  const TapOutsideClosesKeyboard({super.key, required this.child});

  final Widget child;

  @override
  State<TapOutsideClosesKeyboard> createState() => _TapOutsideClosesKeyboardState();
}

class _TapOutsideClosesKeyboardState extends State<TapOutsideClosesKeyboard> {
  Offset? _down;

  void _up(PointerUpEvent e) {
    final down = _down;
    _down = null;
    if (down == null || (e.position - down).distance > kTouchSlop) return; // a scroll or a drag, not a tap
    final focus = FocusManager.instance.primaryFocus;
    final ctx = focus?.context;
    if (focus == null || ctx == null || !ctx.mounted) return;
    if (ctx.widget is! EditableText && ctx.findAncestorWidgetOfExactType<EditableText>() == null) return;
    final box = ctx.findRenderObject();
    if (box is RenderBox && box.hasSize && (box.localToGlobal(Offset.zero) & box.size).contains(e.position)) return;
    focus.unfocus();
  }

  @override
  Widget build(BuildContext context) => Listener(
    behavior: HitTestBehavior.translucent,
    onPointerDown: (e) => _down = e.position,
    onPointerCancel: (_) => _down = null,
    onPointerUp: _up,
    child: widget.child,
  );
}
