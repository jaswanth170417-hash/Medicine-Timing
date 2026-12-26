import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../state/session.dart';

class AlarmReference {
  const AlarmReference(this.doseId, this.time, this.notificationId, this.action);

  final String doseId;
  final DateTime time;
  final int? notificationId;
  final String? action;

  static AlarmReference? parse(NotificationResponse response) {
    final parts = response.payload?.split(':');
    if (parts == null || parts.length < 4 ||
        !RegExp(r'^[0-9a-f-]{36}$').hasMatch(parts.first)) {
      return null;
    }
    final millis = int.tryParse(parts[1]);
    if (millis == null) return null;
    return AlarmReference(parts.first, DateTime.fromMillisecondsSinceEpoch(millis),
        response.id, response.actionId);
  }
}

class AlarmScreen extends StatefulWidget {
  const AlarmScreen(this.alarm, {super.key});

  final AlarmReference alarm;

  @override
  State<AlarmScreen> createState() => _AlarmScreenState();
}

class _AlarmScreenState extends State<AlarmScreen> {
  bool handled = false;
  bool submitting = false;

  Future<void> respond(String action) async {
    if (submitting) return;
    final session = context.read<Session>();
    final alarm = widget.alarm;
    setState(() => submitting = true);
    try {
      if (action != 'dismiss') {
        final ok = await session.run(() => session.api.post(
          'reminders/${alarm.doseId}/$action/',
          action == 'snooze' ? {'minutes': 10} : {},
        ));
        if (!ok) return;
      }
      final id = alarm.notificationId;
      if (id != null) {
        try {
          await session.alerts.plugin.cancel(id: id);
        } catch (_) {
          // Refreshing also reconciles active alerts.
        }
      }
      if (mounted) Navigator.of(context).pop();
      if (action != 'dismiss') await session.run(session.sync);
    } finally {
      if (mounted) setState(() => submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final session = context.watch<Session>();
    final alarm = widget.alarm;
    final action = alarm.action;
    final canRespond = session.ready && session.signed && !session.busy;
    if (!handled && (action == 'dismiss' ||
        (canRespond && (action == 'taken' || action == 'snooze')))) {
      handled = true;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) respond(action!);
      });
    }
    final dose = session.profile['private_alerts'] == false
        ? session.doses.where((d) => d.id == alarm.doseId).firstOrNull
        : null;
    String tr(String en, String te) => session.telugu ? te : en;
    final title = tr('Medicine reminder', 'మందు సమయం');
    return Scaffold(
      appBar: AppBar(title: Text(title)),
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 460),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Icon(Icons.alarm, size: 56),
                  const SizedBox(height: 16),
                  Text(dose?.label ?? title,
                    textAlign: TextAlign.center,
                    style: Theme.of(context).textTheme.headlineMedium),
                  Text(DateFormat.jm().format(alarm.time), textAlign: TextAlign.center),
                  const SizedBox(height: 24),
                  if (session.error.isNotEmpty) Text(session.error),
                  if (session.ready && !session.signed)
                    Text(tr('Sign in to record this dose.', 'మోతాదును నమోదు చేయడానికి సైన్ ఇన్ చేయండి.')),
                  FilledButton(
                    onPressed: canRespond && !submitting ? () => respond('taken') : null,
                    child: Text(tr('Taken', 'తీసుకున్నాను')),
                  ),
                  OutlinedButton(
                    onPressed: canRespond && !submitting ? () => respond('snooze') : null,
                    child: Text(tr('Snooze 10 minutes', '10 నిమిషాలు వాయిదా')),
                  ),
                  TextButton(
                    onPressed: submitting ? null : () => respond('dismiss'),
                    child: Text(tr('Dismiss', 'మూసివేయి')),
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
