import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart' show MethodChannel;
import 'package:timezone/timezone.dart' as tz;

import '../models/dose.dart';
import '../services/api.dart';
import '../services/alerts.dart';

class Session extends ChangeNotifier {
  final api = Api();
  final alerts = Alerts();
  RowData week = {}, month = {};
  String? filter, localTheme;
  bool busy = false, ready = false, enabled = false;
  String error = '';
  RowData profile = {}, summary = {};
  List<RowData> meds = [];
  List<Dose> doses = [], history = [];
  String period = 'weekly';
  DateTime? selected;
  tz.Location zone = tz.UTC;
  DateTime get today => tz.TZDateTime.now(zone);
  bool get signed => profile.isNotEmpty;
  Future<bool> run(Future<void> Function() action) async {
    if (busy) return false;
    busy = true;
    error = '';
    notifyListeners();
    try {
      await action();
      return true;
    } catch (e) {
      error = e is String
          ? e
          : 'Unable to sync. Check your network, then refresh before retrying.';
      if (!api.signed && (signed || error == 'Please sign in again.')) {
        await forget();
      }
      return false;
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  Future<void> forget() async {
    lastSync = null;
    alerts.checked = false;
    profile = {};
    meds = [];
    doses = [];
    history = [];
    summary = {};
    selected = null;
    filter = null;
    week = {};
    month = {};
    enabled = false;
    await api.clear();
    await alerts.init();
    await alerts.enable(false);
    await updateJob();
  }

  DateTime? lastSync;
  String get alarmStatus {
    if (!enabled || !alerts.checked || error.isNotEmpty) {
      return telugu ? 'అలారాలు నిర్ధారించలేదు. సెట్టింగ్స్ చూడండి.' : 'Alarms unconfirmed. Check notification settings.';
    }
    final count = alerts.count;
    final next = alerts.next?.toLocal();
    final time = next == null ? '' : ' · ${next.toString().substring(0, 16)}';
    final warning = alerts.exact ? '' : (telugu ? ' · ఆలస్యం కావచ్చు' : ' · May be delayed');
    return telugu ? 'అలారాలు: $count$time$warning' : 'Scheduled alarms: $count$time$warning';
  }

  Future<void> undoDose(String id, String receipt) async {
    while (busy) {
      await Future<void>.delayed(const Duration(milliseconds: 100));
    }
    if (!signed) return;
    await run(() async {
      await api.post('reminders/$id/undo/', {'receipt': receipt});
      await sync();
    });
  }

  bool telugu = false;
  Future<void> changeLanguage(bool value) async {
    if (!signed) {
      await rememberLanguage(value);
      notifyListeners();
      return;
    }
    await run(() async {
      final RowData updated = await api.call(
        'profile/',
        method: 'PATCH',
        body: {'language': value ? 'te' : 'en'},
      );
      profile['language'] = updated['language'];
      await rememberLanguage(updated['language'] == 'te');
      if (enabled) await scheduleAlerts();
    });
  }

  Future<void> rememberLanguage(bool value) async {
    telugu = value;
    await api.vault.write(key: 'telugu', value: value.toString());
  }

  Future<void> boot() async {
    await run(() async {
      // Notification setup must not block authentication.
      telugu = await api.vault.read(key: 'telugu') == 'true';
      localTheme = await api.vault.read(key: 'appearance');
      await api.restore();
      await api.init();
      if (api.signed) {
        await api.post('auth/refresh/', {});
        await sync();
      }
    });
    ready = true;
    notifyListeners();
  }

  static const jobs = MethodChannel('medicine/schedule');
  bool backgroundReady = false;

  Future<void> sync({bool background = false}) async {
    final RowData p = await api.call('profile/');
    if (p['language'] is String) {
      final value = p['language'] == 'te';
      if (background) {
        telugu = value;
      } else if (telugu != value) {
        await rememberLanguage(value);
      }
    }
    zone = tz.getLocation(p['timezone']);
    enabled = await api.vault.read(key: 'alerts') == 'true';
    final start = day(today);
    final end = day(today.add(const Duration(days: 14)));
    final scheduleData = await Future.wait<dynamic>([
      api.list('medications/'),
      api.list('reminders/?start=$start&end=$end'),

    ]);
    meds = scheduleData[0];
    if (meds.any((m) => !m.containsKey('initial'))) {
      final inventory = await api.list('inventory/');
      final initial = {
        for (final item in inventory) item['medicine_id']: item['initial'],
      };
      for (final m in meds) {
        m['initial'] = initial[m['id']];
        m['legacy'] = true;
      }
    }
    doses = (scheduleData[1] as List<RowData>)
        .where((d) => d['status'] != 'cancelled')
        .map((d) => Dose(d, zone))
        .toList();
    profile = p;
    lastSync = DateTime.now();
    if (enabled) {
      try {
        await scheduleAlerts();
      } catch (_) {
        error = 'Could not schedule device alerts. Check notification settings.';
      }
    }
    if (background) return;
    await updateJob();
    final RowData periods = await api.call('dashboard/?periods=all');
    if (periods.containsKey('daily')) {
      summary = periods['daily'];
      week = periods['weekly'];
      month = periods['monthly'];
    } else {
      // Older deployments return only the daily summary.
      summary = periods;
      week = await api.call('reports/weekly/');
      month = await api.call('reports/monthly/');
    }
  }

  Future<void> scheduleAlerts() async {
    await alerts.init();
    await alerts.sync(doses, meds, profile['private_alerts'] ?? true, telugu: telugu);
  }

  Future<void> updateJob() async {
    try {
      final allow = enabled && api.remember;
      backgroundReady = await jobs.invokeMethod<bool>('enable', allow) == true && allow;
    } catch (_) {
      backgroundReady = false;
    }
  }

  Future<void> setReminders(bool on) async {
    await alerts.init();
    enabled = await alerts.enable(on);
    await updateJob();
    if (enabled) await scheduleAlerts();
  }

  Future<void> past() async {
    // Reuse the account's latest period bounds only while the local day matches.
    final cached = period == 'weekly'
        ? week
        : period == 'monthly'
        ? month
        : summary;
    final RowData range = selected != null || cached['end'] == day(today)
        ? cached
        : await api.call('reports/$period/');
    final start = selected == null ? range['start'] : day(selected!);
    final end = selected == null ? range['end'] : start;
    history = (await api.list('calendar/?start=$start&end=$end'))
        .where((d) => d['status'] != 'cancelled')
        .map((d) => Dose(d, zone))
        .toList()
        .reversed
        .toList();
  }
}
