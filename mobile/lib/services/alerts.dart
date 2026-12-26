import 'dart:async';
import 'dart:typed_data';

import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:timezone/timezone.dart' as tz;

import '../models/dose.dart';
import 'api.dart';

class Alerts {
  static const alarmChannelId = 'dose_alarms_v3';
  static const stockChannelId = 'stock_v2';
  static final _vibration = Int64List.fromList([0, 600, 250, 600, 250, 800]);
  static final _insistentFlag = Int32List.fromList([4]); // FLAG_INSISTENT

  bool exact = false;
  bool checked = false;
  int count = 0;
  DateTime? next;
  final responses = StreamController<NotificationResponse>.broadcast();
  bool _initialized = false;
  final plugin = FlutterLocalNotificationsPlugin();
  final store = const FlutterSecureStorage();

  Future<void> init() async {
    if (_initialized) return;
    await plugin.initialize(
      onDidReceiveNotificationResponse: responses.add,
      settings: const InitializationSettings(
        android: AndroidInitializationSettings('ic_alert'),
      ),
    );
    final android = plugin
        .resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin
        >();
    if (android != null) {
      await android.createNotificationChannel(
        AndroidNotificationChannel(
          alarmChannelId,
          'Medicine alarms',
          description: 'Loud alarm reminders with sound and vibration for scheduled doses.',
          importance: Importance.max,
          playSound: true,
          sound: const RawResourceAndroidNotificationSound('med_alarm'),
          enableVibration: true,
          vibrationPattern: _vibration,
          audioAttributesUsage: AudioAttributesUsage.alarm,
          enableLights: true,
        ),
      );
      await android.createNotificationChannel(
        const AndroidNotificationChannel(
          stockChannelId,
          'Refill alerts',
          description: 'Notifications when medicine stock runs low.',
          importance: Importance.high,
          playSound: true,
          enableVibration: true,
        ),
      );
    }
    _initialized = true;
  }

  Future<bool> enable(bool on) async {
    await init();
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
      exact = await a?.canScheduleExactNotifications() == true;
    }
    await store.write(key: 'alerts', value: on.toString());
    if (!on) {
      checked = false;
      await plugin.cancelAll();
      await store.delete(key: 'low');
    }
    return on;
  }

  NotificationDetails get details => alarmDetails();

  NotificationDetails alarmDetails({bool actions = false, bool telugu = false}) =>
      NotificationDetails(
    android: AndroidNotificationDetails(
      alarmChannelId,
      'Medicine alarms',
      channelDescription: 'Loud alarm reminders with sound and vibration for scheduled doses.',
      audioAttributesUsage: AudioAttributesUsage.alarm,
      category: AndroidNotificationCategory.alarm,
      importance: Importance.max,
      priority: Priority.max,
      playSound: true,
      sound: const RawResourceAndroidNotificationSound('med_alarm'),
      enableVibration: true,
      vibrationPattern: _vibration,
      fullScreenIntent: true,
      visibility: NotificationVisibility.public,
      additionalFlags: _insistentFlag,
      autoCancel: true,
      actions: actions ? [
        AndroidNotificationAction('taken', telugu ? 'తీసుకున్నాను' : 'Taken',
          showsUserInterface: true, cancelNotification: false),
        AndroidNotificationAction('snooze', telugu ? 'వాయిదా' : 'Snooze',
          showsUserInterface: true, cancelNotification: false),
        AndroidNotificationAction('dismiss', telugu ? 'మూసివేయి' : 'Dismiss',
          showsUserInterface: true),
      ] : null,
    ),
  );

  Future<void> testSoundNow() async {
    await init();
    final android = plugin
        .resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin
        >();
    if (await android?.areNotificationsEnabled() != true) {
      throw 'Allow notifications in Android settings.';
    }
    await plugin.show(
      id: 502,
      title: 'Medicine Timing Alarm',
      body: 'Alarm sound test — swipe or tap to stop.',
      notificationDetails: details,
      payload: 'sound-test',
    );
  }

  Future<void> testReminder() async {
    await init();
    final android = plugin
        .resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin
        >();
    if (await android?.areNotificationsEnabled() != true) {
      throw 'Allow notifications in Android settings.';
    }
    exact = await android?.canScheduleExactNotifications() == true;
    await plugin.zonedSchedule(
      id: 501,
      title: 'Medicine Timing Alarm',
      body: 'Test reminder only. No action needed.',
      scheduledDate: tz.TZDateTime.now(tz.UTC).add(const Duration(minutes: 1)),
      notificationDetails: details,
      androidScheduleMode: exact
          ? AndroidScheduleMode.alarmClock
          : AndroidScheduleMode.inexactAllowWhileIdle,
      payload: 'test',
    );
  }

  String privateBody(bool telugu) =>
      telugu ? 'మీ షెడ్యూల్ చూడండి' : 'Check your schedule';

  Future<void> sync(List<Dose> doses, List<RowData> meds, bool hide, {bool telugu = false}) async {
    checked = false;
    await init();
    final android = plugin
        .resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin
        >();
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
        '${d.id}:${d.due.millisecondsSinceEpoch}:$hide:$exact:$telugu:2': d,
    };
    final used = <int>{};
    // Do not reuse an ID while a previous alarm is still visible.
    final active = await plugin.getActiveNotifications();
    for (final alert in active) {
      final id = alert.id;
      if (id == null || const [500, 501, 502].contains(id)) continue;
      final owner = await store.read(key: 'dose:$id');
      if (owner == null || doses.any((d) => d.id == owner && d.open && !d.due.isAfter(DateTime.now()))) {
        used.add(id);
      } else {
        await plugin.cancel(id: id);
      }
    }
    for (final p in pending) {
      if (p.id == 501 && p.payload == 'test') continue;
      final d = wanted[p.payload];
      if (d != null && p.body == (hide ? privateBody(telugu) : d.label)) {
        used.add(p.id);
        wanted.remove(p.payload);
      } else {
        await plugin.cancel(id: p.id);
      }
    }
    used.addAll([500, 501, 502]);
    int id = 1;
    for (final e in wanted.entries) {
      while (used.contains(id)) {
        id++;
      }
      if (!e.value.due.isAfter(DateTime.now())) continue;
      await plugin.zonedSchedule(
        id: id,
        title: 'Medicine Timing',
        body: hide ? privateBody(telugu) : e.value.label,
        scheduledDate: tz.TZDateTime.from(e.value.due, tz.UTC),
        notificationDetails: alarmDetails(actions: true, telugu: telugu),
        androidScheduleMode: exact
            ? AndroidScheduleMode.alarmClock
            : AndroidScheduleMode.inexactAllowWhileIdle,
        payload: e.key,
      );
      await store.write(key: 'dose:$id', value: e.value.id);
      id++;
    }
    final scheduled = await plugin.pendingNotificationRequests();
    final expected = future.take(200).where((d) => d.due.isAfter(DateTime.now()));
    final payloads = scheduled.map((p) => p.payload).toSet();
    final confirmed = expected.where((d) => payloads.contains(
      '${d.id}:${d.due.millisecondsSinceEpoch}:$hide:$exact:$telugu:2',
    ));
    count = confirmed.length;
    next = confirmed.firstOrNull?.due;
    checked = count == expected.length;
    final prior = (await store.read(key: 'low') ?? '').split(',');
    final now = meds.where(low).map((m) => m['id'] as String).toList();
    if (now.any((id) => !prior.contains(id))) {
      await plugin.show(
        id: 500,
        title: 'Refill reminder',
        body: 'Review your remaining supplies',
        notificationDetails: const NotificationDetails(
          android: AndroidNotificationDetails(
            stockChannelId,
            'Refill alerts',
            visibility: NotificationVisibility.private,
            importance: Importance.high,
            playSound: true,
            enableVibration: true,
          ),
        ),
      );
    }
    await store.write(key: 'low', value: now.join(','));
  }
}
