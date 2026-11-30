import 'dart:math';
import 'package:flutter/material.dart';

/// The Drishti orb: gradient sphere, soft halo, and a voice-wave glyph.
class Orb extends StatefulWidget {
  final double size;
  final bool listening;
  final bool busy;
  const Orb({super.key, required this.size, this.listening = false, this.busy = false});

  @override
  State<Orb> createState() => _OrbState();
}

class _OrbState extends State<Orb> with SingleTickerProviderStateMixin {
  late final _ctrl = AnimationController(vsync: this, duration: const Duration(milliseconds: 1600))..repeat();

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => SizedBox.square(
    dimension: widget.size,
    child: AnimatedBuilder(
      animation: _ctrl,
      builder: (_, _) => CustomPaint(painter: _OrbPainter(_ctrl.value, widget.listening, widget.busy)),
    ),
  );
}

class _OrbPainter extends CustomPainter {
  final double t;
  final bool listening;
  final bool busy;
  _OrbPainter(this.t, this.listening, this.busy);

  @override
  void paint(Canvas canvas, Size size) {
    final c = size.center(Offset.zero);
    final r = size.width * 0.38;
    final live = listening || busy;
    final colors = listening
        ? const [Color(0xFFFF8A9B), Color(0xFFE0407B), Color(0xFF6D28D9)]
        : const [Color(0xFF67E8F9), Color(0xFF4F7CFF), Color(0xFF6D28D9)];

    final halo = r * (live ? 1.12 + 0.18 * sin(t * 2 * pi).abs() : 1.12);
    canvas.drawCircle(c, halo, Paint()
      ..color = colors[1].withValues(alpha: 0.45)
      ..maskFilter = MaskFilter.blur(BlurStyle.normal, size.width * 0.09));

    final rect = Rect.fromCircle(center: c, radius: r);
    canvas.drawCircle(c, r, Paint()
      ..shader = RadialGradient(center: const Alignment(-0.45, -0.5), radius: 1.15, colors: colors).createShader(rect));
    canvas.drawCircle(c, r, Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = size.width * 0.018
      ..color = Colors.white.withValues(alpha: 0.55));

    if (busy) {
      canvas.drawArc(Rect.fromCircle(center: c, radius: r * 1.18), t * 2 * pi, pi * 0.7, false, Paint()
        ..style = PaintingStyle.stroke
        ..strokeCap = StrokeCap.round
        ..strokeWidth = size.width * 0.035
        ..color = Colors.white);
    }

    final bar = Paint()
      ..color = Colors.white
      ..strokeCap = StrokeCap.round
      ..strokeWidth = r * 0.13;
    const heights = [0.22, 0.48, 0.74, 0.48, 0.22];
    for (var i = 0; i < heights.length; i++) {
      final wave = listening ? 0.55 + 0.45 * sin(t * 4 * pi + i * 1.3).abs() : 1.0;
      final x = c.dx + (i - 2) * r * 0.26;
      final h = r * heights[i] * wave / 2;
      canvas.drawLine(Offset(x, c.dy - h), Offset(x, c.dy + h), bar);
    }
  }

  @override
  bool shouldRepaint(_OrbPainter old) => true;
}
