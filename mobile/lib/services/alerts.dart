import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:timezone/timezone.dart' as tz;

import '../models/dose.dart';
import 'api.dart';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class Alerts {
  bool exact = false;
  final plugin = FlutterLocalNotificationsPlugin();
  final store = const FlutterSecureStorage();
  Future<void> init() async {
    await plugin.initialize(
      settings: const InitializationSettings(
        android: AndroidInitializationSettings('ic_alert'),
      ),
    );
  }

  Future<bool> enable(bool on) async {
    if (on) {
      final a = plugin
          .resolvePlatformSpecificImplementation<
            AndroidFlutterLocalNotificationsPlugin
          >();
      if (await a?.requestNotificationsPermission() != true) {
        throw 'Allow notifications in Android settings.';
      }
      if (await a?.canScheduleExactNotifications() != true) {
        await a?.requestExactAlarmsPermission();
      }
    }
    await store.write(key: 'alerts', value: on.toString());
    if (!on) {
      await plugin.cancelAll();
      await store.delete(key: 'low');
    }
    return on;
  }

  static const details = NotificationDetails(
      android: AndroidNotificationDetails(
        'dose_alarms_v2',
        'Medicine reminders',
        audioAttributesUsage: AudioAttributesUsage.alarm,
        importance: Importance.high,
        priority: Priority.high,
        visibility: NotificationVisibility.private,
      ),
    );

  Future<void> testReminder() async {
    await init();
    final android = plugin.resolvePlatformSpecificImplementation<
        AndroidFlutterLocalNotificationsPlugin>();
    if (await android?.areNotificationsEnabled() != true) {
      throw 'Allow notifications in Android settings.';
    }
    exact = await android?.canScheduleExactNotifications() == true;
    await plugin.zonedSchedule(
      id: 501,
      title: 'Medicine-Timing',
      body: 'Test reminder only. No action needed.',
      scheduledDate: tz.TZDateTime.now(tz.UTC).add(const Duration(minutes: 1)),
      notificationDetails: details,
      androidScheduleMode: exact
          ? AndroidScheduleMode.exactAllowWhileIdle
          : AndroidScheduleMode.inexactAllowWhileIdle,
      payload: 'test',
    );
  }

  Future<void> sync(List<Dose> doses, List<RowData> meds, bool hide) async {
    final android = plugin.resolvePlatformSpecificImplementation<
        AndroidFlutterLocalNotificationsPlugin>();
    if (await android?.areNotificationsEnabled() != true) {
      throw 'Allow notifications in Android settings.';
    }
    exact = await android?.canScheduleExactNotifications() == true;
    final future =
        doses.where((d) => d.open && d.due.isAfter(DateTime.now())).toList()
          ..sort((a, b) => a.due.compareTo(b.due));
    final pending = await plugin.pendingNotificationRequests();
    final wanted = <String, Dose>{
      for (final d in future.take(200))
        '${d.id}:${d.due.millisecondsSinceEpoch}:$hide:$exact': d,
    };
    final used = <int>{};
    for (final p in pending) {
      if (p.id == 501 && p.payload == 'test') continue;
      final d = wanted[p.payload];
      if (d != null && p.body == (hide ? 'Check your schedule' : d.label)) {
        used.add(p.id);
        wanted.remove(p.payload);
      } else {
        await plugin.cancel(id: p.id);
      }
    }
    int id = 1;
    for (final e in wanted.entries) {
      while (used.contains(id)) {
        id++;
      }
      if (!e.value.due.isAfter(DateTime.now())) continue;
      await plugin.zonedSchedule(
        id: id++,
        title: 'Medicine-Timing',
        body: hide ? 'Check your schedule' : e.value.label,
        scheduledDate: tz.TZDateTime.from(e.value.due, tz.UTC),
        notificationDetails: details,
        androidScheduleMode: exact
            ? AndroidScheduleMode.exactAllowWhileIdle
            : AndroidScheduleMode.inexactAllowWhileIdle,
        payload: e.key,
      );
    }
    final prior = (await store.read(key: 'low') ?? '').split(',');
    final now = meds.where(low).map((m) => m['id'] as String).toList();
    if (now.any((id) => !prior.contains(id))) {
      await plugin.show(
        id: 500,
        title: 'Refill reminder',
        body: 'Review your remaining supplies',
        notificationDetails: const NotificationDetails(
          android: AndroidNotificationDetails(
            'stock',
            'Refills',
            visibility: NotificationVisibility.private,
            importance: Importance.high,
          ),
        ),
      );
    }
    await store.write(key: 'low', value: now.join(','));
  }
}
