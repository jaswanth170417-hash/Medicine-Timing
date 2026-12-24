import 'package:url_launcher/url_launcher.dart';

import '../services/api.dart';
import '../widgets/appearance.dart';

import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../state/session.dart';

class Splash extends StatelessWidget {
  const Splash({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
    body: Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          ClipRRect(
            borderRadius: BorderRadius.circular(8),
            child: Image.asset(
              'assets/brand.png',
              width: 200,
              height: 200,
              semanticLabel: 'Medicine Timing',
            ),
          ),
          const SizedBox(height: 28),
          const SizedBox(width: 140, child: LinearProgressIndicator()),
        ],
      ),
    ),
  );
}

class Guide extends StatelessWidget {
  const Guide({super.key});
  @override
  Widget build(BuildContext context) {
    final s = context.watch<Session>();
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    void proceed() => s.run(() async {
      s.intro = false;
    });
    Widget heading(String title) => Padding(
      padding: const EdgeInsets.only(top: 24, bottom: 8),
      child: Text(
        title,
        style: theme.textTheme.titleLarge?.copyWith(
          fontWeight: FontWeight.bold,
        ),
      ),
    );
    return Scaffold(
      appBar: AppBar(
        leading: Padding(
          padding: const EdgeInsets.all(10),
          child: ClipRRect(
            borderRadius: BorderRadius.circular(8),
            child: Image.asset('assets/brand.png'),
          ),
        ),
        titleSpacing: 0,
        title: const FittedBox(
          fit: BoxFit.scaleDown,
          child: Text('Medicine-Timing'),
        ),
        actions: const [AppearanceButton()],
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(18, 12, 18, 32),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 560),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Container(
                    padding: const EdgeInsets.all(22),
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(24),
                      gradient: const LinearGradient(
                        colors: [Color(0xff141354), Color(0xff164593)],
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                      ),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Icon(
                          Icons.alarm_rounded,
                          color: Color(0xff69edd4),
                          size: 34,
                        ),
                        const SizedBox(height: 18),
                        Text(
                          'Never miss your medication.',
                          style: theme.textTheme.headlineMedium?.copyWith(
                            color: Colors.white,
                            fontWeight: FontWeight.bold,
                            height: 1.1,
                          ),
                        ),
                        const SizedBox(height: 12),
                        const Text(
                          'See your next dose, upcoming visits and refill reminders in one place.',
                          style: TextStyle(
                            color: Colors.white,
                            height: 1.5,
                            fontSize: 16,
                          ),
                        ),
                        const SizedBox(height: 20),
                        FilledButton.icon(
                          style: FilledButton.styleFrom(
                            backgroundColor: const Color(0xff69edd4),
                            foregroundColor: const Color(0xff081d45),
                          ),
                          onPressed: s.busy ? null : proceed,
                          icon: const Icon(Icons.arrow_forward_rounded),
                          label: const Text('Get started'),
                        ),
                      ],
                    ),
                  ),
                  TextButton(
                    onPressed: s.busy ? null : proceed,
                    child: const Text('Already a member? Sign in'),
                  ),
                  heading('Your daily routine'),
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
                      Icons.bar_chart_rounded,
                      'Reports and history',
                      'Review your weekly and monthly activity.',
                    ),
                  ])
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      leading: CircleAvatar(
                        backgroundColor: colors.primaryContainer,
                        foregroundColor: colors.onPrimaryContainer,
                        child: Icon(feature.$1),
                      ),
                      title: Text(feature.$2),
                      subtitle: Text(feature.$3),
                    ),
                  heading('How it works'),
                  const Text(
                    '1. Create an account or sign in.\n2. Add your medicines and schedule.\n3. Enable reminders and review your day.',
                    style: TextStyle(height: 1.8),
                  ),
                  heading('About Medicine-Timing'),
                  const Text(
                    'A personal organizer for the care plan you already follow. It does not provide medical advice.',
                  ),
                  heading('Common questions'),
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
                      title: Text(q.$1),
                      children: [
                        Padding(
                          padding: const EdgeInsets.only(bottom: 16),
                          child: Text(q.$2),
                        ),
                      ],
                    ),
                  const SizedBox(height: 18),
                  OutlinedButton.icon(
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
      ),
    );
  }
}
