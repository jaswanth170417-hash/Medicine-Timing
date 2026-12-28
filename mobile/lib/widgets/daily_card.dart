import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

import '../models/dose.dart';
import '../services/api.dart';
import 'design_system.dart';
import 'insights.dart';

/// Featured dark-teal active dose card nested inside the Home Timeline card.
class FeaturedDoseCard extends StatelessWidget {
  final Dose? dose;
  final RowData? medicine;
  final List<Dose> dayDoses;
  final DateTime selectedDate;
  final bool isToday;
  final bool telugu;
  final VoidCallback? onTaken;
  final VoidCallback? onSkip;
  final VoidCallback? onSnooze;
  final VoidCallback? onAdd;

  const FeaturedDoseCard({
    super.key,
    required this.dose,
    required this.medicine,
    required this.dayDoses,
    required this.selectedDate,
    required this.isToday,
    required this.telugu,
    this.onTaken,
    this.onSkip,
    this.onSnooze,
    this.onAdd,
  });

  @override
  Widget build(BuildContext context) {
    final takenCount =
        dayDoses.where((d) => d.data['status'] == 'taken').length;
    final dayLabel = isToday
        ? (telugu ? 'ఈ రోజు' : 'Today')
        : DateFormat('EEE, d MMM').format(selectedDate);
    final activeDose = dose;
    final isDueNow =
        activeDose != null &&
        activeDose.open &&
        !activeDose.due.isAfter(DateTime.now());
    final canAct = activeDose != null && activeDose.open;

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        gradient: MedPalette.cardGradient,
        borderRadius: BorderRadius.circular(24),
        boxShadow: const [
          BoxShadow(
            color: Color(0x2e0f3137),
            blurRadius: 18,
            offset: Offset(0, 8),
          ),
        ],
      ),
      child: DefaultTextStyle(
        style: const TextStyle(color: Colors.white, fontSize: 15, height: 1.3),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Top pills row: "Today" & "10:00 AM"
            Wrap(alignment: WrapAlignment.spaceBetween, crossAxisAlignment: WrapCrossAlignment.center, spacing: 8, runSpacing: 6,
              children: [
                _HeaderPill(label: dayLabel),

                _HeaderPill(
                  highlighted: activeDose != null,
                  icon: activeDose != null
                      ? Icons.notifications_none_rounded
                      : Icons.check_circle_outline_rounded,
                  label: activeDose != null
                      ? DateFormat('h:mma').format(activeDose.due)
                      : (dayDoses.isEmpty
                          ? (telugu ? 'షెడ్యూల్ లేదు' : 'No doses')
                          : '$takenCount/${dayDoses.length} ${telugu ? 'తీసుకున్నారు' : 'taken'}'),
                ),
              ],
            ),
            const SizedBox(height: 16),
            if (activeDose != null) ...[
              Row(
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  SizedBox(
                    width: 62,
                    child: Column(
                      children: [
                        SizedBox.square(
                          dimension: 40,
                          child: CustomPaint(
                            painter: MedicineArt(
                              (medicine?['category'] ?? '')
                                  .toString()
                                  .toLowerCase(),
                              variant: 0,
                            ),
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          _shortDoseLabel(
                            activeDose.data['dosage']?.toString() ?? '',
                          ),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          textAlign: TextAlign.center,
                          style: const TextStyle(
                            color: Color(0xffd7ecea),
                            fontSize: 12,
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          activeDose.data['medicine__name']?.toString() ??
                              'Medicine',
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 19,
                            fontWeight: FontWeight.w700,
                            letterSpacing: -0.3,
                          ),
                        ),
                        const SizedBox(height: 6),
                        Row(
                          children: [
                            const Icon(
                              Icons.restaurant_rounded,
                              size: 14,
                              color: MedPalette.mint,
                            ),
                            const SizedBox(width: 6),
                            Flexible(
                              child: Text(
                                foodLabel(medicine ?? const {}),
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                  color: Color(0xffcfe4e3),
                                  fontSize: 13.5,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              // Full-width outlined translucent "✓ Taken" button matching photo
              if (canAct && isDueNow) ...[
                _TakenPillButton(
                  label: telugu ? 'తీసుకున్నాను' : 'Taken',
                  onPressed: onTaken,
                ),
                const SizedBox(height: 8),
                Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    TextButton.icon(
                      style: TextButton.styleFrom(
                        foregroundColor: const Color(0xffd4ecea),
                        visualDensity: VisualDensity.compact,
                      ),
                      onPressed: onSkip,
                      icon: const Icon(Icons.skip_next_rounded, size: 17),
                      label: Text(telugu ? 'వదిలివేయి' : 'Skip'),
                    ),
                    const SizedBox(width: 10),
                    TextButton.icon(
                      style: TextButton.styleFrom(
                        foregroundColor: const Color(0xffd4ecea),
                        visualDensity: VisualDensity.compact,
                      ),
                      onPressed: onSnooze,
                      icon: const Icon(Icons.snooze_rounded, size: 17),
                      label: Text(telugu ? '10 ని. తర్వాత' : 'Snooze 10m'),
                    ),
                  ],
                ),
              ] else if (canAct) ...[
                Container(
                  height: 46,
                  decoration: BoxDecoration(
                    color: Colors.white.withValues(alpha: 0.1),
                    borderRadius: BorderRadius.circular(24),
                    border: Border.all(
                      color: Colors.white.withValues(alpha: 0.42),
                    ),
                  ),
                  alignment: Alignment.center,
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(
                        Icons.schedule_rounded,
                        size: 18,
                        color: MedPalette.mint,
                      ),
                      const SizedBox(width: 8),
                      Text(
                        telugu
                            ? 'రాబోయే మోతాదు · $takenCount/${dayDoses.length} తీసుకున్నారు'
                            : 'Upcoming · $takenCount/${dayDoses.length} taken',
                        style: const TextStyle(
                          color: Colors.white,
                          fontWeight: FontWeight.w600,
                          fontSize: 14,
                        ),
                      ),
                    ],
                  ),
                ),
              ] else ...[
                Container(
                  height: 46,
                  decoration: BoxDecoration(
                    color: MedPalette.mint.withValues(alpha: 0.2),
                    borderRadius: BorderRadius.circular(24),
                    border: Border.all(
                      color: MedPalette.mint.withValues(alpha: 0.6),
                    ),
                  ),
                  alignment: Alignment.center,
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(
                        Icons.check_circle_rounded,
                        size: 18,
                        color: MedPalette.mint,
                      ),
                      const SizedBox(width: 8),
                      Text(
                        activeDose.data['status'] == 'taken'
                            ? (telugu ? 'తీసుకున్నారు' : 'Taken')
                            : activeDose.data['status'].toString(),
                        style: const TextStyle(
                          color: Colors.white,
                          fontWeight: FontWeight.w600,
                          fontSize: 14,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ] else ...[
              Row(
                children: [
                  SizedBox.square(
                    dimension: 60,
                    child: Stack(
                      alignment: Alignment.center,
                      children: [
                        Positioned.fill(
                          child: TweenAnimationBuilder<double>(
                            tween: Tween(
                              begin: 0,
                              end: dayDoses.isEmpty
                                  ? 0
                                  : takenCount / dayDoses.length,
                            ),
                            duration: const Duration(milliseconds: 550),
                            builder: (_, v, _) => CircularProgressIndicator(
                              value: v,
                              strokeWidth: 6,
                              strokeCap: StrokeCap.round,
                              color: MedPalette.mint,
                              backgroundColor: Colors.white24,
                            ),
                          ),
                        ),
                        FittedBox(
                          child: Text(
                            '$takenCount taken',
                            style: const TextStyle(
                              fontWeight: FontWeight.bold,
                              fontSize: 12,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 16),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          dayDoses.isEmpty
                              ? (telugu
                                  ? 'మందులు జోడించండి'
                                  : 'No doses scheduled')
                              : (telugu
                                  ? 'ఈ రోజు పూర్తయింది!'
                                  : 'All caught up!'),
                          style: const TextStyle(
                            fontSize: 19,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          dayDoses.isEmpty
                              ? (telugu
                                  ? 'మీ మొదటి మందు సమయాన్ని జోడించండి.'
                                  : 'Add a medicine to start timely reminders.')
                              : '$takenCount/${dayDoses.length} ${telugu ? 'మోతాదులు తీసుకున్నారు' : 'doses taken today.'}',
                          style: const TextStyle(
                            color: Color(0xffcfe4e3),
                            fontSize: 13.5,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              if (onAdd != null) ...[
                const SizedBox(height: 16),
                _TakenPillButton(
                  icon: Icons.add_rounded,
                  label: telugu ? 'మందు చేర్చు' : 'Add medicine',
                  onPressed: onAdd,
                ),
              ],
            ],
          ],
        ),
      ),
    );
  }
}

class _HeaderPill extends StatelessWidget {
  final IconData? icon;
  final String label;
  final bool highlighted;
  const _HeaderPill({this.icon, required this.label, this.highlighted = false});

  @override
  Widget build(BuildContext context) {
    final foreground = highlighted ? MedPalette.ink : Colors.white;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(
        color: highlighted ? MedPalette.mint : Colors.white.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[
            Icon(icon, size: 14, color: foreground),
            const SizedBox(width: 5),
          ],
          Text(
            label,
            style: TextStyle(
              color: foreground,
              fontSize: 12.5,
              fontWeight: FontWeight.w500,
            ),
          ),
        ],
      ),
    );
  }
}

class _TakenPillButton extends StatelessWidget {
  final IconData icon;
  final String label;
  final VoidCallback? onPressed;

  const _TakenPillButton({
    this.icon = Icons.check_circle_rounded,
    required this.label,
    required this.onPressed,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.white.withValues(alpha: 0.14),
      shape: StadiumBorder(
        side: BorderSide(
          color: Colors.white.withValues(alpha: 0.65),
          width: 1.2,
        ),
      ),
      child: InkWell(
        customBorder: const StadiumBorder(),
        onTap: onPressed,
        child: SizedBox(
          height: 46,
          child: Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(icon, color: Colors.white, size: 19),
              const SizedBox(width: 8),
              Text(
                label,
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 15,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

String _shortDoseLabel(String dosage) {
  final trimmed = dosage.trim();
  if (trimmed.isEmpty) return '1 Dose';
  return trimmed.length > 10 ? trimmed.split(' ').first : trimmed;
}

String foodLabel(RowData m) {
  final raw = food(m);
  return switch (raw) {
    'Before food' => 'Before Meals',
    'After food' => 'After Meals',
    'With food' => 'With Meals',
    _ => 'Anytime',
  };
}

/// Dose Schedule card styled like the Amoxicillin & Vitamin D cards in the photo.
class DoseScheduleCard extends StatelessWidget {
  final Dose dose;
  final RowData medicine;
  final int index;
  final bool showActions;
  final bool telugu;
  final VoidCallback? onTaken;
  final VoidCallback? onSkip;
  final VoidCallback? onSnooze;

  const DoseScheduleCard({
    super.key,
    required this.dose,
    required this.medicine,
    required this.index,
    required this.showActions,
    this.telugu = false,
    this.onTaken,
    this.onSkip,
    this.onSnooze,
  });

  @override
  Widget build(BuildContext context) {
    final name = dose.data['medicine__name']?.toString() ?? 'Medicine';
    final dosage = dose.data['dosage']?.toString() ?? '—';
    final category = medicine['category']?.toString() ?? 'Tablet';
    final frequency =
        (medicine['frequency']?.toString().trim().isNotEmpty == true)
            ? medicine['frequency'].toString()
            : DateFormat('h:mm a').format(dose.due);
    final meal = foodLabel(medicine);

    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: MedPalette.cardBg(context),
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: MedPalette.subtleBorder(context)),
        boxShadow: MedPalette.softShadow(context),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 48,
                height: 48,
                padding: const EdgeInsets.all(8),
                decoration: BoxDecoration(
                  color: MedPalette.tileBg(context),
                  borderRadius: BorderRadius.circular(14),
                ),
                child: CustomPaint(
                  painter: MedicineArt(
                    category.toLowerCase(),
                    variant: index % 3,
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      name,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 16.5,
                        fontWeight: FontWeight.w700,
                        color: MedPalette.primaryText(context),
                      ),
                    ),
                    const SizedBox(height: 3),
                    Text(
                      '$category · ${DateFormat('h:mm a').format(dose.due)}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 13,
                        color: MedPalette.secondaryText(context),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              _StatusChip(dose: dose),
            ],
          ),
          const SizedBox(height: 14),
          // 3-column metadata row matching photo (Before Meals / Dose / Frequency)
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            decoration: BoxDecoration(
              color: MedPalette.tileBg(context),
              borderRadius: BorderRadius.circular(16),
            ),
            child: Row(
              children: [
                Expanded(
                  child: _MetaCol(
                    label: telugu ? 'ఆహారం' : 'Meal',
                    value: meal,
                  ),
                ),
                Expanded(
                  child: _MetaCol(
                    label: telugu ? 'మోతాదు' : 'Dose',
                    value: dosage,
                  ),
                ),
                Expanded(
                  child: _MetaCol(
                    label: telugu ? 'సమయం' : 'Frequency',
                    value: frequency,
                  ),
                ),
              ],
            ),
          ),
          if (showActions &&
              dose.open &&
              !dose.due.isAfter(DateTime.now())) ...[
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                FilledButton.icon(
                  style: FilledButton.styleFrom(
                    backgroundColor: MedPalette.deepTeal,
                    foregroundColor: Colors.white,
                    minimumSize: const Size(0, 40),
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    shape: const StadiumBorder(),
                  ),
                  icon: const Icon(Icons.check_circle_outline, size: 18),
                  onPressed: onTaken,
                  label: Text(telugu ? 'తీసుకున్నాను' : 'Taken'),
                ),
                OutlinedButton.icon(
                  style: OutlinedButton.styleFrom(
                    minimumSize: const Size(0, 40),
                    padding: const EdgeInsets.symmetric(horizontal: 14),
                    shape: const StadiumBorder(),
                  ),
                  icon: const Icon(Icons.skip_next_rounded, size: 18),
                  onPressed: onSkip,
                  label: Text(telugu ? 'వదిలివేయి' : 'Skip'),
                ),
                TextButton.icon(
                  style: TextButton.styleFrom(
                    minimumSize: const Size(0, 40),
                  ),
                  icon: const Icon(Icons.snooze_rounded, size: 18),
                  onPressed: onSnooze,
                  label: Text(telugu ? '10 ని.' : 'Snooze 10m'),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _MetaCol extends StatelessWidget {
  final String label;
  final String value;
  const _MetaCol({required this.label, required this.value});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 3),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.w500,
              color: MedPalette.secondaryText(context),
            ),
          ),
          const SizedBox(height: 3),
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
}

class _StatusChip extends StatelessWidget {
  final Dose dose;
  const _StatusChip({required this.dose});

  @override
  Widget build(BuildContext context) {
    final status = dose.open
        ? (dose.due.isAfter(DateTime.now()) ? 'Upcoming' : 'Due')
        : dose.data['status'] as String;
    final (ink, bg, icon) = switch (status) {
      'taken' => (
          const Color(0xff0f6951),
          const Color(0xffdaf7ec),
          Icons.check_circle_outline_rounded,
        ),
      'missed' => (
          const Color(0xffa82433),
          const Color(0xffffe5e8),
          Icons.error_outline_rounded,
        ),
      'Due' => (
          const Color(0xff8e4a00),
          const Color(0xffffefcf),
          Icons.notifications_active_outlined,
        ),
      'skipped' => (
          const Color(0xff526b70),
          const Color(0xffebf1f2),
          Icons.skip_next_rounded,
        ),
      _ => (
          MedPalette.primaryTeal,
          MedPalette.lightMint,
          Icons.schedule_rounded,
        ),
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(18),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 13, color: ink),
          const SizedBox(width: 4),
          Text(
            status[0].toUpperCase() + status.substring(1),
            style: TextStyle(
              color: ink,
              fontSize: 11.5,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}

class DoseStamp extends StatelessWidget {
  final Dose dose;
  const DoseStamp(this.dose, {super.key});
  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: 10,
      runSpacing: 6,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        Text(
          DateFormat('d MMM · h:mm a').format(dose.due),
          style: Theme.of(context).textTheme.titleSmall?.copyWith(
                fontWeight: FontWeight.w700,
                color: MedPalette.primaryText(context),
              ),
        ),
        _StatusChip(dose: dose),
      ],
    );
  }
}

class MedicineArt extends CustomPainter {
  final String category;
  final int variant;
  const MedicineArt(this.category, {this.variant = 0});

  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(size.width / 64);
    canvas.translate(32, 32);
    final shadow = Paint()
      ..color = const Color(0x280f3137)
      ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 3);
    canvas.drawOval(const Rect.fromLTWH(-18, 14, 36, 7), shadow);
    canvas.rotate(-0.62);

    // Match the vibrant red/blue, pink/white, and teal/mint pills in the photo.
    final (topColors, bottomColors) = switch (variant) {
      0 => (
          const [Color(0xffef5350), Color(0xffd63d3a)],
          const [Color(0xff2979ff), Color(0xff1b5fd1)],
        ),
      1 => (
          const [Color(0xfff48fb1), Color(0xffec407a)],
          const [Color(0xfffce4ec), Color(0xfff48fb1)],
        ),
      _ => (
          const [Color(0xff84dfcd), Color(0xff26a69a)],
          const [Color(0xff155158), Color(0xff0f3137)],
        ),
    };

    final half1 = Paint()
      ..shader = LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: topColors,
      ).createShader(const Rect.fromLTWH(-24, -12, 48, 24));
    final half2 = Paint()
      ..shader = LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: bottomColors,
      ).createShader(const Rect.fromLTWH(-24, -12, 48, 24));

    if (category.contains('tablet')) {
      canvas.drawCircle(
        const Offset(0, 3),
        18,
        Paint()..color = topColors.last.withValues(alpha: 0.45),
      );
      canvas.drawCircle(Offset.zero, 18, half1);
      canvas.drawLine(
        const Offset(-16, 0),
        const Offset(16, 0),
        Paint()
          ..color = Colors.white.withValues(alpha: 0.6)
          ..strokeWidth = 2.2,
      );
    } else {
      final shape = RRect.fromRectAndRadius(
        const Rect.fromLTWH(-24, -11, 48, 22),
        const Radius.circular(11),
      );
      canvas.drawRRect(shape, half2);
      canvas.save();
      canvas.clipRRect(shape);
      canvas.drawRect(const Rect.fromLTWH(-25, -12, 25, 24), half1);
      canvas.drawLine(
        const Offset(-17, -6),
        const Offset(-4, -6),
        Paint()
          ..color = Colors.white.withValues(alpha: 0.65)
          ..strokeCap = StrokeCap.round
          ..strokeWidth = 2.4,
      );
      canvas.restore();
    }
  }

  @override
  bool shouldRepaint(MedicineArt old) =>
      old.category != category || old.variant != variant;
}
