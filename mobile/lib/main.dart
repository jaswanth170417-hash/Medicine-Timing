import 'widgets/appearance.dart';

import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:timezone/data/latest.dart' as tz;

import 'state/session.dart';
import 'screens/guide.dart';
import 'screens/account.dart';
import 'screens/medicines.dart';
import 'screens/timeline.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  tz.initializeTimeZones();
  runApp(
    ChangeNotifierProvider(
      create: (_) => Session()..boot(),
      child: const MedicineApp(),
    ),
  );
}

class MedicineApp extends StatelessWidget {
  const MedicineApp({super.key});
  @override
  Widget build(BuildContext context) {
    final theme = context.select<Session, String?>(
      (s) => s.profile['theme'] ?? s.localTheme,
    );
    ThemeData style(Brightness b) => ThemeData(
      colorScheme: ColorScheme.fromSeed(
        seedColor: const Color(0xff2563eb),
        brightness: b,
        primary: b == Brightness.light
            ? const Color(0xff005aab)
            : const Color(0xff93caff),
        onPrimary: b == Brightness.light
            ? Colors.white
            : const Color(0xff06203b),
      ),
      navigationBarTheme: NavigationBarThemeData(
        height: 72,
        elevation: 0,
        backgroundColor: b == Brightness.light
            ? Colors.white
            : const Color(0xff11253b),
        indicatorColor: b == Brightness.light
            ? const Color(0xffdceeff)
            : const Color(0xff164979),
      ),
      appBarTheme: AppBarTheme(
        backgroundColor: b == Brightness.light
            ? const Color(0xfff8fafc)
            : const Color(0xff0b192e),
        centerTitle: false,
        titleTextStyle: TextStyle(
          color: b == Brightness.light ? const Color(0xff102f52) : Colors.white,
          fontSize: 20,
          fontWeight: FontWeight.bold,
        ),
      ),
      scaffoldBackgroundColor: b == Brightness.light
          ? const Color(0xfff8fafc)
          : const Color(0xff0b192e),
      inputDecorationTheme: const InputDecorationTheme(
        filled: true,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.all(Radius.circular(10)),
          borderSide: BorderSide.none,
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.all(Radius.circular(10)),
          borderSide: BorderSide(color: Color(0xff2879cd), width: 2),
        ),
      ),
      cardTheme: CardThemeData(
        elevation: 2,
        shadowColor: const Color(0x25112f50),
        color: b == Brightness.light ? Colors.white : const Color(0xff142d4e),
        margin: const EdgeInsets.symmetric(vertical: 6),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: BorderSide(
            color: b == Brightness.light
                ? const Color(0xffdce7ef)
                : const Color(0xff304455),
          ),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size(70, 52),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(10),
          ),
        ),
      ),
    );
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: 'Medicine-Timing',
      theme: style(Brightness.light),
      darkTheme: style(Brightness.dark),
      themeMode: theme == null
          ? ThemeMode.system
          : theme == 'dark'
          ? ThemeMode.dark
          : ThemeMode.light,
      home: const Shell(),
    );
  }
}

class Shell extends StatefulWidget {
  const Shell({super.key});
  @override
  State<Shell> createState() => _ShellState();
}

class _ShellState extends State<Shell> {
  int page = 0;
  late final AppLifecycleListener listener;
  late final Timer timer;
  @override
  void initState() {
    super.initState();
    listener = AppLifecycleListener(onResume: refresh);
    timer = Timer.periodic(const Duration(minutes: 1), (_) {
      if (WidgetsBinding.instance.lifecycleState == AppLifecycleState.resumed &&
          ModalRoute.of(context)?.isCurrent == true &&
          context.read<Session>().signed) {
        refresh();
      }
    });
  }

  @override
  void dispose() {
    listener.dispose();
    timer.cancel();
    super.dispose();
  }

  Future<void> refresh() async {
    final s = context.read<Session>();
    if (!s.signed) {
      if (!s.busy) await s.boot();
      return;
    }
    await s.run(() async {
      await s.sync();
      if (page == 2 || page == 3) await s.past();
    });
  }

  @override
  Widget build(BuildContext c) {
    final s = c.watch<Session>();
    if (!s.ready) {
      return const Splash();
    }
    if (s.intro && !s.signed) return const Guide();
    if (!s.signed) page = 0;
    const names = ['Home', 'Medicines', 'Calendar', 'History', 'Profile'];
    const selectedIcons = [
      Icons.home_rounded,
      Icons.medication_rounded,
      Icons.calendar_month_rounded,
      Icons.history_toggle_off_rounded,
      Icons.person_rounded,
    ];
    const icons = [
      Icons.home_outlined,
      Icons.medication_outlined,
      Icons.calendar_month_outlined,
      Icons.history_rounded,
      Icons.person_outline,
    ];
    return Scaffold(
      appBar: AppBar(
        leading: Padding(
          padding: const EdgeInsets.all(9),
          child: ClipOval(child: Image.asset('assets/emblem.png')),
        ),
        titleSpacing: 0,
        title: FittedBox(
          fit: BoxFit.scaleDown,
          child: Text(s.signed && page != 0 ? names[page] : 'Medicine-Timing'),
        ),
        actions: [
          const AppearanceButton(),
          if (s.signed)
            IconButton(
              tooltip: 'Reminders',
              icon: const Icon(Icons.notifications_outlined),
              onPressed: () => Navigator.push(
                c,
                MaterialPageRoute(
                  builder: (_) => Scaffold(
                    appBar: AppBar(title: const Text('Reminders')),
                    body: const SafeArea(
                      child: SingleChildScrollView(
                        padding: EdgeInsets.all(16),
                        child: Timeline(false, alerts: true),
                      ),
                    ),
                  ),
                ),
              ),
            ),
          if (!s.signed)
            IconButton(
              onPressed: s.busy ? null : refresh,
              icon: const Icon(Icons.refresh),
              tooltip: 'Sync',
            ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            if (s.busy) const LinearProgressIndicator(),
            if (s.error != '')
              TextButton(
                onPressed: refresh,
                child: Text(
                  '${s.error}  Refresh',
                  style: TextStyle(color: Theme.of(c).colorScheme.error),
                ),
              ),
            Expanded(
              child: AbsorbPointer(
                absorbing: s.busy,
                child: RefreshIndicator(
                  onRefresh: refresh,
                  child: ListView(
                    key: ValueKey(page),
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.all(16),
                    children: [
                      Center(
                        child: ConstrainedBox(
                          constraints: const BoxConstraints(maxWidth: 680),
                          child: s.signed
                              ? const [
                                  Timeline(false),
                                  Medicines(),
                                  Timeline(true, calendar: true),
                                  Timeline(true),
                                  Account(),
                                ][page]
                              : const Welcome(),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
      bottomNavigationBar: !s.signed
          ? null
          : NavigationBar(
              selectedIndex: page,
              labelBehavior: MediaQuery.sizeOf(c).width < 480
                  ? NavigationDestinationLabelBehavior.onlyShowSelected
                  : NavigationDestinationLabelBehavior.alwaysShow,
              onDestinationSelected: (i) {
                if (s.busy) return;
                setState(() => page = i);
                if (i == 2 || i == 3) {
                  s.selected = i == 2 ? s.today : null;
                  s.filter = null;
                  s.history = [];
                  s.run(s.past);
                }
              },
              destinations: [
                for (int i = 0; i < 5; i++)
                  NavigationDestination(
                    icon: Icon(icons[i]),
                    selectedIcon: Icon(selectedIcons[i]),
                    tooltip: names[i],
                    label: names[i],
                  ),
              ],
            ),
    );
  }
}
