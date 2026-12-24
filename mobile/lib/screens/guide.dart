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
          ClipOval(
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

class Guide extends StatefulWidget {
  const Guide({super.key});
  @override
  State<Guide> createState() => _GuideState();
}

class _GuideState extends State<Guide> {
  final pages = PageController();
  int index = 0;
  @override
  void dispose() {
    pages.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final s = context.read<Session>();
    Future<void> finish() async {
      await s.api.vault.write(key: 'intro', value: 'done');
      if (mounted) {
        await s.run(() async {
          s.intro = false;
        });
      }
    }

    return Scaffold(
      appBar: AppBar(
        title: const FittedBox(
          fit: BoxFit.scaleDown,
          child: Text('Medicine-Timing'),
        ),
        actions: [
          const AppearanceButton(),
          TextButton(onPressed: finish, child: const Text('Skip')),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: PageView.builder(
                controller: pages,
                itemCount: 3,
                onPageChanged: (v) => setState(() => index = v),
                itemBuilder: (c, i) => Center(
                  child: SingleChildScrollView(
                    padding: const EdgeInsets.all(28),
                    child: Column(
                      children: [
                        Stack(
                          alignment: Alignment.center,
                          children: [
                            const CircleAvatar(
                              radius: 100,
                              backgroundColor: Color(0xffeff6ff),
                            ),
                            Icon(
                              [
                                Icons.alarm_rounded,
                                Icons.calendar_month_rounded,
                                Icons.medication_rounded,
                              ][i],
                              size: 108,
                              color: const Color(0xff2563eb),
                            ),
                            Positioned(
                              right: 16,
                              bottom: 26,
                              child: CircleAvatar(
                                radius: 24,
                                backgroundColor: const Color(0xff15803d),
                                child: Icon(
                                  [
                                    Icons.notifications_active,
                                    Icons.done,
                                    Icons.add,
                                  ][i],
                                  color: Colors.white,
                                ),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 36),
                        Text(
                          [
                            'Never miss your medicine',
                            'Track your medication',
                            'Stay ahead of refills',
                          ][i],
                          textAlign: TextAlign.center,
                          style: Theme.of(c).textTheme.headlineMedium
                              ?.copyWith(fontWeight: FontWeight.bold),
                        ),
                        const SizedBox(height: 12),
                        Text(
                          [
                            'Set reminders for each scheduled dose.',
                            'Review taken, skipped and missed doses.',
                            'Get a warning when supplies run low.',
                          ][i],
                          textAlign: TextAlign.center,
                          style: Theme.of(c).textTheme.titleMedium,
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                for (int i = 0; i < 3; i++)
                  AnimatedContainer(
                    duration: const Duration(milliseconds: 200),
                    width: i == index ? 24 : 8,
                    height: 8,
                    margin: const EdgeInsets.all(4),
                    decoration: BoxDecoration(
                      color: i == index
                          ? const Color(0xff2563eb)
                          : Colors.blueGrey.shade300,
                      borderRadius: BorderRadius.circular(8),
                    ),
                  ),
              ],
            ),
            Padding(
              padding: const EdgeInsets.all(24),
              child: SizedBox(
                width: 420,
                child: FilledButton(
                  onPressed: index == 2
                      ? finish
                      : () => pages.nextPage(
                          duration: const Duration(milliseconds: 260),
                          curve: Curves.easeOut,
                        ),
                  child: Text(index == 2 ? 'Get started' : 'Continue'),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
