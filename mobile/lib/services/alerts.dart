import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:timezone/timezone.dart' as tz;

import '../models/dose.dart';
import 'api.dart';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class Alerts {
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
    }
    await store.write(key: 'alerts', value: on.toString());
    if (!on) {
      await plugin.cancelAll();
      await store.delete(key: 'low');
    }
    return on;
  }

  Future<void> sync(List<Dose> doses, List<RowData> meds, bool hide) async {
    const details = NotificationDetails(
      android: AndroidNotificationDetails(
        'doses',
        'Medicine reminders',
        importance: Importance.high,
        priority: Priority.high,
        visibility: NotificationVisibility.private,
      ),
    );
    final future =
        doses.where((d) => d.open && d.due.isAfter(DateTime.now())).toList()
          ..sort((a, b) => a.due.compareTo(b.due));
    final pending = await plugin.pendingNotificationRequests();
    final wanted = <String, Dose>{
      for (final d in future.take(200))
        '${d.id}:${d.due.millisecondsSinceEpoch}:$hide': d,
    };
    final used = <int>{};
    for (final p in pending) {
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
      await plugin.zonedSchedule(
        id: id++,
        title: 'Medicine-Timing',
        body: hide ? 'Check your schedule' : e.value.label,
        scheduledDate: tz.TZDateTime.from(e.value.due, tz.UTC),
        notificationDetails: details,
        androidScheduleMode: AndroidScheduleMode.inexactAllowWhileIdle,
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
