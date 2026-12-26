import 'package:material_ui/material_ui.dart';
import 'package:intl/intl.dart';

import '../models/dose.dart';

class DailyCard extends StatelessWidget {
  final List<Dose> doses;
  final DateTime today;
  const DailyCard(this.doses, this.today, {super.key});
  @override
  Widget build(BuildContext context) {
    final taken = doses.where((d) => d.data['status'] == 'taken').length;
    final open = doses.where((d) => d.open).toList()
      ..sort((a, b) => a.due.compareTo(b.due));
    final next = open.firstOrNull;
    final count = doses.map((d) => d.data['medicine_id']).toSet().length;
    return Container(
      margin: const EdgeInsets.symmetric(vertical: 12),
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          colors: [Color(0xff143e44), Color(0xff155158)],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(24),
        boxShadow: const [
          BoxShadow(
            color: Color(0x22153660),
            blurRadius: 18,
            offset: Offset(0, 7),
          ),
        ],
      ),
      child: DefaultTextStyle(
        style: const TextStyle(color: Colors.white, fontSize: 16, height: 1.35),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        DateFormat('EEE, d MMM').format(today),
                        style: const TextStyle(
                          color: Color(0xffddf6f1),
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        '${open.length} ${open.length == 1 ? "dose" : "doses"} left',
                        style: const TextStyle(
                          fontSize: 25,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      Text(
                        '$count ${count == 1 ? "medicine" : "medicines"} today',
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                SizedBox.square(
                  dimension: 78,
                  child: Stack(
                    alignment: Alignment.center,
                    children: [
                      Positioned.fill(
                        child: TweenAnimationBuilder<double>(
                          tween: Tween(
                            begin: 0,
                            end: doses.isEmpty ? 0 : taken / doses.length,
                          ),
                          duration: const Duration(milliseconds: 550),
                          builder: (_, v, child) => CircularProgressIndicator(
                            value: v,
                            strokeWidth: 7,
                            strokeCap: StrokeCap.round,
                            color: const Color(0xff84dfcd),
                            backgroundColor: Colors.white24,
                          ),
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.all(8),
                        child: FittedBox(
                          child: Text(
                            '$taken taken',
                            style: const TextStyle(fontWeight: FontWeight.bold),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const Divider(height: 30, color: Colors.white24),
            if (next != null)
              Row(
                children: [
                  const Icon(Icons.alarm_rounded, color: Color(0xff84dfcd)),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      '${next.due.isAfter(DateTime.now()) ? "Next" : "Due"} · ${DateFormat.jm().format(next.due)}\n${next.label}',
                    ),
                  ),
                ],
              )
            else
              Text(
                doses.isEmpty
                    ? 'Add a medicine to start your schedule.'
                    : 'No remaining doses scheduled today.',
              ),
            const SizedBox(height: 10),
            Wrap(
              spacing: 16,
              children: [
                for (final state in ['skipped', 'missed'])
                  Text(
                    '${doses.where((d) => d.data["status"] == state).length} $state',
                    style: const TextStyle(color: Color(0xffddf6f1)),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class DoseStamp extends StatelessWidget {
  final Dose dose;
  const DoseStamp(this.dose, {super.key});
  @override
  Widget build(BuildContext context) {
    final status = dose.open
        ? (dose.due.isAfter(DateTime.now()) ? 'Upcoming' : 'Due now')
        : dose.data['status'] as String;
    final (ink, bg, icon) = switch (status) {
      'taken' => (
        const Color(0xff116448),
        const Color(0xffdaf8ea),
        Icons.check_circle_outline,
      ),
      'missed' => (
        const Color(0xffa11b30),
        const Color(0xffffe4e9),
        Icons.error_outline,
      ),
      'Due now' => (
        const Color(0xff854400),
        const Color(0xffffefce),
        Icons.notifications_active_outlined,
      ),
      'skipped' => (
        const Color(0xff526b70),
        const Color(0xfff3f8f8),
        Icons.skip_next,
      ),
      _ => (const Color(0xff155158), const Color(0xffddf6f1), Icons.schedule),
    };
    return Wrap(
      spacing: 12,
      runSpacing: 6,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        Text(
          DateFormat('d MMM · h:mm a').format(dose.due),
          style: Theme.of(context).textTheme.titleSmall
              ?.copyWith(fontWeight: FontWeight.w700),
        ),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
          decoration: BoxDecoration(
            color: bg,
            borderRadius: BorderRadius.circular(20),
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(icon, size: 16, color: ink),
              const SizedBox(width: 5),
              Text(
                status[0].toUpperCase() + status.substring(1),
                style: TextStyle(color: ink, fontWeight: FontWeight.w600),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class MedicineArt extends CustomPainter {
  final String category;
  const MedicineArt(this.category);
  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(size.width / 64);
    canvas.translate(32, 32);
    final shadow = Paint()
      ..color = const Color(0x33234e83)
      ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 3);
    canvas.drawOval(const Rect.fromLTWH(-19, 13, 39, 8), shadow);
    canvas.rotate(-0.62);
    final pale = Paint()
      ..shader = const LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: [
          Color(0xffb3e6de),
          Colors.white,
          Color(0xffddf6f1),
          Color(0xff84dfcd),
        ],
      ).createShader(const Rect.fromLTWH(-24, -12, 48, 24));
    final blue = Paint()
      ..shader = const LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: [
          Color(0xff155158),
          Color(0xff84dfcd),
          Color(0xff21827c),
          Color(0xff143e44),
        ],
      ).createShader(const Rect.fromLTWH(-24, -12, 48, 24));
    if (category.contains('tablet')) {
      canvas.drawCircle(
        const Offset(0, 3),
        18,
        Paint()..color = const Color(0xff8abebb),
      );
      canvas.drawCircle(Offset.zero, 18, pale);
      canvas.drawLine(
        const Offset(-16, 0),
        const Offset(16, 0),
        Paint()
          ..color = const Color(0xff84dfcd)
          ..strokeWidth = 2,
      );
    } else {
      final shape = RRect.fromRectAndRadius(
        const Rect.fromLTWH(-24, -11, 48, 22),
        const Radius.circular(11),
      );
      canvas.drawRRect(shape, pale);
      canvas.clipRRect(shape);
      canvas.drawRect(const Rect.fromLTWH(-25, -12, 25, 24), blue);
      canvas.drawLine(
        const Offset(-17, -6),
        const Offset(-5, -6),
        Paint()
          ..color = Colors.white54
          ..strokeCap = StrokeCap.round
          ..strokeWidth = 2,
      );
    }
  }

  @override
  bool shouldRepaint(MedicineArt old) => old.category != category;
}
