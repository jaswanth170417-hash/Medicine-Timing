import 'dart:math' as math;
import 'dart:ui' show ImageFilter;

import 'package:material_ui/material_ui.dart';

/// Shared design tokens inspired by the calm deep-teal & mist medication UI.
class MedPalette {
  const MedPalette._();

  static const deepTeal = Color(0xff0f766e);
  static const primaryTeal = Color(0xff0f766e);
  static const midTeal = Color(0xff0f766e);
  static const mistTeal = Color(0xff99c9c2);
  static const mint = Color(0xffe6f4f1);
  static const mintGlow = Color(0xffc5e8e1);
  static const lightMint = Color(0xffe6f4f1);
  static const lightBg = Color(0xffffffff);
  static const lightTile = Color(0xffe6f4f1);
  static const darkBg = Color(0xff0f2a33);
  static const darkCard = Color(0xff183b44);
  static const darkTile = Color(0xff214650);
  static const ink = Color(0xff0f2a33);
  static const muted = Color(0xff405e66);
  static const darkMuted = Color(0xffb4ced1);
  static const amber = Color(0xfff59e0b);
  static const coral = Color(0xfff43f5e);

  static bool isDark(BuildContext context) =>
      Theme.of(context).brightness == Brightness.dark;

  static Color pageBg(BuildContext context) =>
      isDark(context) ? darkBg : lightBg;

  static Color cardBg(BuildContext context) =>
      isDark(context) ? const Color(0xf5183b44) : const Color(0xffe6f4f1);

  static Color tileBg(BuildContext context) =>
      isDark(context) ? darkTile : lightTile;

  static Color primaryText(BuildContext context) =>
      isDark(context) ? Colors.white : ink;

  static Color secondaryText(BuildContext context) =>
      isDark(context) ? darkMuted : muted;

  static Color subtleBorder(BuildContext context) =>
      isDark(context) ? const Color(0xff36585a) : const Color(0xffd8e8e5);

  static List<BoxShadow> softShadow(BuildContext context) => isDark(context)
      ? const [
          BoxShadow(
            color: Color(0x38000000),
            blurRadius: 20,
            offset: Offset(0, 8),
          ),
        ]
      : const [
          BoxShadow(
            color: Color(0x140f766e),
            blurRadius: 24,
            offset: Offset(0, 10),
          ),
        ];

  static LinearGradient headerGradient(BuildContext context) =>
      isDark(context)
          ? const LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              colors: [
                Color(0xff183b44),
                Color(0xff214650),
                Color(0xff0f2a33),
                darkBg,
              ],
              stops: [0.0, 0.36, 0.72, 1.0],
            )
          : const LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              colors: [
                Color(0xff0f766e),
                Color(0xff0f766e),
                Color(0xffa9d5ce),
                lightBg,
              ],
              stops: [0.0, 0.28, 0.68, 1.0],
            );

  static const cardGradient = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: [Color(0xff0f766e), Color(0xff0f766e)],
  );
}

/// Full-bleed dark-teal-to-mist backdrop positioned behind the top of a screen.
class TealBackdrop extends StatelessWidget {
  final Widget child;
  final double gradientHeight;
  const TealBackdrop({
    super.key,
    required this.child,
    this.gradientHeight = 360,
  });

  @override
  Widget build(BuildContext context) {
    return ColoredBox(
      color: MedPalette.pageBg(context),
      child: Stack(
        children: [
          Positioned(
            top: 0,
            left: 0,
            right: 0,
            height: gradientHeight,
            child: DecoratedBox(
              decoration: BoxDecoration(
                gradient: MedPalette.headerGradient(context),
              ),
            ),
          ),
          child,
        ],
      ),
    );
  }
}

/// Circular elevated white (or frosted dark) icon button used in top headers.
class CircleHeaderButton extends StatelessWidget {
  final IconData icon;
  final String tooltip;
  final VoidCallback? onPressed;
  final bool frosted;
  final bool showDot;
  final double size;

  const CircleHeaderButton({
    super.key,
    required this.icon,
    required this.tooltip,
    required this.onPressed,
    this.frosted = false,
    this.showDot = false,
    this.size = 48,
  });

  @override
  Widget build(BuildContext context) {
    final bg = frosted
        ? Colors.white.withValues(alpha: 0.16)
        : (MedPalette.isDark(context) ? MedPalette.darkCard : Colors.white);
    final fg = frosted
        ? Colors.white
        : (MedPalette.isDark(context) ? Colors.white : MedPalette.deepTeal);
    return Tooltip(
      message: tooltip,
      child: Material(
        color: bg,
        shape: CircleBorder(
          side: frosted
              ? BorderSide(color: Colors.white.withValues(alpha: 0.24))
              : BorderSide.none,
        ),
        elevation: frosted ? 0 : 2,
        shadowColor: const Color(0x220f766e),
        child: InkWell(
          customBorder: const CircleBorder(),
          onTap: onPressed,
          child: SizedBox(
            width: size,
            height: size,
            child: Stack(
              alignment: Alignment.center,
              children: [
                Icon(icon, color: fg, size: 21),
                if (showDot)
                  Positioned(
                    top: 10,
                    right: 10,
                    child: Container(
                      width: 8,
                      height: 8,
                      decoration: BoxDecoration(
                        color: MedPalette.amber,
                        shape: BoxShape.circle,
                        border: Border.all(color: bg, width: 1.5),
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Diagonal hatch pattern for past days in the Timeline week strip.
class DiagonalHatchPainter extends CustomPainter {
  final Color lineColor;
  final Color fillColor;
  const DiagonalHatchPainter({
    required this.lineColor,
    required this.fillColor,
  });

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final radius = math.min(size.width, size.height) / 2;
    final path = Path()
      ..addOval(Rect.fromCircle(center: center, radius: radius));
    canvas.save();
    canvas.clipPath(path);
    canvas.drawRect(
      Offset.zero & size,
      Paint()..color = fillColor,
    );
    final stripe = Paint()
      ..color = lineColor
      ..strokeWidth = 1.25;
    for (double x = -size.height; x < size.width + size.height; x += 5.5) {
      canvas.drawLine(
        Offset(x, size.height),
        Offset(x + size.height, 0),
        stripe,
      );
    }
    canvas.restore();
  }

  @override
  bool shouldRepaint(DiagonalHatchPainter oldDelegate) =>
      oldDelegate.lineColor != lineColor || oldDelegate.fillColor != fillColor;
}

/// Animated luminous frosted-mint glass orb used on the AI Helper screen.
class GlowingMintOrb extends StatefulWidget {
  final double size;
  final bool thinking;
  const GlowingMintOrb({
    super.key,
    this.size = 116,
    this.thinking = false,
  });

  @override
  State<GlowingMintOrb> createState() => _GlowingMintOrbState();
}

class _GlowingMintOrbState extends State<GlowingMintOrb>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 2800),
  );

  @override
  void initState() {
    super.initState();
    _controller.repeat(reverse: true);
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.disableAnimationsOf(context);
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, _) {
        final t = reduceMotion ? 0.4 : _controller.value;
        final scale = widget.thinking ? (0.94 + t * 0.12) : (0.97 + t * 0.05);
        return Transform.scale(
          scale: scale,
          child: SizedBox.square(
            dimension: widget.size,
            child: CustomPaint(
              painter: _GlassOrbPainter(pulse: t),
            ),
          ),
        );
      },
    );
  }
}

class _GlassOrbPainter extends CustomPainter {
  final double pulse;
  const _GlassOrbPainter({required this.pulse});

  @override
  void paint(Canvas canvas, Size size) {
    final c = Offset(size.width / 2, size.height / 2);
    final r = size.width * 0.36;

    // Outer ambient mint halo
    canvas.drawCircle(
      c,
      r * (1.36 + pulse * 0.08),
      Paint()
        ..color = MedPalette.mint.withValues(alpha: 0.24 + pulse * 0.14)
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 18),
    );

    // Subtle crisp dark outer rim shadow
    canvas.drawCircle(
      c.translate(0, 3),
      r * 1.03,
      Paint()
        ..color = const Color(0x330f766e)
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 8),
    );

    // Glass sphere body
    final sphereRect = Rect.fromCircle(center: c, radius: r);
    final bodyPaint = Paint()
      ..shader = RadialGradient(
        center: const Alignment(-0.22, -0.25),
        radius: 0.95,
        colors: [
          const Color(0xffc9f8ef),
          const Color(0xff80d4c8),
          const Color(0xff3e8d87),
          const Color(0xff1c4d52),
        ],
        stops: const [0.0, 0.42, 0.78, 1.0],
      ).createShader(sphereRect);
    canvas.drawCircle(c, r, bodyPaint);

    // Inner bright mint core refraction
    canvas.save();
    canvas.clipPath(Path()..addOval(sphereRect));
    canvas.drawOval(
      Rect.fromCenter(
        center: c.translate(0, r * 0.05),
        width: r * 1.48,
        height: r * 1.28,
      ),
      Paint()
        ..shader = RadialGradient(
          colors: [
            Colors.white.withValues(alpha: 0.62),
            MedPalette.mintGlow.withValues(alpha: 0.32),
            Colors.transparent,
          ],
        ).createShader(sphereRect),
    );

    // Left glass crescent highlight
    canvas.drawArc(
      Rect.fromCircle(center: c, radius: r * 0.86),
      math.pi * 0.92,
      math.pi * 0.56,
      false,
      Paint()
        ..color = Colors.white.withValues(alpha: 0.72)
        ..style = PaintingStyle.stroke
        ..strokeWidth = r * 0.08
        ..strokeCap = StrokeCap.round
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 1.5),
    );

    // Top-right specular bubble reflection
    canvas.drawOval(
      Rect.fromCenter(
        center: c.translate(r * 0.34, -r * 0.38),
        width: r * 0.24,
        height: r * 0.14,
      ),
      Paint()
        ..color = Colors.white.withValues(alpha: 0.8)
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 1.2),
    );

    // Bottom rim caustic glow
    canvas.drawArc(
      Rect.fromCircle(center: c, radius: r * 0.82),
      math.pi * 0.15,
      math.pi * 0.42,
      false,
      Paint()
        ..color = const Color(0xffd7fff8).withValues(alpha: 0.78)
        ..style = PaintingStyle.stroke
        ..strokeWidth = r * 0.06
        ..strokeCap = StrokeCap.round
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 2),
    );
    canvas.restore();

    // Fine outer metallic-glass rim
    canvas.drawCircle(
      c,
      r,
      Paint()
        ..color = const Color(0x8810353b)
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.4,
    );
  }

  @override
  bool shouldRepaint(_GlassOrbPainter oldDelegate) =>
      oldDelegate.pulse != pulse;
}

/// Floating pill-shaped dark-teal bottom navigation bar matching the photo.
class FloatingPillNav extends StatelessWidget {
  final int selectedIndex;
  final List<(IconData, IconData, String)> items;
  final ValueChanged<int> onTap;

  const FloatingPillNav({
    super.key,
    required this.selectedIndex,
    required this.items,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final dark = MedPalette.isDark(context);
    return SafeArea(
      top: false,
      minimum: const EdgeInsets.only(bottom: 14, left: 6, right: 6),
      child: Center(
        heightFactor: 1,
        child: ClipRRect(
          borderRadius: BorderRadius.circular(36),
          child: BackdropFilter(
            filter: ImageFilter.blur(sigmaX: 4, sigmaY: 4),
            child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: dark
                  ? const [Color(0xee215258), Color(0xf00f2a33)]
                  : const [Color(0xee0f766e), Color(0xf00f766e)],
            ),
            borderRadius: BorderRadius.circular(36),
            border: Border.all(color: const Color(0x66ffffff)),
            boxShadow: const [
              BoxShadow(
                color: Color(0x400f766e),
                blurRadius: 24,
                offset: Offset(0, 10),
              ),
            ],
          ),
          child: Row(
            mainAxisSize: MainAxisSize.max,
            children: [
              for (var i = 0; i < items.length; i++) ...[
                if (i > 0) const SizedBox(width: 6),
                Expanded(child: _NavPillItem(
                  icon: items[i].$1,
                  selectedIcon: items[i].$2,
                  tooltip: items[i].$3,
                  active: i == selectedIndex,
                  onTap: () => onTap(i),
                )),
              ],
            ],
          ),
            ),
          ),
        ),
      ),
    );
  }
}

class _NavPillItem extends StatelessWidget {
  final IconData icon;
  final IconData selectedIcon;
  final String tooltip;
  final bool active;
  final VoidCallback onTap;

  const _NavPillItem({
    required this.icon,
    required this.selectedIcon,
    required this.tooltip,
    required this.active,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Tooltip(
      message: tooltip,
      child: Semantics(
        button: true,
        selected: active,
        label: tooltip,
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(22),
          child: AnimatedContainer(
            duration: MediaQuery.disableAnimationsOf(context) ? Duration.zero : const Duration(milliseconds: 220),
            curve: Curves.easeOutCubic,
            constraints: const BoxConstraints(minHeight: 56, minWidth: 48),
            decoration: BoxDecoration(
              color: active ? MedPalette.mint : Colors.transparent,
              borderRadius: BorderRadius.circular(22),
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(active ? selectedIcon : icon, size: 22,
                  color: active ? MedPalette.deepTeal : Colors.white),
                const SizedBox(height: 3),
                Text(tooltip, textAlign: TextAlign.center, maxLines: 2, overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600,
                    color: active ? MedPalette.deepTeal : Colors.white)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
