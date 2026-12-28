import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/dose.dart';
import '../services/api.dart';
import '../state/session.dart';
import '../widgets/design_system.dart';
import '../widgets/editor.dart';
import '../widgets/insights.dart';
import '../widgets/paged_column.dart';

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
      'units_per_dose': m['units_per_dose'] ?? '',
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
    if (!saved) return;
    await s.run(() async {
      await s.sync();
      if (!s.enabled && (await s.api.vault.read(key: 'alerts')) == null) {
        await s.setReminders(true);
      }
    });
    if (!c.mounted) return;
    ScaffoldMessenger.of(c).showSnackBar(
      SnackBar(content: Text(s.alarmStatus)),
    );
  });
}

class Medicines extends StatelessWidget {
  const Medicines({super.key});
  @override
  Widget build(BuildContext c) {
    final s = c.watch<Session>();
    final te = s.telugu;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(
          padding: const EdgeInsets.only(top: 6, bottom: 16),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      te ? 'నా మందులు' : 'Medicines',
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 25,
                        fontWeight: FontWeight.w600,
                        letterSpacing: -0.4,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      '${s.meds.where((m) => m['archived'] == false).length} active · ${s.meds.where(low).length} low stock',
                      style: const TextStyle(
                        color: Color(0xffd2e5e4),
                        fontSize: 13.5,
                      ),
                    ),
                  ],
                ),
              ),
              FilledButton.icon(
                style: FilledButton.styleFrom(
                  backgroundColor: Colors.white,
                  foregroundColor: MedPalette.deepTeal,
                  minimumSize: const Size(0, 44),
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  shape: const StadiumBorder(),
                ),
                onPressed: () => medicine(c),
                icon: const Icon(Icons.add_rounded, size: 19),
                label: Text(
                  te ? 'చేర్చు' : 'Add',
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
        ),
        if (s.meds.isEmpty && !s.busy)
          Container(
            padding: const EdgeInsets.all(28),
            decoration: BoxDecoration(
              color: MedPalette.cardBg(c),
              borderRadius: BorderRadius.circular(28),
              boxShadow: MedPalette.softShadow(c),
            ),
            child: Column(
              children: [
                const CircleAvatar(
                  radius: 28,
                  backgroundColor: MedPalette.lightMint,
                  child: Icon(
                    Icons.medication_outlined,
                    size: 30,
                    color: MedPalette.deepTeal,
                  ),
                ),
                const SizedBox(height: 14),
                Text(
                  te
                      ? 'ఇంకా మందులు లేవు. మీ మొదటి షెడ్యూల్‌ను జోడించండి.'
                      : 'No medicines yet. Add your first schedule.',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    color: MedPalette.secondaryText(c),
                    fontSize: 15,
                  ),
                ),
                const SizedBox(height: 16),
                FilledButton.icon(
                  onPressed: () => medicine(c),
                  icon: const Icon(Icons.add_rounded),
                  label: Text(te ? 'మందు చేర్చు' : 'Add medicine'),
                ),
              ],
            ),
          ),
        PagedColumn(
            count: s.meds.length,
            itemBuilder: (context, i) {
              final m = s.meds[i];
              final isLow = low(m);
              final timesText = m['archived'] == true
                  ? 'Archived'
                  : m['paused'] == true
                      ? 'Paused'
                      : (m['schedules'] as List)
                          .map((t) => t['time'].toString().substring(0, 5))
                          .join('  •  ');
              return Container(
                margin: const EdgeInsets.only(bottom: 14),
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: MedPalette.cardBg(c),
                  borderRadius: BorderRadius.circular(26),
                  border: Border.all(color: MedPalette.subtleBorder(c)),
                  boxShadow: MedPalette.softShadow(c),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    InkWell(
                      borderRadius: BorderRadius.circular(18),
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
                      child: Row(
                        children: [
                          Portrait(m, radius: 24, variant: i % 3),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  m['name'].toString(),
                                  style: TextStyle(
                                    fontSize: 17.5,
                                    fontWeight: FontWeight.w700,
                                    color: MedPalette.primaryText(c),
                                  ),
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  "${m['category']} · ${food(m)}",
                                  style: TextStyle(
                                    color: MedPalette.secondaryText(c),
                                    fontSize: 13,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 10,
                              vertical: 5,
                            ),
                            decoration: BoxDecoration(
                              color: isLow
                                  ? const Color(0xffffece8)
                                  : MedPalette.lightMint,
                              borderRadius: BorderRadius.circular(18),
                            ),
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(
                                  isLow
                                      ? Icons.warning_amber_rounded
                                      : Icons.inventory_2_outlined,
                                  size: 14,
                                  color: isLow
                                      ? MedPalette.coral
                                      : MedPalette.deepTeal,
                                ),
                                const SizedBox(width: 4),
                                Text(
                                  "${m['remaining']} left",
                                  style: TextStyle(
                                    fontSize: 11.5,
                                    fontWeight: FontWeight.w700,
                                    color: isLow
                                        ? MedPalette.coral
                                        : MedPalette.deepTeal,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 12),
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 12,
                        vertical: 10,
                      ),
                      decoration: BoxDecoration(
                        color: MedPalette.tileBg(c),
                        borderRadius: BorderRadius.circular(16),
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: _MedStat(
                              label: 'Dose',
                              value: m['dosage'].toString(),
                            ),
                          ),
                          Expanded(
                            child: _MedStat(
                              label: 'Frequency',
                              value: m['frequency'].toString(),
                            ),
                          ),
                          Expanded(
                            child: _MedStat(
                              label: 'Times',
                              value: timesText.isEmpty ? '—' : timesText,
                            ),
                          ),
                        ],
                      ),
                    ),
                    if (!m['archived'] && !m['paused'])
                      Padding(
                        padding: const EdgeInsets.only(top: 10),
                        child: Text(
                          "Next: ${nextDose(s, m)}",
                          style: TextStyle(
                            fontSize: 12.5,
                            fontWeight: FontWeight.w600,
                            color: MedPalette.secondaryText(c),
                          ),
                        ),
                      ),
                    StockMeter(m),
                    const SizedBox(height: 10),
                    Wrap(
                      spacing: 4,
                      runSpacing: 2,
                      children: [
                        TextButton.icon(
                          icon: const Icon(Icons.edit_outlined, size: 17),
                          onPressed: () => medicine(c, m),
                          label: const Text('Edit'),
                        ),
                        TextButton.icon(
                          icon: const Icon(
                            Icons.add_circle_outline,
                            size: 17,
                          ),
                          onPressed: () async {
                            if (await edit(
                              c,
                              'Add stock',
                              {'units': ''},
                              (s, d, _) => s.api.post(
                                "inventory/${m['id']}/add/",
                                {
                                  'units': d['units'],
                                  'expected': m['remaining'],
                                },
                              ),
                            )) {
                              await s.run(s.sync);
                            }
                          },
                          label: const Text('Refill'),
                        ),
                        TextButton.icon(
                          icon: const Icon(Icons.history_rounded, size: 17),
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
                          label: const Text('History'),
                        ),
                        TextButton(
                          onPressed: () async {
                            final action =
                                m['archived'] ? 'Restore' : 'Archive';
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
                        if (m['has_photo'] == true)
                          IconButton(
                            tooltip: 'Photo',
                            icon: const Icon(Icons.photo_outlined),
                            onPressed: () => s.run(() async {
                              final bytes = await s.api.call(
                                "medicines/${m['id']}/photo/",
                                image: true,
                              );
                              if (c.mounted) {
                                await showDialog(
                                  context: c,
                                  builder: (_) => Dialog(
                                    child: Image.memory(
                                      bytes,
                                      cacheWidth: 800,
                                    ),
                                  ),
                                );
                              }
                            }),
                          ),
                        IconButton(
                          tooltip: 'Delete',
                          icon: const Icon(
                            Icons.delete_outline,
                            color: MedPalette.coral,
                          ),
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
              );
            },
          ),
      ],
    );
  }
}

class _MedStat extends StatelessWidget {
  final String label;
  final String value;
  const _MedStat({required this.label, required this.value});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(horizontal: 3),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              label,
              style: TextStyle(
                fontSize: 11,
                color: MedPalette.secondaryText(context),
              ),
            ),
            const SizedBox(height: 2),
            Text(
              value,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                fontSize: 12.5,
                fontWeight: FontWeight.w700,
                color: MedPalette.primaryText(context),
              ),
            ),
          ],
        ),
      );
}
