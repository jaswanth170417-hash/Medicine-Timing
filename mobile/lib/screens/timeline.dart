import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:timezone/timezone.dart' as tz;

import '../models/dose.dart';
import '../state/session.dart';
import '../widgets/daily_card.dart';
import '../widgets/design_system.dart';
import '../widgets/editor.dart';
import '../widgets/insights.dart';
import '../widgets/paged_column.dart';
import 'medicines.dart';

class Timeline extends StatelessWidget {
  final ValueChanged<DateTime>? onDay;
  final VoidCallback? onOpenCalendar;
  final VoidCallback? onOpenAlerts;
  final VoidCallback? onToggleHistory;
  final bool past;
  final bool calendar, alerts;

  const Timeline(
    this.past, {
    super.key,
    this.onDay,
    this.onOpenCalendar,
    this.onOpenAlerts,
    this.onToggleHistory,
    this.calendar = false,
    this.alerts = false,
  });

  Future<void> _markTaken(BuildContext c, Session s, Dose d) async {
    await s.run(() async {
      final result = await s.api.call(
        'reminders/${d.id}/taken/?receipt=1',
        method: 'POST',
        body: {},
      );
      d.data['status'] = 'taken';
      if (c.mounted) {
        ScaffoldMessenger.of(c).showSnackBar(
          SnackBar(
            duration: const Duration(seconds: 15),
            content: Text(result?['deducted'] == 0
                ? (s.telugu ? 'నమోదైంది. నిల్వ మారలేదు.' : 'Taken. Stock unchanged. Check units per dose.')
                : (s.telugu ? 'నమోదైంది' : 'Taken recorded')),
            action: result == null ? null : SnackBarAction(
              label: s.telugu ? 'రద్దు' : 'Undo',
              onPressed: () async {
                await s.undoDose(d.id, result['receipt']);
              },
            ),
          ),
        );
      }
      await s.sync();
    });
  }

  Future<void> _skipDose(BuildContext c, Session s, Dose d) async {
    if (await confirm(c, 'Mark this dose skipped?')) {
      await s.run(() async {
        await s.api.post('reminders/${d.id}/skipped/', {});
        await s.sync();
      });
    }
  }

  Future<void> _snoozeDose(Session s, Dose d) async {
    await s.run(() async {
      await s.api.post('reminders/${d.id}/snooze/', {'minutes': 10});
      await s.sync();
    });
  }

  @override
  Widget build(BuildContext c) {
    final s = c.watch<Session>();
    final te = s.telugu;
    final meds = {for (final m in s.meds) m['id']: m};

    final todayDoses = s.doses
        .where(
          (d) =>
              day(
                tz.TZDateTime.from(DateTime.parse(d.data['scheduled']), s.zone),
              ) ==
              day(s.today),
        )
        .toList()
      ..sort((a, b) => a.due.compareTo(b.due));

    final openToday = todayDoses.where((d) => d.open).toList()
      ..sort((a, b) => a.due.compareTo(b.due));
    final featured = openToday.firstOrNull ?? todayDoses.firstOrNull;

    final rows = past
        ? s.history
            .where((d) => s.filter == null || s.filter == d.data['medicine_id'])
            .toList()
        : alerts
            ? (s.doses.where((d) => d.open).toList()
              ..sort((a, b) => a.due.compareTo(b.due)))
            : todayDoses;

    final counts = {
      for (final k in ['taken', 'skipped', 'missed'])
        k: past
            ? rows.where((e) => e.data['status'] == k).length
            : (s.summary['counts']?[k] ?? 0),
    };

    final greeting = s.today.hour < 12
        ? (te ? 'శుభోదయం' : 'Good morning')
        : s.today.hour < 18
            ? (te ? 'శుభ మధ్యాహ్నం' : 'Good afternoon')
            : (te ? 'శుభ సాయంత్రం' : 'Good evening');

    final firstName = (s.profile['full_name'] ?? '').toString().trim();

    // Sunday-first week strip matching S M T W T F S in the reference photo.
    final weekStart = DateTime(
      s.today.year,
      s.today.month,
      s.today.day - (s.today.weekday % 7),
    );

    if (!past && !alerts) {
      // === HOME / DASHBOARD (Exact match to middle phone in photo) ===
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Top frosted greeting pill + notification bell
          Padding(
            padding: const EdgeInsets.only(top: 6, bottom: 18),
            child: Row(
              children: [
                Flexible(
                  child: Container(
                    padding: const EdgeInsets.fromLTRB(5, 5, 14, 5),
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.14),
                      borderRadius: BorderRadius.circular(32),
                      border: Border.all(
                        color: Colors.white.withValues(alpha: 0.2),
                      ),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Portrait(s.profile, radius: 19),
                        const SizedBox(width: 10),
                        Flexible(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Text(
                                greeting,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                  color: Color(0xffd2e5e4),
                                  fontSize: 11.5,
                                  fontWeight: FontWeight.w400,
                                ),
                              ),
                              if (firstName.isNotEmpty)
                                Text(
                                  firstName,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    color: Colors.white,
                                    fontSize: 13.5,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 10),
                CircleHeaderButton(
                  icon: Icons.notifications_none_rounded,
                  tooltip: 'Reminders',
                  showDot: openToday.isNotEmpty,
                  onPressed: onOpenAlerts,
                ),
              ],
            ),
          ),
          // Hero headline matching photo
          Padding(
            padding: const EdgeInsets.only(bottom: 18),
            child: Text(
              te
                  ? 'సమయానికి మందులతో\nఆరోగ్యంగా ఉండండి'
                  : 'Stay track your health with\ntimely reminders',
              style: const TextStyle(
                color: Colors.white,
                fontSize: 24,
                height: 1.24,
                fontWeight: FontWeight.w500,
                letterSpacing: -0.4,
              ),
            ),
          ),
          if (s.enabled)
            Card(child: ListTile(
              leading: const Icon(Icons.alarm),
              title: Text(s.alarmStatus),
              subtitle: s.lastSync == null ? null : Text(
                "${te ? 'చివరి సమకాలీకరణ' : 'Last sync'} · ${DateFormat.jm().format(s.lastSync!)}",
              ),
            )),
          if (!s.enabled || !s.alerts.checked)
            Container(
              margin: const EdgeInsets.only(bottom: 14),
              decoration: BoxDecoration(
                color: MedPalette.cardBg(c).withValues(alpha: 0.94),
                borderRadius: BorderRadius.circular(22),
                boxShadow: MedPalette.softShadow(c),
              ),
              child: ListTile(
                leading: const CircleAvatar(
                  backgroundColor: Color(0xffffece8),
                  child: Icon(
                    Icons.notifications_off_outlined,
                    color: MedPalette.coral,
                    size: 20,
                  ),
                ),
                title: const Text(
                  'Device reminders are off',
                  style: TextStyle(fontWeight: FontWeight.w600, fontSize: 14.5),
                ),
                subtitle: const Text(
                  'Tap to enable Android notifications and alarm access.',
                  style: TextStyle(fontSize: 12.5),
                ),
                trailing: const Icon(Icons.chevron_right_rounded),
                onTap: () => s.run(() => s.setReminders(true)),
              ),
            ),
          // Elevated white Timeline Card containing week strip + featured teal card
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: MedPalette.cardBg(c),
              borderRadius: BorderRadius.circular(30),
              boxShadow: MedPalette.softShadow(c),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                // Timeline header row with ⚡ and ⊞ icons
                Row(
                  children: [
                    Text(
                      te ? 'సమయ పట్టిక' : 'Timeline',
                      style: TextStyle(
                        fontSize: 17.5,
                        fontWeight: FontWeight.w700,
                        color: MedPalette.primaryText(c),
                      ),
                    ),
                    const Spacer(),
                    _TinyCircleBtn(
                      icon: Icons.bolt_rounded,
                      tooltip: 'Upcoming reminders',
                      onTap: onOpenAlerts,
                    ),
                    const SizedBox(width: 8),
                    _TinyCircleBtn(
                      icon: Icons.grid_view_rounded,
                      tooltip: 'Full calendar',
                      onTap: onOpenCalendar,
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                // Horizontal 7-day strip with diagonal hatch on past days
                Row(
                  children: [
                    for (var i = 0; i < 7; i++)
                      Expanded(
                        child: Builder(
                          builder: (context) {
                            final date = weekStart.add(Duration(days: i));
                            final active = day(date) == day(s.today);
                            final isPast = date.isBefore(
                              DateTime(s.today.year, s.today.month, s.today.day),
                            );
                            final dark = MedPalette.isDark(c);
                            return Tooltip(
                              message: DateFormat.yMMMMEEEEd().format(date),
                              child: InkWell(
                                borderRadius: BorderRadius.circular(20),
                                onTap: onDay == null ? null : () => onDay!(date),
                                child: Column(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    Text(
                                      DateFormat('EEEEE').format(date),
                                      style: TextStyle(
                                        fontSize: 11.5,
                                        fontWeight: FontWeight.w600,
                                        color: active
                                            ? MedPalette.primaryText(c)
                                            : MedPalette.secondaryText(c),
                                      ),
                                    ),
                                    const SizedBox(height: 8),
                                    SizedBox(
                                      width: 36,
                                      height: 36,
                                      child: active
                                          ? Container(
                                              decoration: BoxDecoration(
                                                color: dark
                                                    ? MedPalette.mint
                                                    : MedPalette.deepTeal,
                                                shape: BoxShape.circle,
                                              ),
                                              child: Column(
                                                mainAxisAlignment:
                                                    MainAxisAlignment.center,
                                                children: [
                                                  Text(
                                                    '${date.day}',
                                                    style: TextStyle(
                                                      color: dark
                                                          ? MedPalette.deepTeal
                                                          : Colors.white,
                                                      fontSize: 12.5,
                                                      fontWeight:
                                                          FontWeight.w700,
                                                      height: 1.0,
                                                    ),
                                                  ),
                                                  const SizedBox(height: 2),
                                                  Row(
                                                    mainAxisSize:
                                                        MainAxisSize.min,
                                                    children: [
                                                      Container(
                                                        width: 3,
                                                        height: 3,
                                                        decoration: BoxDecoration(
                                                          color: dark
                                                              ? MedPalette
                                                                  .deepTeal
                                                              : Colors.white,
                                                          shape:
                                                              BoxShape.circle,
                                                        ),
                                                      ),
                                                      const SizedBox(width: 2),
                                                      Container(
                                                        width: 3,
                                                        height: 3,
                                                        decoration: BoxDecoration(
                                                          color: dark
                                                              ? MedPalette
                                                                  .deepTeal
                                                              : Colors.white,
                                                          shape:
                                                              BoxShape.circle,
                                                        ),
                                                      ),
                                                    ],
                                                  ),
                                                ],
                                              ),
                                            )
                                          : isPast
                                              ? CustomPaint(
                                                  painter: DiagonalHatchPainter(
                                                    lineColor: dark
                                                        ? const Color(0xff2c5056)
                                                        : const Color(0xffe1e8ea),
                                                    fillColor: dark
                                                        ? const Color(0xff18353a)
                                                        : const Color(0xfff5f8f9),
                                                  ),
                                                  child: Center(
                                                    child: Text(
                                                      '${date.day}',
                                                      style: TextStyle(
                                                        fontSize: 12.5,
                                                        fontWeight:
                                                            FontWeight.w600,
                                                        color: MedPalette
                                                            .secondaryText(c),
                                                      ),
                                                    ),
                                                  ),
                                                )
                                              : Container(
                                                  decoration: BoxDecoration(
                                                    color: MedPalette.tileBg(c),
                                                    shape: BoxShape.circle,
                                                  ),
                                                  child: Center(
                                                    child: Text(
                                                      '${date.day}',
                                                      style: TextStyle(
                                                        fontSize: 12.5,
                                                        fontWeight:
                                                            FontWeight.w600,
                                                        color: MedPalette
                                                            .primaryText(c),
                                                      ),
                                                    ),
                                                  ),
                                                ),
                                    ),
                                  ],
                                ),
                              ),
                            );
                          },
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 16),
                // Featured dark teal medication card
                FeaturedDoseCard(
                  dose: featured,
                  medicine: featured == null
                      ? null
                      : meds[featured.data['medicine_id']],
                  dayDoses: todayDoses,
                  selectedDate: s.today,
                  isToday: true,
                  telugu: te,
                  onTaken: featured == null
                      ? null
                      : () => _markTaken(c, s, featured),
                  onSkip: featured == null
                      ? null
                      : () => _skipDose(c, s, featured),
                  onSnooze: featured == null
                      ? null
                      : () => _snoozeDose(s, featured),
                  onAdd: () => medicine(c),
                ),
              ],
            ),
          ),
          const SizedBox(height: 22),
          // Dose Schedule heading + compact + Add medicine pill
          Row(
            children: [
              Text(
                te ? 'మోతాదు పట్టిక' : 'Dose Schedule',
                style: TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w700,
                  color: MedPalette.primaryText(c),
                ),
              ),
              const Spacer(),
              FilledButton.icon(
                style: FilledButton.styleFrom(
                  backgroundColor: MedPalette.deepTeal,
                  foregroundColor: Colors.white,
                  minimumSize: const Size(0, 38),
                  padding: const EdgeInsets.symmetric(horizontal: 14),
                  shape: const StadiumBorder(),
                ),
                onPressed: () => medicine(c),
                icon: const Icon(Icons.add_rounded, size: 18),
                label: Text(
                  te ? 'మందు చేర్చు' : 'Add medicine',
                  style: const TextStyle(fontSize: 13),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          if (todayDoses.isEmpty && !s.busy)
            Container(
              padding: const EdgeInsets.all(24),
              decoration: BoxDecoration(
                color: MedPalette.cardBg(c),
                borderRadius: BorderRadius.circular(24),
                boxShadow: MedPalette.softShadow(c),
              ),
              child: Column(
                children: [
                  Icon(
                    Icons.event_available_outlined,
                    size: 40,
                    color: MedPalette.secondaryText(c),
                  ),
                  const SizedBox(height: 10),
                  Text(
                    te
                        ? 'ఈ రోజుకు మందుల షెడ్యూల్ లేదు.'
                        : 'No doses scheduled for today. Add a medicine to create a schedule.',
                    style: TextStyle(
                      color: MedPalette.secondaryText(c),
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                ],
              ),
            )
          else
            PagedColumn(
              key: ValueKey(day(s.today)),
              count: todayDoses.length,
              itemBuilder: (context, i) => DoseScheduleCard(
                dose: todayDoses[i],
                medicine: meds[todayDoses[i].data['medicine_id']] ?? const {},
                index: i,
                showActions: true,
                telugu: te,
                onTaken: () => _markTaken(c, s, todayDoses[i]),
                onSkip: () => _skipDose(c, s, todayDoses[i]),
                onSnooze: () => _snoozeDose(s, todayDoses[i]),
              ),
            ),
          for (final m in s.meds.where(low))
            Container(
              margin: const EdgeInsets.only(bottom: 10),
              decoration: BoxDecoration(
                color: const Color(0xfffff2ef),
                borderRadius: BorderRadius.circular(22),
                border: Border.all(color: const Color(0xffffd1c7)),
              ),
              child: ListTile(
                leading: const CircleAvatar(
                  backgroundColor: Color(0xffffdad3),
                  child: Icon(
                    Icons.warning_amber_rounded,
                    color: MedPalette.coral,
                  ),
                ),
                title: Text(
                  m['name'].toString(),
                  style: const TextStyle(
                    fontWeight: FontWeight.w700,
                    color: MedPalette.ink,
                  ),
                ),
                subtitle: Text(
                  "Refill due · ${m['remaining']} left",
                  style: const TextStyle(color: Color(0xff7e382b)),
                ),
              ),
            ),
          if (s.doses.any(
            (d) =>
                d.open &&
                d.due.isAfter(DateTime.now()) &&
                day(d.due) != day(s.today),
          )) ...[
            const SizedBox(height: 12),
            Text(
              te ? 'త్వరలో రాబోయేవి' : 'Coming up',
              style: TextStyle(
                fontSize: 17,
                fontWeight: FontWeight.w700,
                color: MedPalette.primaryText(c),
              ),
            ),
            const SizedBox(height: 8),
            Container(
              decoration: BoxDecoration(
                color: MedPalette.cardBg(c),
                borderRadius: BorderRadius.circular(24),
                boxShadow: MedPalette.softShadow(c),
              ),
              child: Column(
                children: [
                  for (final d in s.doses
                      .where(
                        (d) =>
                            d.open &&
                            d.due.isAfter(DateTime.now()) &&
                            day(d.due) != day(s.today),
                      )
                      .take(3))
                    ListTile(
                      leading: CircleAvatar(
                        backgroundColor: MedPalette.tileBg(c),
                        child: const Icon(
                          Icons.alarm_rounded,
                          size: 20,
                          color: MedPalette.primaryTeal,
                        ),
                      ),
                      title: Text(
                        d.label,
                        style: const TextStyle(fontWeight: FontWeight.w600),
                      ),
                      subtitle: Text(
                        DateFormat('EEE d MMM · h:mm a').format(d.due),
                      ),
                    ),
                ],
              ),
            ),
          ],
          const SizedBox(height: 14),
          const Trends(false),
        ],
      );
    }

    // === CALENDAR / HISTORY / ALERTS VIEWS ===
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (past && onToggleHistory != null)
          Padding(
            padding: const EdgeInsets.only(bottom: 14),
            child: Row(
              children: [
                Text(
                  calendar
                      ? (te ? 'క్యాలెండర్' : 'Calendar')
                      : (te ? 'మోతాదు చరిత్ర' : 'Dose History'),
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 25,
                    fontWeight: FontWeight.w600,
                    letterSpacing: -0.4,
                  ),
                ),
                const Spacer(),
                Material(
                  color: Colors.white.withValues(alpha: 0.16),
                  shape: const StadiumBorder(),
                  child: InkWell(
                    customBorder: const StadiumBorder(),
                    onTap: onToggleHistory,
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 14,
                        vertical: 8,
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(
                            calendar
                                ? Icons.history_rounded
                                : Icons.calendar_month_rounded,
                            color: Colors.white,
                            size: 18,
                          ),
                          const SizedBox(width: 6),
                          Text(
                            calendar
                                ? (te ? 'చరిత్ర' : 'History')
                                : (te ? 'క్యాలెండర్' : 'Calendar'),
                            style: const TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.w600,
                              fontSize: 13,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        if (calendar)
          Container(
            margin: const EdgeInsets.only(bottom: 12),
            padding: const EdgeInsets.all(8),
            decoration: BoxDecoration(
              color: MedPalette.cardBg(c),
              borderRadius: BorderRadius.circular(28),
              boxShadow: MedPalette.softShadow(c),
            ),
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
          Container(
            margin: const EdgeInsets.only(bottom: 10),
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
            decoration: BoxDecoration(
              color: MedPalette.cardBg(c),
              borderRadius: BorderRadius.circular(22),
              boxShadow: MedPalette.softShadow(c),
            ),
            child: DropdownButtonHideUnderline(
              child: DropdownButton<String>(
                isExpanded: true,
                value: meds.containsKey(s.filter) ? s.filter : null,
                hint: const Text('All medicines'),
                items: [
                  const DropdownMenuItem(
                    value: '',
                    child: Text('All medicines'),
                  ),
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
            ),
          ),
        if (past && !calendar)
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                for (final p in ['daily', 'weekly', 'monthly'])
                  ChoiceChip(
                    shape: const StadiumBorder(),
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
                  shape: const StadiumBorder(),
                  avatar: const Icon(Icons.date_range, size: 17),
                  label: Text(
                    s.selected == null ? 'Calendar' : day(s.selected!),
                  ),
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
          ),
        if (past)
          Container(
            padding: const EdgeInsets.all(20),
            margin: const EdgeInsets.only(bottom: 14),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(26),
              gradient: MedPalette.cardGradient,
              boxShadow: MedPalette.softShadow(c),
            ),
            child: DefaultTextStyle(
              style: const TextStyle(color: Colors.white, fontSize: 15),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Dose summary',
                    style: TextStyle(fontWeight: FontWeight.w700, fontSize: 20),
                  ),
                  const SizedBox(height: 12),
                  Wrap(
                    spacing: 16,
                    runSpacing: 8,
                    children: [
                      for (final e in counts.entries)
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(
                              {
                                'taken': Icons.check_circle_outline_rounded,
                                'skipped': Icons.skip_next_rounded,
                                'missed': Icons.schedule_rounded,
                              }[e.key],
                              color: MedPalette.mint,
                              size: 19,
                            ),
                            const SizedBox(width: 5),
                            Text('${e.value} ${e.key}'),
                          ],
                        ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        if (past && s.busy && rows.isEmpty)
          for (int i = 0; i < 2; i++)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: LinearProgressIndicator(
                  minHeight: 10,
                  color: Theme.of(c).colorScheme.primaryContainer,
                ),
              ),
            ),
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Text(
            past ? 'Dose history' : 'Upcoming reminders',
            style: TextStyle(
              fontSize: 18,
              fontWeight: FontWeight.w700,
              color: MedPalette.primaryText(c),
            ),
          ),
        ),
        if (rows.isEmpty && !s.busy)
          Container(
            padding: const EdgeInsets.all(24),
            decoration: BoxDecoration(
              color: MedPalette.cardBg(c),
              borderRadius: BorderRadius.circular(24),
              boxShadow: MedPalette.softShadow(c),
            ),
            child: const Column(
              children: [
                Icon(Icons.event_available_outlined, size: 42),
                SizedBox(height: 10),
                Text('No doses scheduled for this period. Change the date or add a medicine schedule.'),
              ],
            ),
          ),
        PagedColumn(
          key: ValueKey('$past:$alerts:$calendar:${s.period}:${s.selected}:${s.filter}'),
          count: rows.length,
          itemBuilder: (context, i) => DoseScheduleCard(
            dose: rows[i],
            medicine: meds[rows[i].data['medicine_id']] ?? const {},
            index: i,
            showActions: !past,
            telugu: te,
            onTaken: () => _markTaken(c, s, rows[i]),
            onSkip: () => _skipDose(c, s, rows[i]),
            onSnooze: () => _snoozeDose(s, rows[i]),
          ),
        ),
        if (!calendar && !alerts) ...[
          const SizedBox(height: 8),
          Trends(past),
        ],
      ],
    );
  }
}

class _TinyCircleBtn extends StatelessWidget {
  final IconData icon;
  final String tooltip;
  final VoidCallback? onTap;
  const _TinyCircleBtn({
    required this.icon,
    required this.tooltip,
    this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Tooltip(
      message: tooltip,
      child: Material(
        color: MedPalette.tileBg(context),
        shape: const CircleBorder(),
        child: InkWell(
          customBorder: const CircleBorder(),
          onTap: onTap,
          child: SizedBox(
            width: 34,
            height: 34,
            child: Icon(
              icon,
              size: 18,
              color: MedPalette.primaryText(context),
            ),
          ),
        ),
      ),
    );
  }
}
