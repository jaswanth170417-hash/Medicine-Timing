import 'package:google_sign_in/google_sign_in.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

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
          colors: [Color(0xff0f766e), Color(0xff0f766e), MedPalette.deepTeal],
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
                border: Border.all(color: Colors.white.withValues(alpha: 0.22)),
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
              style: TextStyle(color: Color(0xffcde1df), fontSize: 13.5),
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
  int _slide = 0;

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
                style: Theme.of(ctx).textTheme.titleLarge
                    ?.copyWith(fontWeight: FontWeight.w700),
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
    final session = context.watch<Session>();
    final te = session.telugu;
    const gold = Color(0xfff59e0b);
    final features = [
      (
        Icons.alarm_outlined,
        te ? 'మందుల రిమైండర్లు' : 'Dose reminders',
        te ? 'సమయానికి మందులు వేసుకోండి.' : 'See when your next dose is due.',
      ),
      (
        Icons.calendar_today_outlined,
        te ? 'అపాయింట్‌మెంట్లు' : 'Appointments',
        te ? 'మీ తదుపరి సందర్శనను చూడండి.' : 'Keep your next visit in view.',
      ),
      (
        Icons.medication_outlined,
        te ? 'రీఫిల్స్' : 'Refill tracking',
        te
            ? 'మందులు అయిపోకముందే రీఫిల్ చేయండి.'
            : 'See when to refill your medicines.',
      ),
    ];

    return Scaffold(
      backgroundColor: const Color(0xff0f2a33),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(vertical: 20),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 560),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 22),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Row(
                          children: [
                            ClipRRect(
                              borderRadius: BorderRadius.circular(10),
                              child: Image.asset(
                                'assets/emblem.png',
                                width: 38,
                                height: 38,
                              ),
                            ),
                            const SizedBox(width: 10),
                            const Expanded(
                              child: Text(
                                'Medicine Timing',
                                style: TextStyle(
                                  color: gold,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ),
                            PopupMenuButton<bool>(
                              tooltip: 'Language / భాష',
                              onSelected: session.changeLanguage,
                              icon: const Icon(
                                Icons.language_outlined,
                                color: gold,
                              ),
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
                            ),
                            const IconTheme(
                              data: IconThemeData(color: gold),
                              child: AppearanceButton(),
                            ),
                          ],
                        ),
                        const SizedBox(height: 32),
                        Text(
                          te
                              ? 'మీ మందులు, మీ షెడ్యూల్'
                              : 'Your medicines, on your schedule',
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 34,
                            height: 1.08,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(height: 22),
                        if (session.busy)
                          const LinearProgressIndicator(color: gold),
                        if (session.error.isNotEmpty)
                          Text(
                            session.error,
                            style: const TextStyle(color: Color(0xffffb4aa)),
                          ),
                        Wrap(
                          spacing: 10,
                          runSpacing: 8,
                          children: [
                            FilledButton(
                              style: FilledButton.styleFrom(
                                backgroundColor: MedPalette.mint,
                                foregroundColor: const Color(0xff0f2a33),
                              ),
                              onPressed: session.busy
                                  ? null
                                  : () => _openAuthSheet(context),
                              child: Text(te ? 'ప్రారంభించండి' : 'Get started'),
                            ),
                            if ((session.api.options['google_id'] ?? '')
                                .isNotEmpty)
                              OutlinedButton(
                                style: OutlinedButton.styleFrom(
                                  foregroundColor: gold,
                                  side: const BorderSide(color: gold),
                                ),
                                onPressed: session.busy
                                    ? null
                                    : () => _googleSignIn(context, session),
                                child: const Text('Continue with Google'),
                              ),
                          ],
                        ),
                        const SizedBox(height: 34),
                        Text(
                          te ? 'ఫీచర్లు' : 'Features',
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 20,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(height: 12),
                      ],
                    ),
                  ),
                  SizedBox(
                    height: 240,
                    child: PageView.builder(
                      itemCount: features.length,
                      onPageChanged: (index) => setState(() => _slide = index),
                      itemBuilder: (context, index) {
                        final (icon, title, description) = features[index];
                        return Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 22),
                          child: ClipRRect(
                            borderRadius: BorderRadius.circular(24),
                            child: Stack(
                              fit: StackFit.expand,
                              children: [
                                if (index == 0)
                                  Image.asset(
                                    'assets/hero_pills.jpg',
                                    fit: BoxFit.cover,
                                  )
                                else
                                  ColoredBox(
                                    color: index == 1
                                        ? const Color(0xff193933)
                                        : const Color(0xff23423b),
                                    child: Align(
                                      alignment: const Alignment(0, -.42),
                                      child: Icon(icon, color: gold, size: 86),
                                    ),
                                  ),
                                const DecoratedBox(
                                  decoration: BoxDecoration(
                                    gradient: LinearGradient(
                                      begin: Alignment.topCenter,
                                      end: Alignment.bottomCenter,
                                      colors: [
                                        Colors.transparent,
                                        Color(0xf20f2a33),
                                      ],
                                    ),
                                  ),
                                ),
                                Align(
                                  alignment: Alignment.bottomLeft,
                                  child: Padding(
                                    padding: const EdgeInsets.all(16),
                                    child: Text(
                                      '$title\n$description',
                                      style: const TextStyle(
                                        color: Colors.white,
                                        fontSize: 16,
                                      ),
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        );
                      },
                    ),
                  ),
                  const SizedBox(height: 12),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      for (var index = 0; index < features.length; index++)
                        Container(
                          width: _slide == index ? 20 : 7,
                          height: 7,
                          margin: const EdgeInsets.symmetric(horizontal: 4),
                          decoration: BoxDecoration(
                            color: _slide == index
                                ? gold
                                : const Color(0xff665333),
                            borderRadius: BorderRadius.circular(8),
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
    );
  }
}
