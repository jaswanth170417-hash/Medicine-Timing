import 'dart:async';
import 'package:flutter/services.dart' show MethodChannel;

import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:timezone/data/latest.dart' as tz;

import 'screens/account.dart';
import 'screens/alarm.dart';
import 'screens/guide.dart';
import 'screens/helper.dart';
import 'screens/medicines.dart';
import 'screens/timeline.dart';
import 'state/session.dart';
import 'widgets/design_system.dart';

@pragma('vm:entry-point')
Future<void> refreshSchedule() async {
  WidgetsFlutterBinding.ensureInitialized();
  tz.initializeTimeZones();
  final session = Session();
  final api = session.api;
  try {
    if (await api.vault.read(key: 'alerts') != 'true') return;
    api.remember = false;
    api.background = true;
    await api.restore();
    if (!api.signed) return;
    await session.sync(background: true).timeout(const Duration(minutes: 2));
  } catch (_) {
    // Keep existing alarms during outages. JobScheduler retries next period.
  } finally {
    api.client.close(force: true);
    await const MethodChannel('medicine/schedule').invokeMethod<void>('done');
  }
}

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
    ThemeData style(Brightness b) {
      final isLight = b == Brightness.light;
      return ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(
          seedColor: MedPalette.primaryTeal,
          brightness: b,
          primary: isLight ? MedPalette.deepTeal : MedPalette.mint,
          onPrimary: isLight ? Colors.white : MedPalette.deepTeal,
        ),
        scaffoldBackgroundColor:
            isLight ? MedPalette.lightBg : MedPalette.darkBg,
        appBarTheme: AppBarTheme(
          backgroundColor: isLight ? MedPalette.lightBg : MedPalette.darkBg,
          elevation: 0,
          scrolledUnderElevation: 0,
          centerTitle: false,
          titleTextStyle: TextStyle(
            color: isLight ? MedPalette.deepTeal : Colors.white,
            fontSize: 20,
            fontWeight: FontWeight.w700,
          ),
        ),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: isLight ? const Color(0xfffffdfa) : MedPalette.darkTile,
          border: const OutlineInputBorder(
            borderRadius: BorderRadius.all(Radius.circular(20)),
            borderSide: BorderSide(color: Color(0xff849c92)),
          ),
          focusedBorder: OutlineInputBorder(
            borderRadius: const BorderRadius.all(Radius.circular(20)),
            borderSide: BorderSide(
              color: isLight ? MedPalette.primaryTeal : MedPalette.mint,
              width: 1.8,
            ),
          ),
        ),
        cardTheme: CardThemeData(
          elevation: 0,
          color: isLight ? const Color(0xfffffdfa) : MedPalette.darkCard,
          margin: const EdgeInsets.symmetric(vertical: 6),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(26),
            side: BorderSide(
              color: isLight
                  ? const Color(0xffe5eef0)
                  : const Color(0xff244950),
            ),
          ),
        ),
        filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(
            backgroundColor: isLight ? MedPalette.deepTeal : MedPalette.mint,
            foregroundColor: isLight ? Colors.white : MedPalette.deepTeal,
            minimumSize: const Size(70, 50),
            shape: const StadiumBorder(),
          ),
        ),
        outlinedButtonTheme: OutlinedButtonThemeData(
          style: OutlinedButton.styleFrom(
            shape: const StadiumBorder(),
          ),
        ),
      );
    }

    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: 'Medicine Timing',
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
  // 0: Home, 1: Calendar, 2: Medicines, 3: AI Helper, 4: Settings
  int page = 0;
  bool showHistory = false;
  late final AppLifecycleListener listener;
  late final Timer timer;
  StreamSubscription<NotificationResponse>? alarmResponses;
  bool alarmOpen = false;

  Future<void> openAlarm(NotificationResponse response) async {
    if (!mounted || alarmOpen) return;
    final reference = AlarmReference.parse(response);
    if (reference == null) return;
    alarmOpen = true;
    try {
      await Navigator.of(context).push<void>(
        MaterialPageRoute<void>(builder: (_) => AlarmScreen(reference)),
      );
    } finally {
      alarmOpen = false;
    }
  }

  Future<void> connectAlarms() async {
    final alerts = context.read<Session>().alerts;
    alarmResponses = alerts.responses.stream.listen(openAlarm);
    try {
      final launch = await alerts.plugin.getNotificationAppLaunchDetails();
      final response = launch?.notificationResponse;
      if (launch?.didNotificationLaunchApp == true && response != null) {
        await openAlarm(response);
      }
    } catch (_) {
      // The schedule remains available if Android cannot supply launch details.
    }
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) unawaited(connectAlarms());
    });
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
    unawaited(alarmResponses?.cancel());
    super.dispose();
  }

  void openDay(DateTime date) {
    final session = context.read<Session>();
    if (session.busy) return;
    setState(() {
      page = 1;
      showHistory = false;
    });
    session.selected = date;
    session.filter = null;
    session.history = [];
    session.run(session.past);
  }

  void openAlerts() {
    Navigator.push(
      context,
      MaterialPageRoute<void>(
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
    );
  }

  Future<void> refresh() async {
    final s = context.read<Session>();
    if (!s.signed) {
      if (!s.busy) await s.boot();
      return;
    }
    await s.run(() async {
      await s.sync();
      if (page == 1) await s.past();
    });
  }

  @override
  Widget build(BuildContext c) {
    final s = c.watch<Session>();
    if (!s.ready) return const Splash();
    if (!s.signed) {
      page = 0;
      return const Guide();
    }

    final te = s.telugu;
    final navItems = [
      (Icons.home_outlined, Icons.home_rounded, te ? 'హోమ్' : 'Home'),
      (
        Icons.calendar_today_outlined,
        Icons.calendar_today_rounded,
        te ? 'క్యాలెండర్' : 'Calendar',
      ),
      (
        Icons.medication_outlined,
        Icons.medication_rounded,
        te ? 'మందులు' : 'Medicines',
      ),
      (
        Icons.volunteer_activism_outlined,
        Icons.volunteer_activism_rounded,
        te ? 'సహాయకుడు' : 'AI helper',
      ),
      (
        Icons.settings_outlined,
        Icons.settings_rounded,
        te ? 'సెట్టింగ్స్' : 'Settings',
      ),
    ];

    Widget body;
    if (page == 3) {
      body = AiHelper(onBack: () => setState(() => page = 0));
    } else {
      final Widget content = switch (page) {
        0 => Timeline(
            false,
            onDay: openDay,
            onOpenAlerts: openAlerts,
            onOpenCalendar: () {
              setState(() {
                page = 1;
                showHistory = false;
              });
              s.selected = s.today;
              s.filter = null;
              s.history = [];
              s.run(s.past);
            },
          ),
        1 => Timeline(
            true,
            calendar: !showHistory,
            onToggleHistory: () {
              setState(() => showHistory = !showHistory);
              s.selected = showHistory ? null : s.today;
              s.filter = null;
              s.history = [];
              s.run(s.past);
            },
          ),
        2 => const Medicines(),
        _ => const Account(),
      };

      body = TealBackdrop(
        gradientHeight: 330,
        child: SafeArea(
          bottom: false,
          child: Column(
            children: [
              if (s.busy)
                const LinearProgressIndicator(
                  minHeight: 3,
                  color: MedPalette.mint,
                  backgroundColor: Colors.transparent,
                ),
              if (s.error != '')
                Container(
                  margin: const EdgeInsets.fromLTRB(18, 6, 18, 0),
                  decoration: BoxDecoration(
                    color: const Color(0x55e96e54),
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: TextButton(
                    onPressed: refresh,
                    child: Text(
                      '${s.error}  Refresh',
                      style: const TextStyle(color: Colors.white),
                    ),
                  ),
                ),
              Expanded(
                child: AbsorbPointer(
                  absorbing: false,
                  child: RefreshIndicator(
                    onRefresh: refresh,
                    child: ListView(
                      key: ValueKey('$page-$showHistory'),
                      physics: const AlwaysScrollableScrollPhysics(),
                      padding: const EdgeInsets.fromLTRB(18, 8, 18, 24),
                      children: [
                        Center(
                          child: ConstrainedBox(
                            constraints: const BoxConstraints(maxWidth: 640),
                            child: content,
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
      );
    }

    return Scaffold(
      extendBody: false,
      resizeToAvoidBottomInset: true,
      backgroundColor: MedPalette.pageBg(c),
      body: body,
      bottomNavigationBar: FloatingPillNav(
        selectedIndex: page,
        items: navItems,
        onTap: (index) {
          if (s.busy) return;
          setState(() {
            page = index;
            if (index == 1) showHistory = false;
          });
          if (index == 1) {
            s.selected = s.today;
            s.filter = null;
            s.history = [];
            s.run(s.past);
          }
        },
      ),
    );
  }
}
