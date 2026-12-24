import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../state/session.dart';

import 'package:intl/intl.dart';

import '../widgets/insights.dart';
import '../services/api.dart';
import '../models/dose.dart';
import '../widgets/editor.dart';

Future<void> medicine(BuildContext c, [RowData? existing]) async {
  final s = c.read<Session>();
  final m = existing ?? {};
  final times = (m['schedules'] as List? ?? []);
  final schedule = times.firstOrNull ?? {};
  final id = m['id'];
  await edit(
    c,
    id == null ? 'Add medicine' : 'Save medicine',
    {
      for (final key in ['name', 'category', 'dosage', 'frequency'])
        key: m[key] ?? '',
      'food': food(m) == 'With food' ? 'with' : m['food'] ?? 'none',
      'start': m['start'] ?? day(s.today),
      'end': m['end'] ?? '',
      'recurrence': schedule['recurrence'] ?? 'daily',
      'weekdays': schedule['weekdays'] ?? [],
      'interval_days': schedule['interval_days'] ?? 1,
      'times': times
          .map((t) => t['time'].toString().substring(0, 5))
          .join(', '),
      if (id == null) 'quantity': 0,
      'threshold': m['threshold'] ?? 0,
      'doctor': m['doctor'] ?? '',
      'instructions': (m['instructions'] ?? '').toString().replaceFirst(
        RegExp(r'^With food\. ?'),
        '',
      ),
      if (id != null) ...{'paused': m['paused'], 'archived': m['archived']},
    },
    (s, d, path) async {
      final payload = {...d};
      if (d['food'] == 'with') {
        payload['food'] = 'none';
        payload['instructions'] = "With food. ${d['instructions']}".trim();
      }
      if (d['recurrence'] != 'custom') payload['interval_days'] = 1;
      if (d['recurrence'] != 'weekly') payload['weekdays'] = [];
      await s.api.call(
        id == null ? 'medications/' : 'medications/$id/',
        method: id == null ? 'POST' : 'PATCH',
        body: payload,
        photo: path,
      );
    },
    photo: true,
  ).then((saved) async {
    if (saved) await s.run(s.sync);
  });
}

class Medicines extends StatelessWidget {
  const Medicines({super.key});
  @override
  Widget build(BuildContext c) {
    final s = c.watch<Session>();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        FilledButton.icon(
          onPressed: () => medicine(c),
          icon: const Icon(Icons.add),
          label: const Text('Add medicine'),
        ),
        if (s.meds.isEmpty)
          const Text('No medicines yet. Add your first schedule.'),
        for (final m in s.meds)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: Portrait(m),
                    title: Text(
                      m['name'],
                      style: Theme.of(c).textTheme.titleLarge,
                    ),
                    subtitle: Text("${m['category']} · ${food(m)}"),
                    trailing: const Icon(Icons.expand_more),
                    onTap: () => showDialog(
                      context: c,
                      builder: (context) => AlertDialog(
                        title: Text(m['name']),
                        content: SingleChildScrollView(
                          child: Text(
                            [
                              m['dosage'],
                              m['frequency'],
                              food(m),
                              m['start'],
                              m['end'],
                              m['doctor'],
                              m['instructions'],
                            ].where((v) => v != null && v != '').join('\n'),
                          ),
                        ),
                        actions: [
                          TextButton(
                            onPressed: () => Navigator.pop(context),
                            child: const Text('Close'),
                          ),
                        ],
                      ),
                    ),
                  ),
                  if (!m['archived'] && !m['paused'])
                    Text("Active · Next: ${nextDose(s, m)}"),
                  Text("${m['dosage']} · ${m['frequency']}"),
                  Text(
                    m['archived']
                        ? 'Archived'
                        : m['paused']
                        ? 'Paused'
                        : (m['schedules'] as List)
                              .map((t) => t['time'].toString().substring(0, 5))
                              .join('  •  '),
                  ),
                  StockMeter(m),
                  Chip(
                    avatar: Icon(
                      low(m) ? Icons.warning_amber : Icons.inventory_2_outlined,
                    ),
                    label: Text(
                      "${m['remaining']} left${low(m) ? ' · Refill due' : ''}",
                    ),
                  ),
                  Wrap(
                    children: [
                      TextButton.icon(
                        icon: const Icon(Icons.edit_outlined),
                        onPressed: () => medicine(c, m),
                        label: const Text('Edit'),
                      ),
                      TextButton(
                        onPressed: () async {
                          final action = m['archived'] ? 'Restore' : 'Archive';
                          if (await confirm(c, "$action ${m['name']}?")) {
                            await s.run(() async {
                              await s.api.call(
                                "medications/${m['id']}/",
                                method: 'PATCH',
                                body: {'archived': !m['archived']},
                              );
                              await s.sync();
                            });
                          }
                        },
                        child: Text(m['archived'] ? 'Restore' : 'Archive'),
                      ),
                      TextButton.icon(
                        icon: const Icon(Icons.history_rounded),
                        onPressed: () => s.run(() async {
                          if (m['legacy'] == true) {
                            throw 'Stock history needs the updated server. Your stock balance is still available.';
                          }
                          final logs = await s.api.list(
                            "inventory/${m['id']}/add/",
                          );
                          if (c.mounted) {
                            await showDialog(
                              context: c,
                              builder: (ctx) => AlertDialog(
                                title: const Text('Stock history'),
                                content: SingleChildScrollView(
                                  child: Text(
                                    logs.isEmpty
                                        ? 'No refills recorded'
                                        : logs
                                              .map(
                                                (r) =>
                                                    "${DateFormat.yMMMd().format(DateTime.parse(r['created_at']).toLocal())} · ${r['reason']} · ${r['change']} units · ${r['balance']} left",
                                              )
                                              .join('\n\n'),
                                  ),
                                ),
                                actions: [
                                  TextButton(
                                    onPressed: () => Navigator.pop(ctx),
                                    child: const Text('Close'),
                                  ),
                                ],
                              ),
                            );
                          }
                        }),
                        label: const Text('Stock history'),
                      ),
                      TextButton.icon(
                        icon: const Icon(Icons.add_circle_outline),
                        onPressed: () async {
                          if (await edit(
                            c,
                            'Add stock',
                            {'units': ''},
                            (s, d, _) => s.api.post(
                              "inventory/${m['id']}/add/",
                              {'units': d['units'], 'expected': m['remaining']},
                            ),
                          )) {
                            await s.run(s.sync);
                          }
                        },
                        label: const Text('Refill'),
                      ),
                      if (m['has_photo'] == true)
                        IconButton(
                          tooltip: 'Photo',
                          icon: const Icon(Icons.photo),
                          onPressed: () => s.run(() async {
                            final bytes = await s.api.call(
                              "medicines/${m['id']}/photo/",
                              image: true,
                            );
                            if (c.mounted) {
                              await showDialog(
                                context: c,
                                builder: (_) => Dialog(
                                  child: Image.memory(bytes, cacheWidth: 800),
                                ),
                              );
                            }
                          }),
                        ),
                      IconButton(
                        tooltip: 'Delete',
                        icon: const Icon(Icons.delete_outline),
                        onPressed: () async {
                          if (await confirm(
                            c,
                            "Delete ${m['name']} and its dose history?",
                          )) {
                            await s.run(() async {
                              await s.api.call(
                                "medications/${m['id']}/",
                                method: 'DELETE',
                              );
                              await s.sync();
                            });
                          }
                        },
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
