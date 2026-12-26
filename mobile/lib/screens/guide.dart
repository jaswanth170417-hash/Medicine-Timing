import 'package:google_sign_in/google_sign_in.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../services/api.dart';
import '../state/session.dart';
import '../widgets/appearance.dart';
import '../widgets/design_system.dart';
import 'account.dart';

class Splash extends StatelessWidget {
  const Splash({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        body: DecoratedBox(
          decoration: const BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              colors: [Color(0xff0f343a), Color(0xff154850), MedPalette.deepTeal],
            ),
          ),
          child: Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: Colors.white.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(32),
                    border: Border.all(
                      color: Colors.white.withValues(alpha: 0.22),
                    ),
                  ),
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(22),
                    child: Image.asset(
                      'assets/emblem.png',
                      width: 84,
                      height: 84,
                      semanticLabel: 'Medicine Timing',
                    ),
                  ),
                ),
                const SizedBox(height: 20),
                const Text(
                  'Medicine Timing',
                  style: TextStyle(
                    color: Colors.white,
                    fontSize: 24,
                    fontWeight: FontWeight.w700,
                    letterSpacing: -0.4,
                  ),
                ),
                const SizedBox(height: 6),
                const Text(
                  'Smart dose reminders & alarms',
                  style: TextStyle(
                    color: Color(0xffcde1df),
                    fontSize: 13.5,
                  ),
                ),
                const SizedBox(height: 24),
                SizedBox(
                  width: 132,
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(8),
                    child: const LinearProgressIndicator(
                      minHeight: 4,
                      color: MedPalette.mint,
                      backgroundColor: Color(0x33ffffff),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      );
}

class Guide extends StatefulWidget {
  const Guide({super.key});
  @override
  State<Guide> createState() => _GuideState();
}

class _GuideState extends State<Guide> {
  final _scroll = ScrollController();
  final _detailsKey = GlobalKey();

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  void _openAuthSheet(BuildContext context) {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: MedPalette.cardBg(context),
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(30)),
      ),
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(22, 14, 22, 24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Center(
                child: Container(
                  width: 40,
                  height: 4,
                  margin: const EdgeInsets.only(bottom: 18),
                  decoration: BoxDecoration(
                    color: MedPalette.subtleBorder(ctx),
                    borderRadius: BorderRadius.circular(4),
                  ),
                ),
              ),
              Text(
                'Welcome to Medicine Timing',
                textAlign: TextAlign.center,
                style: Theme.of(ctx).textTheme.titleLarge?.copyWith(
                      fontWeight: FontWeight.w700,
                    ),
              ),
              const SizedBox(height: 6),
              Text(
                'Use the same account on your phone and the website.',
                textAlign: TextAlign.center,
                style: TextStyle(color: MedPalette.secondaryText(ctx)),
              ),
              const SizedBox(height: 20),
              const Welcome(),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _googleSignIn(BuildContext context, Session s) async {
    if ((s.api.options['google_id'] ?? '') == '') {
      _openAuthSheet(context);
      return;
    }
    await s.run(() async {
      final google = GoogleSignIn.instance;
      await google.initialize(serverClientId: s.api.options['google_id']);
      final account = await google.authenticate();
      await s.api.submit('identity/google/', {
        'credential': account.authentication.idToken ?? '',
      }, '/dashboard/');
      await s.sync();
    });
  }

  @override
  Widget build(BuildContext context) {
    final s = context.watch<Session>();
    final te = s.telugu;
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final size = MediaQuery.sizeOf(context);
    final heroHeight = (size.height * 0.92).clamp(580.0, 820.0);

    Widget heading(String title) => Padding(
          padding: const EdgeInsets.only(top: 24, bottom: 10),
          child: Text(
            title,
            style: theme.textTheme.titleLarge?.copyWith(
              fontWeight: FontWeight.w700,
              color: MedPalette.primaryText(context),
            ),
          ),
        );

    return Scaffold(
      backgroundColor: MedPalette.pageBg(context),
      body: SingleChildScrollView(
        controller: _scroll,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Full-bleed illustrated hero matching the left phone in the photo
            SizedBox(
              height: heroHeight,
              child: Stack(
                fit: StackFit.expand,
                children: [
                  Image.asset(
                    'assets/hero_pills.jpg',
                    fit: BoxFit.cover,
                    alignment: Alignment.topCenter,
                    semanticLabel: 'Illustrated medicine capsules landscape',
                  ),
                  // Smooth bottom fade into deep teal (#0f3137)
                  const DecoratedBox(
                    decoration: BoxDecoration(
                      gradient: LinearGradient(
                        begin: Alignment.topCenter,
                        end: Alignment.bottomCenter,
                        stops: [0.0, 0.42, 0.72, 1.0],
                        colors: [
                          Color(0x280f3137),
                          Colors.transparent,
                          Color(0xc80f3137),
                          MedPalette.deepTeal,
                        ],
                      ),
                    ),
                  ),
                  // Subtle floating top bar (brand pill + language + theme toggles)
                  SafeArea(
                    child: Align(
                      alignment: Alignment.topCenter,
                      child: Padding(
                        padding: const EdgeInsets.fromLTRB(16, 10, 16, 0),
                        child: Row(
                          children: [
                            Container(
                              height: 38,
                              padding: const EdgeInsets.fromLTRB(6, 5, 12, 5),
                              decoration: BoxDecoration(
                                color: Colors.white.withValues(alpha: 0.18),
                                borderRadius: BorderRadius.circular(20),
                                border: Border.all(
                                  color: Colors.white.withValues(alpha: 0.28),
                                ),
                              ),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  ClipRRect(
                                    borderRadius: BorderRadius.circular(8),
                                    child: Image.asset(
                                      'assets/emblem.png',
                                      width: 24,
                                      height: 24,
                                    ),
                                  ),
                                  const SizedBox(width: 7),
                                  const Text(
                                    'Medicine Timing',
                                    style: TextStyle(
                                      color: Colors.white,
                                      fontWeight: FontWeight.w700,
                                      fontSize: 12.5,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            const Spacer(),
                            PopupMenuButton<bool>(
                              tooltip: 'Language / భాష',
                              onSelected: s.changeLanguage,
                              itemBuilder: (_) => const [
                                PopupMenuItem(
                                  value: false,
                                  child: Text('English'),
                                ),
                                PopupMenuItem(
                                  value: true,
                                  child: Text('తెలుగు'),
                                ),
                              ],
                              child: Container(
                                height: 38,
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 12,
                                ),
                                decoration: BoxDecoration(
                                  color: Colors.white.withValues(alpha: 0.18),
                                  borderRadius: BorderRadius.circular(20),
                                  border: Border.all(
                                    color: Colors.white.withValues(alpha: 0.28),
                                  ),
                                ),
                                child: Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    const Icon(
                                      Icons.language_rounded,
                                      size: 16,
                                      color: Colors.white,
                                    ),
                                    const SizedBox(width: 5),
                                    Text(
                                      te ? 'తె' : 'EN',
                                      style: const TextStyle(
                                        color: Colors.white,
                                        fontWeight: FontWeight.w600,
                                        fontSize: 12.5,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                            const SizedBox(width: 8),
                            Container(
                              width: 38,
                              height: 38,
                              decoration: BoxDecoration(
                                color: Colors.white.withValues(alpha: 0.18),
                                shape: BoxShape.circle,
                                border: Border.all(
                                  color: Colors.white.withValues(alpha: 0.28),
                                ),
                              ),
                              child: const IconTheme(
                                data: IconThemeData(
                                  color: Colors.white,
                                  size: 19,
                                ),
                                child: AppearanceButton(),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                  // Bottom hero copy + "Get started" pill + circular action icons
                  SafeArea(
                    top: false,
                    child: Align(
                      alignment: Alignment.bottomLeft,
                      child: Padding(
                        padding: const EdgeInsets.fromLTRB(22, 0, 22, 26),
                        child: ConstrainedBox(
                          constraints: const BoxConstraints(maxWidth: 520),
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              if (s.busy)
                                const Padding(
                                  padding: EdgeInsets.only(bottom: 12),
                                  child: LinearProgressIndicator(
                                    color: MedPalette.mint,
                                    backgroundColor: Color(0x33ffffff),
                                  ),
                                ),
                              if (s.error.isNotEmpty)
                                Container(
                                  margin: const EdgeInsets.only(bottom: 12),
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 12,
                                    vertical: 8,
                                  ),
                                  decoration: BoxDecoration(
                                    color: const Color(0x55e96e54),
                                    borderRadius: BorderRadius.circular(14),
                                  ),
                                  child: Text(
                                    s.error,
                                    style: const TextStyle(
                                      color: Colors.white,
                                      fontSize: 13,
                                    ),
                                  ),
                                ),
                              Text.rich(
                                TextSpan(
                                  children: [
                                    TextSpan(
                                      text: te
                                          ? 'మందులు వేసుకోవడం\nమర్చిపోకండి '
                                          : 'Never miss your\npills again ',
                                    ),
                                    const WidgetSpan(
                                      alignment: PlaceholderAlignment.middle,
                                      child: SizedBox(
                                        width: 30,
                                        height: 30,
                                        child: CustomPaint(
                                          painter: _HeroCapsuleIcon(),
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 34,
                                  height: 1.14,
                                  fontWeight: FontWeight.w700,
                                  letterSpacing: -0.8,
                                ),
                              ),
                              const SizedBox(height: 12),
                              Text(
                                te
                                    ? 'సమయానికి అలారాలతో మీ మందులను, రీఫిల్స్‌ను మరియు డాక్టర్ అపాయింట్‌మెంట్‌లను సులభంగా ట్రాక్ చేయండి.'
                                    : 'Stay on top of your healthcare with timely dose reminders and track every pill.',
                                style: const TextStyle(
                                  color: Color(0xffcde1df),
                                  fontSize: 14.5,
                                  height: 1.45,
                                ),
                              ),
                              const SizedBox(height: 22),
                              // Exact bottom CTA row from photo
                              Row(
                                children: [
                                  Expanded(
                                    child: Material(
                                      color: Colors.white.withValues(alpha: 0.14),
                                      shape: StadiumBorder(
                                        side: BorderSide(
                                          color: Colors.white.withValues(
                                            alpha: 0.85,
                                          ),
                                          width: 1.5,
                                        ),
                                      ),
                                      child: InkWell(
                                        customBorder: const StadiumBorder(),
                                        onTap: s.busy
                                            ? null
                                            : () => _openAuthSheet(context),
                                        child: SizedBox(
                                          height: 54,
                                          child: Center(
                                            child: Text(
                                              te ? 'ప్రారంభించండి' : 'Get started',
                                              style: const TextStyle(
                                                color: Colors.white,
                                                fontSize: 16,
                                                fontWeight: FontWeight.w600,
                                              ),
                                            ),
                                          ),
                                        ),
                                      ),
                                    ),
                                  ),
                                  const SizedBox(width: 12),
                                  Material(
                                    color: Colors.white.withValues(alpha: 0.14),
                                    shape: CircleBorder(
                                      side: BorderSide(
                                        color: Colors.white.withValues(
                                          alpha: 0.22,
                                        ),
                                      ),
                                    ),
                                    child: InkWell(
                                      customBorder: const CircleBorder(),
                                      onTap: s.busy
                                          ? null
                                          : () => _googleSignIn(context, s),
                                      child: const SizedBox(
                                        width: 54,
                                        height: 54,
                                        child: Center(
                                          child: Text(
                                            'G',
                                            style: TextStyle(
                                              color: Colors.white,
                                              fontSize: 20,
                                              fontWeight: FontWeight.w700,
                                            ),
                                          ),
                                        ),
                                      ),
                                    ),
                                  ),
                                  const SizedBox(width: 10),
                                  Material(
                                    color: Colors.white.withValues(alpha: 0.14),
                                    shape: CircleBorder(
                                      side: BorderSide(
                                        color: Colors.white.withValues(
                                          alpha: 0.22,
                                        ),
                                      ),
                                    ),
                                    child: InkWell(
                                      customBorder: const CircleBorder(),
                                      onTap: () {
                                        final ctx = _detailsKey.currentContext;
                                        if (ctx != null) {
                                          Scrollable.ensureVisible(
                                            ctx,
                                            duration: const Duration(
                                              milliseconds: 420,
                                            ),
                                            curve: Curves.easeOutCubic,
                                          );
                                        }
                                      },
                                      child: const SizedBox(
                                        width: 54,
                                        height: 54,
                                        child: Icon(
                                          Icons.keyboard_arrow_down_rounded,
                                          color: Colors.white,
                                          size: 26,
                                        ),
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
            // Below-the-fold account card + routine info + FAQs
            Center(
              key: _detailsKey,
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 560),
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(20, 24, 20, 36),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Container(
                        padding: const EdgeInsets.all(20),
                        decoration: BoxDecoration(
                          color: MedPalette.cardBg(context),
                          borderRadius: BorderRadius.circular(28),
                          boxShadow: MedPalette.softShadow(context),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Text(
                              te ? 'మీ ఖాతాలో ప్రవేశించండి' : 'Sign in or register',
                              style: theme.textTheme.titleLarge?.copyWith(
                                fontWeight: FontWeight.w700,
                                color: MedPalette.primaryText(context),
                              ),
                            ),
                            const SizedBox(height: 6),
                            Text(
                              'Use the same member account on mobile and web.',
                              style: TextStyle(
                                color: MedPalette.secondaryText(context),
                              ),
                            ),
                            const SizedBox(height: 16),
                            AbsorbPointer(
                              absorbing: s.busy,
                              child: const Welcome(),
                            ),
                          ],
                        ),
                      ),
                      heading('Your daily routine'),
                      Container(
                        padding: const EdgeInsets.all(16),
                        decoration: BoxDecoration(
                          color: MedPalette.cardBg(context),
                          borderRadius: BorderRadius.circular(26),
                          boxShadow: MedPalette.softShadow(context),
                        ),
                        child: Column(
                          children: [
                            for (final feature in const [
                              (
                                Icons.medication_outlined,
                                'Medicine reminders',
                                'Set dose times and track what you took.',
                              ),
                              (
                                Icons.calendar_month_outlined,
                                'Doctor appointments',
                                'Save visits you booked with your clinic.',
                              ),
                              (
                                Icons.inventory_2_outlined,
                                'Refill reminders',
                                'See when your supply is running low.',
                              ),
                              (
                                Icons.auto_awesome_outlined,
                                'Smart medicine helper',
                                'Quick summaries and dose lookup on your phone.',
                              ),
                            ])
                              ListTile(
                                contentPadding: const EdgeInsets.symmetric(
                                  vertical: 2,
                                ),
                                leading: CircleAvatar(
                                  backgroundColor: MedPalette.isDark(context)
                                      ? MedPalette.darkTile
                                      : MedPalette.lightMint,
                                  foregroundColor: colors.primary,
                                  child: Icon(feature.$1),
                                ),
                                title: Text(
                                  feature.$2,
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                                subtitle: Text(feature.$3),
                              ),
                          ],
                        ),
                      ),
                      heading('How it works'),
                      Container(
                        padding: const EdgeInsets.all(18),
                        decoration: BoxDecoration(
                          color: MedPalette.cardBg(context),
                          borderRadius: BorderRadius.circular(24),
                          boxShadow: MedPalette.softShadow(context),
                        ),
                        child: const Text(
                          '1. Create an account or sign in.\n2. Add your medicines and schedule.\n3. Enable reminders and review your day.',
                          style: TextStyle(height: 1.85, fontSize: 15),
                        ),
                      ),
                      heading('About Medicine Timing'),
                      Text(
                        'A personal organizer for the care plan you already follow. It does not provide medical advice.',
                        style: TextStyle(
                          color: MedPalette.secondaryText(context),
                          height: 1.5,
                        ),
                      ),
                      heading('Common questions'),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 16),
                        decoration: BoxDecoration(
                          color: MedPalette.cardBg(context),
                          borderRadius: BorderRadius.circular(24),
                          boxShadow: MedPalette.softShadow(context),
                        ),
                        child: Column(
                          children: [
                            for (final q in const [
                              (
                                'Can I use my website account?',
                                'Yes. Sign in with the same member email and password.',
                              ),
                              (
                                'Can I book appointments?',
                                'Book with your clinic first, then add the visit to your calendar.',
                              ),
                              (
                                'How do I get reminders?',
                                'Enable reminders in the app and allow notifications in Android settings.',
                              ),
                            ])
                              ExpansionTile(
                                tilePadding: EdgeInsets.zero,
                                shape: const Border(),
                                title: Text(
                                  q.$1,
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                                children: [
                                  Padding(
                                    padding: const EdgeInsets.only(bottom: 14),
                                    child: Align(
                                      alignment: Alignment.centerLeft,
                                      child: Text(q.$2),
                                    ),
                                  ),
                                ],
                              ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 20),
                      OutlinedButton.icon(
                        style: OutlinedButton.styleFrom(
                          minimumSize: const Size(0, 52),
                          shape: const StadiumBorder(),
                        ),
                        onPressed: () async {
                          final opened = await launchUrl(
                            Uri.parse('$site/#contact'),
                          );
                          if (!opened && context.mounted) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(
                                content: Text(
                                  'Open the website and select Contact.',
                                ),
                              ),
                            );
                          }
                        },
                        icon: const Icon(Icons.support_agent_rounded),
                        label: const Text('Contact support'),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _HeroCapsuleIcon extends CustomPainter {
  const _HeroCapsuleIcon();

  @override
  void paint(Canvas canvas, Size size) {
    canvas.save();
    canvas.translate(size.width / 2, size.height / 2);
    canvas.rotate(-0.62);
    final rect = RRect.fromRectAndRadius(
      Rect.fromCenter(
        center: Offset.zero,
        width: size.width * 0.92,
        height: size.height * 0.48,
      ),
      Radius.circular(size.height * 0.24),
    );
    canvas.drawRRect(rect, Paint()..color = const Color(0xfffbc02d));
    canvas.clipRRect(rect);
    canvas.drawRect(
      Rect.fromLTWH(
        -size.width * 0.5,
        -size.height * 0.3,
        size.width * 0.5,
        size.height * 0.6,
      ),
      Paint()..color = const Color(0xffef5350),
    );
    canvas.restore();
  }

  @override
  bool shouldRepaint(_HeroCapsuleIcon oldDelegate) => false;
}
