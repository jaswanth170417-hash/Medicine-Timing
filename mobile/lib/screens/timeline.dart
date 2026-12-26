import '../widgets/daily_card.dart';

import 'package:material_ui/material_ui.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../models/dose.dart';
import '../state/session.dart';
import '../widgets/editor.dart';
import 'medicines.dart';
import '../widgets/insights.dart';

import 'package:timezone/timezone.dart' as tz;

class Timeline extends StatelessWidget {
  final ValueChanged<DateTime>? onDay;
  final bool past;
  final bool calendar, alerts;
  const Timeline(
    this.past, {
    super.key,
    this.onDay,
    this.calendar = false,
    this.alerts = false,
  });
  @override
  Widget build(BuildContext c) {
    final s = c.watch<Session>();
    final meds = {for (final m in s.meds) m['id']: m};
    final today = s.doses
        .where(
          (d) =>
              day(
                tz.TZDateTime.from(DateTime.parse(d.data['scheduled']), s.zone),
              ) ==
              day(s.today),
        )
        .toList();
    final rows = past
        ? s.history
              .where(
                (d) => s.filter == null || s.filter == d.data['medicine_id'],
              )
              .toList()
        : alerts
        ? (s.doses.where((d) => d.open).toList()
            ..sort((a, b) => a.due.compareTo(b.due)))
        : today;
    final counts = {
      for (final k in ['taken', 'skipped', 'missed'])
        k: past
            ? rows.where((e) => e.data['status'] == k).length
            : s.summary['counts'][k],
    };
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (!past && !alerts)
          ListTile(
            contentPadding: EdgeInsets.zero,
            leading: Portrait(s.profile),
            title: Text(
              s.today.hour < 12
                  ? 'Good morning!'
                  : s.today.hour < 18
                  ? 'Good afternoon!'
                  : 'Good evening!',
            ),
            subtitle: Text(
              s.profile['full_name'] ?? '',
              style: Theme.of(c).textTheme.titleLarge,
            ),
          ),
        if (onDay != null)
          Row(
            children: [
              for (var i = 0; i < 7; i++)
                Expanded(child: Builder(builder: (context) {
                  final date = DateTime(s.today.year, s.today.month,
                      s.today.day - s.today.weekday + 1 + i);
                  final active = day(date) == day(s.today);
                  return Tooltip(
                    message: DateFormat.yMMMMEEEEd().format(date),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(24),
                      onTap: () => onDay!(date),
                      child: Container(
                        padding: const EdgeInsets.symmetric(vertical: 10),
                        decoration: BoxDecoration(
                          color: active ? const Color(0xff155158) : null,
                          borderRadius: BorderRadius.circular(24),
                        ),
                        child: Text(
                          DateFormat('EEEEE\\nd').format(date),
                          textAlign: TextAlign.center,
                          style: TextStyle(height: 1.6, fontWeight: FontWeight.w600,
                              color: active ? Colors.white : null),
                        ),
                      ),
                    ),
                  );
                })),
            ],
          ),
        if (past && s.busy && rows.isEmpty)
          for (int i = 0; i < 2; i++)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: LinearProgressIndicator(
                  minHeight: 12,
                  color: Theme.of(c).colorScheme.primaryContainer,
                ),
              ),
            ),
        if (calendar)
          Card(
            child: CalendarDatePicker(
              initialDate: s.selected ?? s.today,
              firstDate: DateTime(1900),
              lastDate: DateTime(2200),
              onDateChanged: (date) => s.run(() async {
                s.selected = date;
                s.history = [];
                await s.past();
              }),
            ),
          ),
        if (past && s.meds.isNotEmpty)
          DropdownButton<String>(
            isExpanded: true,
            value: meds.containsKey(s.filter) ? s.filter : null,
            hint: const Text('All medicines'),
            items: [
              const DropdownMenuItem(value: '', child: Text('All medicines')),
              for (final m in s.meds)
                DropdownMenuItem<String>(
                  value: m['id'],
                  child: Text(m['name'], overflow: TextOverflow.ellipsis),
                ),
            ],
            onChanged: (v) => s.run(() async {
              s.filter = v == '' ? null : v;
            }),
          ),
        if (past && !calendar)
          Wrap(
            spacing: 6,
            children: [
              for (final p in ['daily', 'weekly', 'monthly'])
                ChoiceChip(
                  label: Text(
                    {
                      'daily': 'Today',
                      'weekly': '7 days',
                      'monthly': 'This month',
                    }[p]!,
                  ),
                  selected: s.selected == null && s.period == p,
                  onSelected: (_) => s.run(() async {
                    s.period = p;
                    s.selected = null;
                    s.history = [];
                    await s.past();
                  }),
                ),
              ActionChip(
                avatar: const Icon(Icons.date_range),
                label: Text(s.selected == null ? 'Calendar' : day(s.selected!)),
                onPressed: () async {
                  final d = await showDatePicker(
                    context: c,
                    firstDate: DateTime(1900),
                    lastDate: DateTime(2200),
                    initialDate: s.selected ?? s.today,
                  );
                  if (d != null) {
                    await s.run(() async {
                      s.selected = d;
                      s.history = [];
                      await s.past();
                    });
                  }
                },
              ),
            ],
          ),
        if (!past && !alerts) DailyCard(today, s.today),
        if (past)
          Container(
            padding: const EdgeInsets.all(20),
            margin: const EdgeInsets.symmetric(vertical: 12),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(24),
              color: const Color(0xff143e44),
            ),
            child: DefaultTextStyle(
              style: const TextStyle(color: Colors.white, fontSize: 17),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    past
                        ? 'Dose summary'
                        : DateFormat('EEEE, d MMM').format(s.today),
                    style: const TextStyle(
                      fontWeight: FontWeight.bold,
                      fontSize: 22,
                    ),
                  ),
                  const SizedBox(height: 12),
                  if (!past)
                    Text(
                      "${today.map((d) => d.data['medicine_id']).toSet().length} medicines · ${today.where((d) => d.open).length} doses left",
                    ),
                  Wrap(
                    spacing: 18,
                    runSpacing: 8,
                    children: [
                      for (final e in counts.entries)
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(
                              {
                                'taken': Icons.check_circle_outline,
                                'skipped': Icons.skip_next_rounded,
                                'missed': Icons.schedule,
                              }[e.key],
                              color: Colors.white,
                              size: 20,
                            ),
                            const SizedBox(width: 5),
                            Text('${e.value} ${e.key}'),
                          ],
                        ),
                    ],
                  ),
                  if (!past) const Divider(color: Colors.white30, height: 28),
                  if (!past) Text("${s.summary['low_stock']} low on stock"),
                ],
              ),
            ),
          ),
        if (!past && !alerts)
          FilledButton.icon(
            onPressed: () => medicine(c),
            icon: const Icon(Icons.add),
            label: const Text('Add medicine'),
          ),
        Text(
          past
              ? 'Dose history'
              : alerts
              ? 'Upcoming reminders'
              : 'Today’s medicines',
          style: Theme.of(c).textTheme.titleLarge,
        ),
        Text(s.profile['timezone']),
        if (rows.isEmpty)
          const Padding(
            padding: EdgeInsets.all(24),
            child: Column(
              children: [
                Icon(Icons.event_available_outlined, size: 44),
                SizedBox(height: 10),
                Text('No doses scheduled for this period.'),
              ],
            ),
          ),
        for (final d in rows)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  DoseStamp(d),
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: Portrait(
                      meds[d.data['medicine_id']] ??
                          {'id': d.data['medicine_id']},
                    ),
                    title: Text(
                      d.data['medicine__name'],
                      style: Theme.of(c).textTheme.titleMedium
                          ?.copyWith(fontWeight: FontWeight.bold),
                    ),
                    subtitle: Text(
                      "${d.data['dosage']} · ${food(meds[d.data['medicine_id']] ?? {})}",
                    ),
                  ),
                  if (!past && d.open && !d.due.isAfter(DateTime.now()))
                    Wrap(
                      spacing: 6,
                      children: [
                        FilledButton.icon(
                          icon: const Icon(Icons.check_circle_outline),
                          onPressed: () async {
                            if (await edit(
                              c,
                              'Mark taken',
                              {'units': 1},
                              (s, v, _) =>
                                  s.api.post('reminders/${d.id}/taken/', v),
                            )) {
                              await s.run(s.sync);
                            }
                          },
                          label: const Text('Taken'),
                        ),
                        TextButton.icon(
                          icon: const Icon(Icons.skip_next_rounded),
                          onPressed: () async {
                            if (await confirm(c, 'Mark this dose skipped?')) {
                              await s.run(() async {
                                await s.api.post(
                                  'reminders/${d.id}/skipped/',
                                  {},
                                );
                                await s.sync();
                              });
                            }
                          },
                          label: const Text('Skip'),
                        ),
                        TextButton.icon(
                          icon: const Icon(Icons.snooze_rounded),
                          onPressed: () => s.run(() async {
                            await s.api.post('reminders/${d.id}/snooze/', {
                              'minutes': 10,
                            });
                            await s.sync();
                          }),
                          label: const Text('Snooze 10 min'),
                        ),
                      ],
                    ),
                ],
              ),
            ),
          ),
        if (!past && !alerts) ...[
          for (final m in s.meds.where(low))
            Card(
              child: ListTile(
                leading: const Icon(
                  Icons.warning_amber,
                  color: Color(0xfff59e0b),
                ),
                title: Text(m['name']),
                subtitle: Text("Refill due · ${m['remaining']} left"),
              ),
            ),
          if (s.doses.any(
            (d) =>
                d.open &&
                d.due.isAfter(DateTime.now()) &&
                day(d.due) != day(s.today),
          ))
            Text('Coming up', style: Theme.of(c).textTheme.titleLarge),
          for (final d
              in s.doses
                  .where(
                    (d) =>
                        d.open &&
                        d.due.isAfter(DateTime.now()) &&
                        day(d.due) != day(s.today),
                  )
                  .take(3))
            ListTile(
              leading: const Icon(Icons.alarm),
              title: Text(d.label),
              subtitle: Text(DateFormat('EEE d MMM · HH:mm').format(d.due)),
            ),
        ],
        if (!calendar && !alerts) Trends(past),
      ],
    );
  }
}
