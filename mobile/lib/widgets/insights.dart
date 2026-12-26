import 'daily_card.dart';

import 'package:material_ui/material_ui.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../state/session.dart';
import '../services/api.dart';

String nextDose(Session s, RowData m) {
  final dates =
      s.doses
          .where(
            (d) =>
                d.open &&
                d.data['medicine_id'] == m['id'] &&
                d.due.isAfter(DateTime.now()),
          )
          .map((d) => d.due)
          .toList()
        ..sort();
  return dates.isEmpty
      ? 'None in next 14 days'
      : DateFormat('MMM d, HH:mm').format(dates.first);
}

String food(RowData m) => m['food'] == 'before'
    ? 'Before food'
    : m['food'] == 'after'
    ? 'After food'
    : (m['instructions'] ?? '').toString().startsWith('With food.')
    ? 'With food'
    : 'No food instruction';

class Portrait extends StatefulWidget {
  final RowData data;
  const Portrait(this.data, {super.key});
  @override
  State<Portrait> createState() => _PortraitState();
}

class _PortraitState extends State<Portrait> {
  Future<dynamic>? photo;
  void load() {
    final id = widget.data['id'];
    photo = widget.data['has_photo'] == true
        ? context.read<Session>().api.call(
            id == null ? 'profile/photo/' : 'medicines/$id/photo/',
            image: true,
          )
        : null;
  }

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void didUpdateWidget(Portrait old) {
    super.didUpdateWidget(old);
    if (old.data['id'] != widget.data['id'] ||
        old.data['has_photo'] != widget.data['has_photo']) {
      load();
    }
  }

  @override
  Widget build(BuildContext context) => FutureBuilder(
    future: photo,
    builder: (c, v) => CircleAvatar(
      radius: 24,
      backgroundColor: const Color(0xffddf6f1),
      child: photo != null && v.hasData
          ? ClipOval(
              child: Image.memory(
                v.data,
                width: 48,
                height: 48,
                fit: BoxFit.cover,
                cacheWidth: 120,
              ),
            )
          : widget.data['id'] == null
          ? Text(
              (widget.data['full_name'] as String? ?? '')
                      .trim()
                      .characters
                      .firstOrNull
                      ?.toUpperCase() ??
                  'M',
              style: const TextStyle(
                color: Color(0xff155158),
                fontWeight: FontWeight.bold,
                fontSize: 21,
              ),
            )
          : CustomPaint(
              size: const Size.square(48),
              painter: MedicineArt(
                (widget.data['category'] ?? '').toString().toLowerCase(),
              ),
            ),
    ),
  );
}

class StockMeter extends StatelessWidget {
  final RowData m;
  const StockMeter(this.m, {super.key});
  @override
  Widget build(BuildContext context) {
    final int left = m['remaining'], threshold = m['threshold'];
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Initial: ${m["initial"] ?? "—"} · Refill at $threshold units'),
          const SizedBox(height: 6),
          if ((m['initial'] ?? 0) > 0)
            LinearProgressIndicator(
              value: (left / (m['initial'] as int)).clamp(0.0, 1.0).toDouble(),
              minHeight: 8,
              borderRadius: BorderRadius.circular(8),
              color: left == 0
                  ? const Color(0xffdc2626)
                  : left <= threshold
                  ? const Color(0xfff59e0b)
                  : const Color(0xff16a34a),
            ),
        ],
      ),
    );
  }
}

class Trends extends StatelessWidget {
  final bool full;
  const Trends(this.full, {super.key});
  @override
  Widget build(BuildContext c) {
    final s = c.watch<Session>();
    Widget bar(String label, RowData stats) {
      final counts = Map<String, int>.from(stats['counts'] ?? {});
      final int n = counts['taken'] ?? 0,
          total = n + (counts['missed'] ?? 0) + (counts['skipped'] ?? 0);
      final double ratio = total == 0 ? 0 : n / total;
      return Padding(
        padding: const EdgeInsets.symmetric(vertical: 8),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              total == 0
                  ? '$label · No completed records'
                  : '$label · ${(ratio * 100).round()}% ($n of $total)',
            ),
            const SizedBox(height: 6),
            TweenAnimationBuilder<double>(
              duration: const Duration(milliseconds: 450),
              tween: Tween(begin: 0, end: ratio),
              builder: (_, v, child) => LinearProgressIndicator(
                value: v,
                minHeight: 9,
                borderRadius: BorderRadius.circular(8),
              ),
            ),
          ],
        ),
      );
    }

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Dose adherence', style: Theme.of(c).textTheme.titleMedium),
            if (full) bar('Today', s.summary),
            bar('Last 7 days', s.week),
            if (full) bar('This month', s.month),
            const Text('Taken out of taken, skipped and missed doses.'),
          ],
        ),
      ),
    );
  }
}
