import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../services/api.dart';
import '../state/session.dart';
import 'daily_card.dart';
import 'design_system.dart';

String nextDose(Session s, RowData m) {
  final dates = s.doses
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
  final double radius;
  final int variant;
  const Portrait(
    this.data, {
    super.key,
    this.radius = 24,
    this.variant = 0,
  });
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
  Widget build(BuildContext context) {
    final d = widget.radius * 2;
    return FutureBuilder(
      future: photo,
      builder: (c, v) => CircleAvatar(
        radius: widget.radius,
        backgroundColor: MedPalette.lightMint,
        child: photo != null && v.hasData
            ? ClipOval(
                child: Image.memory(
                  v.data,
                  width: d,
                  height: d,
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
                    style: TextStyle(
                      color: MedPalette.deepTeal,
                      fontWeight: FontWeight.bold,
                      fontSize: widget.radius * 0.85,
                    ),
                  )
                : CustomPaint(
                    size: Size.square(d),
                    painter: MedicineArt(
                      (widget.data['category'] ?? '').toString().toLowerCase(),
                      variant: widget.variant,
                    ),
                  ),
      ),
    );
  }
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
          Text(
            'Initial: ${m["initial"] ?? "—"} · Refill at $threshold units',
            style: TextStyle(
              fontSize: 12,
              color: MedPalette.secondaryText(context),
            ),
          ),
          const SizedBox(height: 6),
          if ((m['initial'] ?? 0) > 0)
            ClipRRect(
              borderRadius: BorderRadius.circular(8),
              child: LinearProgressIndicator(
                value:
                    (left / (m['initial'] as int)).clamp(0.0, 1.0).toDouble(),
                minHeight: 7,
                backgroundColor: MedPalette.tileBg(context),
                color: left == 0
                    ? const Color(0xffdc2626)
                    : left <= threshold
                        ? MedPalette.coral
                        : MedPalette.primaryTeal,
              ),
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
            Wrap(alignment: WrapAlignment.spaceBetween, crossAxisAlignment: WrapCrossAlignment.center, spacing: 8, runSpacing: 6,
              children: [
                Text(
                  label,
                  style: TextStyle(
                    fontWeight: FontWeight.w600,
                    fontSize: 13.5,
                    color: MedPalette.primaryText(c),
                  ),
                ),

                Text(
                  total == 0
                      ? 'No records'
                      : '${(ratio * 100).round()}% ($n/$total)',
                  style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w600,
                    color: MedPalette.secondaryText(c),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 6),
            ClipRRect(
              borderRadius: BorderRadius.circular(10),
              child: TweenAnimationBuilder<double>(
                duration: const Duration(milliseconds: 450),
                tween: Tween(begin: 0, end: ratio),
                builder: (_, v, _) => LinearProgressIndicator(
                  value: v,
                  minHeight: 8,
                  color: MedPalette.isDark(c)
                      ? MedPalette.mint
                      : MedPalette.primaryTeal,
                  backgroundColor: MedPalette.tileBg(c),
                ),
              ),
            ),
          ],
        ),
      );
    }

    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: MedPalette.cardBg(c),
        borderRadius: BorderRadius.circular(26),
        boxShadow: MedPalette.softShadow(c),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Dose adherence',
            style: TextStyle(
              fontSize: 16.5,
              fontWeight: FontWeight.w700,
              color: MedPalette.primaryText(c),
            ),
          ),
          const SizedBox(height: 6),
          if (full) bar('Today', s.summary),
          bar('Last 7 days', s.week),
          if (full) bar('This month', s.month),
          const SizedBox(height: 4),
          Text(
            'Taken out of taken, skipped and missed doses.',
            style: TextStyle(
              fontSize: 12,
              color: MedPalette.secondaryText(c),
            ),
          ),
        ],
      ),
    );
  }
}
