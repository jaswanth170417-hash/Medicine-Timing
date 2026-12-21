import 'package:material_ui/material_ui.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../models/dose.dart';
import '../state/session.dart';
import '../widgets/editor.dart';
import 'medicines.dart';

class Timeline extends StatelessWidget {
  final bool past;
  const Timeline(this.past, {super.key});
  @override
  Widget build(BuildContext c) {
    final s = c.watch<Session>();
    final rows = past
        ? s.history
        : s.doses.where((d) => day(d.due) == day(s.today) || d.open).toList();
    final counts = {
      for (final k in ['taken', 'skipped', 'missed'])
        k: past
            ? rows.where((e) => e.data['status'] == k).length
            : s.summary['counts'][k],
    };
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (past)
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
        Container(
          padding: const EdgeInsets.all(20),
          margin: const EdgeInsets.symmetric(vertical: 12),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(24),
            gradient: const LinearGradient(
              colors: [Color(0xff10477f), Color(0xff00665d)],
            ),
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
        if (!past)
          OutlinedButton.icon(
            onPressed: () => medicine(c),
            icon: const Icon(Icons.add),
            label: const Text('Add medicine'),
          ),
        Text(
          past ? 'Dose history' : 'Today & upcoming',
          style: Theme.of(c).textTheme.titleLarge,
        ),
        Text(s.profile['timezone']),
        if (rows.isEmpty)
          const Padding(
            padding: EdgeInsets.all(24),
            child: Text('No doses scheduled for this period.'),
          ),
        for (final d in rows)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    "${DateFormat('d MMM · HH:mm').format(d.due)}   ${d.data['status']}",
                    style: TextStyle(
                      color: Theme.of(c).colorScheme.primary,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  Text(d.label, style: Theme.of(c).textTheme.titleMedium),
                  if (!past && d.open && !d.due.isAfter(DateTime.now()))
                    Wrap(
                      spacing: 6,
                      children: [
                        FilledButton(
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
                          child: const Text('Taken'),
                        ),
                        TextButton(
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
                          child: const Text('Skip'),
                        ),
                        TextButton(
                          onPressed: () => s.run(() async {
                            await s.api.post('reminders/${d.id}/snooze/', {
                              'minutes': 10,
                            });
                            await s.sync();
                          }),
                          child: const Text('Snooze 10 min'),
                        ),
                      ],
                    ),
                ],
              ),
            ),
          ),
      ],
    );
  }
}
