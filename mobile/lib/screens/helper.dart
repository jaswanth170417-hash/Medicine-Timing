import 'package:intl/intl.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/dose.dart';
import '../state/session.dart';
import '../widgets/design_system.dart';
import '../widgets/insights.dart';

class _HelperMessage {
  final bool fromUser;
  final String text;
  const _HelperMessage({required this.fromUser, required this.text});
}

/// Smart on-device Medication Helper powered by the signed-in user's real schedule.
/// Styled to match the AI Helper screen in the reference design.
class AiHelper extends StatefulWidget {
  final VoidCallback onBack;
  const AiHelper({super.key, required this.onBack});

  @override
  State<AiHelper> createState() => _AiHelperState();
}

class _AiHelperState extends State<AiHelper> {
  final _input = TextEditingController();
  final _scroll = ScrollController();
  final List<_HelperMessage> _messages = [];
  String? _selectedCategory;
  bool _thinking = false;
  bool _onlineAnswers = false;

  static const _categories = [
    ('Painkillers', '🧠'),
    ('Antibiotics', '💊'),
    ('Cardio', '🫀'),
    ('Vitamins', '🌿'),
    ('Diabetes', '💧'),
  ];

  @override
  void dispose() {
    _input.dispose();
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _ask(
    String rawQuery, {
    String? category,
    bool typed = false,
  }) async {
    final query = rawQuery.trim();
    if (query.isEmpty || _thinking) return;
    final s = context.read<Session>();
    FocusScope.of(context).unfocus();
    setState(() {
      if (category != null) _selectedCategory = category;
      _messages.add(_HelperMessage(fromUser: true, text: query));
      _thinking = true;
      _input.clear();
    });
    String reply;
    try {
      reply = _buildRealReply(s, query, category: category);
    } catch (_) {
      reply = s.telugu
          ? 'షెడ్యూల్ చదవలేకపోయాము. మళ్లీ ప్రయత్నించండి.'
          : 'Unable to read the saved schedule. Refresh and try again.';
    }
    if (typed && _onlineAnswers && s.signed && mounted) {
      try {
        final result = await s.api.call(
          'helper/',
          method: 'POST',
          body: {'question': query, 'language': s.telugu ? 'te' : 'en'},
        );
        reply = result['answer'] as String;
      } catch (_) {
        reply = s.telugu
            ? 'ఆన్‌లైన్ సహాయం అందుబాటులో లేదు.\n\n$reply'
            : 'Online helper is unavailable. Here is the local answer.\n\n$reply';
      }
    }
    if (!mounted) return;
    setState(() {
      _messages.add(_HelperMessage(fromUser: false, text: reply));
      _thinking = false;
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scroll.hasClients) {
        _scroll.animateTo(
          _scroll.position.maxScrollExtent,
          duration: const Duration(milliseconds: 260),
          curve: Curves.easeOut,
        );
      }
    });
  }

  String _buildRealReply(Session s, String query, {String? category}) {
    final q = query.toLowerCase();
    final te = s.telugu;
    if (RegExp(r'\b(fever|chills|cough|rash|headache)\b|జ్వరం|దగ్గు')
        .hasMatch(q)) {
      return te
          ? 'లక్షణాల గురించి వైద్య నిపుణుడిని సంప్రదించండి.'
          : 'For symptoms such as fever, contact a healthcare professional. I can help with using Medicine-Timing.';
    }

    final now = DateTime.now();
    final medsById = {for (final m in s.meds) m['id']: m};

    final todayDoses = s.doses.where((d) => day(d.due) == day(s.today)).toList()
      ..sort((a, b) => a.due.compareTo(b.due));
    final openToday = todayDoses.where((d) => d.open).toList();
    final nextOpen = s.doses.where((d) => d.open && d.due.isAfter(now)).toList()
      ..sort((a, b) => a.due.compareTo(b.due));
    final lowMeds = s.meds.where(low).toList();

    // Category filter query
    if (category != null) {
      final keyword = category.toLowerCase();
      final matches = s.meds.where((m) {
        final hay =
            '${m['name']} ${m['category']} ${m['instructions']} ${m['doctor']}'
                .toLowerCase();
        return hay.contains(keyword) ||
            (keyword == 'cardio' &&
                (hay.contains('heart') ||
                    hay.contains('bp') ||
                    hay.contains('amlodipine'))) ||
            (keyword == 'painkillers' &&
                (hay.contains('pain') ||
                    hay.contains('paracetamol') ||
                    hay.contains('ibuprofen'))) ||
            (keyword == 'antibiotics' &&
                (hay.contains('antibiotic') || hay.contains('amoxicillin'))) ||
            (keyword == 'vitamins' &&
                (hay.contains('vitamin') || hay.contains('calcium')));
      }).toList();
      if (matches.isEmpty) {
        return te
            ? 'మీ సేవ్ చేసిన మందుల్లో "$category" కు సంబంధించినవి లేవు. ప్రస్తుతం ${s.meds.length} మందులు నమోదై ఉన్నాయి.\n\nగమనిక: ఇది మీ షెడ్యూల్ సహాయకుడు మాత్రమే, వైద్య సలహా కాదు.'
            : 'No saved medicines matched "$category". You currently have ${s.meds.length} saved medicines.\n\nNote: I organize your saved schedule and cannot replace medical advice.';
      }
      final lines = matches
          .map((m) {
            final times = (m['schedules'] as List? ?? [])
                .map(
                  (t) =>
                      (t['time'] ?? '').toString().split(':').take(2).join(':'),
                )
                .join(', ');
            return '• ${m['name']} (${m['dosage']}) — ${food(m)}${times.isNotEmpty ? ' · $times' : ''} · ${m['remaining']} left';
          })
          .join('\n');
      return '$category in your schedule:\n$lines\n\nAlways follow your doctor\'s prescribed instructions.';
    }

    // Check if user asks about a specific saved medicine
    for (final m in s.meds) {
      final name = (m['name'] ?? '').toString();
      if (name.length >= 3 && q.contains(name.toLowerCase())) {
        final times = (m['schedules'] as List? ?? [])
            .map(
              (t) => (t['time'] ?? '').toString().split(':').take(2).join(':'),
            )
            .join(', ');
        final next = nextDose(s, m);
        return '$name\n'
            '• Dose: ${m['dosage']}\n'
            '• Frequency: ${m['frequency']}\n'
            '• Meal: ${food(m)}\n'
            '• Times: ${times.isEmpty ? 'Not set' : times}\n'
            '• Stock: ${m['remaining']} left (refill alert at ${m['threshold']})\n'
            '• Next dose: $next\n'
            '${(m['instructions'] ?? '').toString().trim().isNotEmpty ? '• Notes: ${m['instructions']}' : ''}';
      }
    }

    if (q.contains('summary') || q.contains('today') || q.contains('సారాంశం')) {
      final taken = todayDoses.where((d) => d.data['status'] == 'taken').length;
      final skipped = todayDoses
          .where((d) => d.data['status'] == 'skipped')
          .length;
      final missed = todayDoses
          .where((d) => d.data['status'] == 'missed')
          .length;
      final weekCounts = Map<String, int>.from(s.week['counts'] ?? {});
      final wTaken = weekCounts['taken'] ?? 0;
      final wTotal =
          wTaken + (weekCounts['missed'] ?? 0) + (weekCounts['skipped'] ?? 0);
      final wPct = wTotal == 0 ? '—' : '${((wTaken / wTotal) * 100).round()}%';
      return 'Today\'s Summary (${DateFormat('EEE, d MMM').format(s.today)}):\n'
          '• Scheduled doses: ${todayDoses.length}\n'
          '• Taken: $taken · Left: ${openToday.length}\n'
          '• Skipped: $skipped · Missed: $missed\n'
          '• 7-day adherence: $wPct\n'
          '• Low stock alerts: ${lowMeds.length}\n'
          '• Device reminders: ${s.enabled ? 'On' : 'Off (enable in Settings)'}';
    }

    if (q.contains('stock') || q.contains('refill') || q.contains('నిల్వ')) {
      if (lowMeds.isEmpty) {
        return 'All ${s.meds.length} medicines are above their low-stock threshold right now.';
      }
      final list = lowMeds
          .map(
            (m) =>
                '• ${m['name']}: ${m['remaining']} left (threshold ${m['threshold']})',
          )
          .join('\n');
      return 'Refill needed for ${lowMeds.length} medicine(s):\n$list';
    }

    if (q.contains('next') || q.contains('due') || q.contains('తర్వాత')) {
      if (nextOpen.isEmpty) {
        return 'You have no upcoming scheduled doses in the next 14 days.';
      }
      final first = nextOpen.first;
      final med = medsById[first.data['medicine_id']] ?? const {};
      return 'Your next dose is:\n'
          '• ${first.data['medicine__name']} (${first.data['dosage']})\n'
          '• When: ${DateFormat('EEE, d MMM · h:mm a').format(first.due)}\n'
          '• Meal: ${food(med)}';
    }

    if (q.contains('miss') || q.contains('skip')) {
      final missed = todayDoses
          .where((d) => d.data['status'] == 'missed')
          .toList();
      final skipped = todayDoses
          .where((d) => d.data['status'] == 'skipped')
          .toList();
      if (missed.isEmpty && skipped.isEmpty) {
        return 'Great job! No missed or skipped doses today.';
      }
      return 'Today\'s missed: ${missed.length}, skipped: ${skipped.length}.'
          '${missed.isNotEmpty ? '\nMissed: ${missed.map((d) => d.data['medicine__name']).join(', ')}' : ''}'
          '${skipped.isNotEmpty ? '\nSkipped: ${skipped.map((d) => d.data['medicine__name']).join(', ')}' : ''}';
    }

    if (q.contains('alarm') || q.contains('reminder') || q.contains('notify')) {
      return 'Open Medicines, choose Add medicine, and set the times from your prescribed schedule. Then open Settings and turn on Device reminders.\n\n'
          'Device reminders are currently ${s.enabled ? 'ENABLED' : 'OFF'}.\n'
          '• Exact alarm permission: ${s.alerts.exact ? 'Granted' : 'Check Android Settings → Alarms & reminders'}\n'
          '• Open the app after making schedule changes on the website so your phone syncs new alarms.\n'
          '• Use "Test reminder in 1 minute" inside Settings to verify delivery on your locked phone.';
    }

    if (q.contains('fit') || q.contains('interact') || q.contains('safe')) {
      return 'I cannot check drug interactions or give medical advice. '
          'Please ask your doctor or pharmacist before combining or changing medicines.\n\n'
          'You currently have ${s.meds.where((m) => m['archived'] == false).length} active medicines saved. '
          'Tap "Generate summary" to review them all together for your appointment.';
    }

    return 'You have ${s.meds.length} saved medicines and ${openToday.length} remaining dose(s) today.\n\n'
        'Try asking:\n'
        '• "Generate summary"\n'
        '• "Next dose due"\n'
        '• "Check low stock"\n'
        '• "Missed doses"\n'
        '• Or tap a medicine name with the attach icon below.';
  }

  void _pickMedicineToAsk(Session s) {
    if (s.meds.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Add a medicine first to ask about it.')),
      );
      return;
    }
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: MedPalette.cardBg(context),
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(28)),
      ),
      builder: (ctx) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Padding(
              padding: EdgeInsets.fromLTRB(20, 20, 20, 8),
              child: Text(
                'Ask about a medicine',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
              ),
            ),
            Flexible(
              child: ListView(
                shrinkWrap: true,
                children: [
                  for (final m in s.meds)
                    ListTile(
                      leading: const Icon(Icons.medication_outlined),
                      title: Text(m['name'].toString()),
                      subtitle: Text('${m['dosage']} · ${food(m)}'),
                      onTap: () {
                        Navigator.pop(ctx);
                        _ask('Tell me about ${m['name']}');
                      },
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final s = context.watch<Session>();
    final te = s.telugu;
    final dark = MedPalette.isDark(context);
    final assistantBubble = dark ? const Color(0xff244139) : MedPalette.mint;
    final compact = MediaQuery.sizeOf(context).width < 420;
    final composerSurface = dark ? MedPalette.darkTile : MedPalette.lightBg;

    return TealBackdrop(
      gradientHeight: 330,
      child: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: OutlinedButton.icon(
                icon: const Icon(Icons.menu_book_outlined, color: Colors.white),
                label: Text(
                  te ? 'వైద్య సమాచారం' : 'Research trusted medical sources',
                  style: const TextStyle(color: Colors.white),
                ),
                onPressed: () => showModalBottomSheet<void>(
                  context: context,
                  builder: (ctx) => SafeArea(
                    child: ListView(
                      shrinkWrap: true,
                      children: [
                        const ListTile(
                          title: Text('Medical research sources'),
                          subtitle: Text(
                            'Educational information only. Ask a clinician before changing medicines.',
                          ),
                        ),
                        for (final source in [
                          (
                            'MedlinePlus',
                            'https://medlineplus.gov/druginformation.html',
                          ),
                          ('NHS Medicines', 'https://www.nhs.uk/medicines/'),
                          ('PubMed', 'https://pubmed.ncbi.nlm.nih.gov/'),
                        ])
                          ListTile(
                            title: Text(source.$1),
                            trailing: const Icon(Icons.open_in_new),
                            onTap: () async {
                              try {
                                if (await launchUrl(
                                  Uri.parse(source.$2),
                                  mode: LaunchMode.inAppBrowserView,
                                )) {
                                  return;
                                }
                              } catch (_) {}
                              if (ctx.mounted) {
                                ScaffoldMessenger.of(ctx).showSnackBar(
                                  const SnackBar(
                                    content: Text(
                                      'Unable to open source. Try again.',
                                    ),
                                  ),
                                );
                              }
                            },
                          ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
            // Top bar: Back arrow, "AI helper", overflow menu
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 0),
              child: Row(
                children: [
                  CircleHeaderButton(
                    icon: Icons.arrow_back_rounded,
                    tooltip: te ? 'హోమ్‌కు తిరిగి వెళ్ళండి' : 'Back to Home',
                    onPressed: widget.onBack,
                  ),
                  Expanded(
                    child: Text(
                      te ? 'మందుల సహాయకుడు' : 'Schedule helper',
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 18,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                  PopupMenuButton<String>(
                    tooltip: te ? 'మరిన్ని ఎంపికలు' : 'More options',
                    onSelected: (v) async {
                      if (v == 'clear') {
                        setState(() {
                          _messages.clear();
                          _selectedCategory = null;
                        });
                      } else if (v == 'lang') {
                        await s.changeLanguage(!s.telugu);
                      } else if (v == 'info') {
                        showDialog<void>(
                          context: context,
                          builder: (ctx) => AlertDialog(
                            title: Text(
                              te
                                  ? 'మందుల సహాయకుడి గురించి'
                                  : 'About Medication Helper',
                            ),
                            content: Text(
                              te
                                  ? 'ఈ సహాయకుడు మీరు నమోదు చేసిన మందులు, మోతాదులు, రిమైండర్‌లు మరియు నిల్వ వివరాలను చూపుతుంది. వైద్య సలహా కోసం మీ వైద్యుడిని సంప్రదించండి.'
                                  : 'This assistant summarizes the medicines, doses, reminders, and stock saved in your Medicine Timing account. It does not provide medical advice or replace your doctor.',
                            ),
                            actions: [
                              TextButton(
                                onPressed: () => Navigator.pop(ctx),
                                child: const Text('OK'),
                              ),
                            ],
                          ),
                        );
                      }
                    },
                    itemBuilder: (_) => [
                      PopupMenuItem(
                        value: 'clear',
                        child: Text(
                          te ? 'సంభాషణను తొలగించండి' : 'Clear conversation',
                        ),
                      ),
                      PopupMenuItem(
                        value: 'lang',
                        child: Text(
                          te ? 'Switch to English' : 'తెలుగుకు మార్చు',
                        ),
                      ),
                      PopupMenuItem(
                        value: 'info',
                        child: Text(te ? 'భద్రతా సూచన' : 'Safety note'),
                      ),
                    ],
                    child: Container(
                      width: 48,
                      height: 48,
                      decoration: BoxDecoration(
                        color: dark ? MedPalette.darkCard : Colors.white,
                        shape: BoxShape.circle,
                        boxShadow: const [
                          BoxShadow(
                            color: Color(0x220f3137),
                            blurRadius: 10,
                            offset: Offset(0, 4),
                          ),
                        ],
                      ),
                      child: Icon(
                        Icons.more_vert_rounded,
                        color: dark ? Colors.white : MedPalette.deepTeal,
                        size: 21,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            // Headline
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 22, 20, 16),
              child: Text(
                te
                    ? 'మీ మందుల మోతాదుకు\nస్మార్ట్ సహాయకుడు'
                    : 'Your smart assistant for\nmedicine dose',
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 25,
                  fontWeight: FontWeight.w500,
                  height: 1.24,
                  letterSpacing: -0.4,
                ),
              ),
            ),
            // Horizontal category chips matching photo
            SizedBox(
              height: 44,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.symmetric(horizontal: 20),
                itemCount: _categories.length,
                separatorBuilder: (_, _) => const SizedBox(width: 10),
                itemBuilder: (context, i) {
                  final (label, emoji) = _categories[i];
                  final selected = _selectedCategory == label;
                  return Material(
                    color: selected
                        ? MedPalette.deepTeal
                        : (dark
                              ? MedPalette.darkCard.withValues(alpha: 0.92)
                              : Colors.white.withValues(alpha: 0.88)),
                    shape: const StadiumBorder(),
                    child: InkWell(
                      customBorder: const StadiumBorder(),
                      onTap: () => _ask(label, category: label),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 14),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(emoji, style: const TextStyle(fontSize: 15)),
                            const SizedBox(width: 7),
                            Text(
                              label,
                              style: TextStyle(
                                color: selected
                                    ? Colors.white
                                    : MedPalette.primaryText(context),
                                fontWeight: FontWeight.w600,
                                fontSize: 13.5,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  );
                },
              ),
            ),
            const SizedBox(height: 18),
            // Main elevated white assistant card
            Expanded(
              child: Container(
                margin: EdgeInsets.fromLTRB(20, 0, 20, compact ? 16 : 86),
                padding: EdgeInsets.all(compact ? 12 : 18),
                decoration: BoxDecoration(
                  color: MedPalette.cardBg(context),
                  borderRadius: BorderRadius.circular(30),
                  boxShadow: MedPalette.softShadow(context),
                ),
                child: Column(
                  children: [
                    // Top-right circular reset/summary button
                    if (!compact)
                      Align(
                        alignment: Alignment.centerRight,
                        child: Tooltip(
                          message: _messages.isEmpty
                              ? 'Quick reminder status'
                              : 'Reset chat',
                          child: Material(
                            color: MedPalette.tileBg(context),
                            shape: const CircleBorder(),
                            child: InkWell(
                              customBorder: const CircleBorder(),
                              onTap: _messages.isEmpty
                                  ? () => _ask('How do reminders work?')
                                  : () => setState(() {
                                      _messages.clear();
                                      _selectedCategory = null;
                                    }),
                              child: SizedBox(
                                width: 40,
                                height: 40,
                                child: Icon(
                                  _messages.isEmpty
                                      ? Icons.notifications_active_outlined
                                      : Icons.refresh_rounded,
                                  size: 20,
                                  color: MedPalette.primaryText(context),
                                ),
                              ),
                            ),
                          ),
                        ),
                      ),
                    // Center glowing orb + greeting OR live messages
                    Expanded(
                      child: _messages.isEmpty
                          ? SingleChildScrollView(
                              child: Column(
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: [
                                  const SizedBox(height: 4),
                                  GlowingMintOrb(
                                    size: 132,
                                    thinking: _thinking,
                                  ),
                                  const SizedBox(height: 18),
                                  Padding(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 10,
                                    ),
                                    child: Text.rich(
                                      TextSpan(
                                        children: [
                                          TextSpan(
                                            text: te
                                                ? 'నమస్కారం! నేను మీ మందుల సహాయకుడిని\n'
                                                : 'Hi! I\'m your medication helper\nready ',
                                            style: TextStyle(
                                              color: MedPalette.primaryText(
                                                context,
                                              ),
                                              fontWeight: FontWeight.w600,
                                            ),
                                          ),
                                          TextSpan(
                                            text: te
                                                ? 'మీ షెడ్యూల్‌తో సహాయం చేస్తాను.'
                                                : 'to keep you on track.',
                                            style: TextStyle(
                                              color: MedPalette.secondaryText(
                                                context,
                                              ),
                                              fontWeight: FontWeight.w400,
                                            ),
                                          ),
                                        ],
                                      ),
                                      textAlign: TextAlign.center,
                                      style: const TextStyle(
                                        fontSize: 19,
                                        height: 1.38,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            )
                          : ListView.builder(
                              controller: _scroll,
                              padding: const EdgeInsets.symmetric(vertical: 6),
                              itemCount: _messages.length + (_thinking ? 1 : 0),
                              itemBuilder: (context, i) {
                                if (i == _messages.length) {
                                  return const Padding(
                                    padding: EdgeInsets.symmetric(vertical: 8),
                                    child: Align(
                                      alignment: Alignment.centerLeft,
                                      child: GlowingMintOrb(
                                        size: 40,
                                        thinking: true,
                                      ),
                                    ),
                                  );
                                }
                                final msg = _messages[i];
                                return Align(
                                  alignment: msg.fromUser
                                      ? Alignment.centerRight
                                      : Alignment.centerLeft,
                                  child: Container(
                                    constraints: const BoxConstraints(
                                      maxWidth: 320,
                                    ),
                                    margin: const EdgeInsets.only(bottom: 10),
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 14,
                                      vertical: 11,
                                    ),
                                    decoration: BoxDecoration(
                                      color: msg.fromUser
                                          ? MedPalette.deepTeal
                                          : assistantBubble,
                                      borderRadius: BorderRadius.circular(18),
                                    ),
                                    child: Text(
                                      msg.text,
                                      style: TextStyle(
                                        color: msg.fromUser
                                            ? Colors.white
                                            : MedPalette.primaryText(context),
                                        fontSize: 14,
                                        height: 1.42,
                                      ),
                                    ),
                                  ),
                                );
                              },
                            ),
                    ),
                    const SizedBox(height: 10),
                    if (s.signed)
                      Material(
                        type: MaterialType.transparency,
                        child: SwitchListTile(
                          dense: true,
                          contentPadding: const EdgeInsets.symmetric(
                            horizontal: 4,
                          ),
                          title: Text(
                            te ? 'ఆన్‌లైన్ సమాధానాలు' : 'Online answers',
                          ),
                          subtitle: Text(
                            te ? 'వ్యక్తిగత లేదా ఆరోగ్య వివరాలు పంపవద్దు.' : 'Sends typed questions to OpenRouter. Leave out personal or health details.',
                          ),
                          value: _onlineAnswers,
                          activeTrackColor: MedPalette.deepTeal,
                          activeThumbColor: MedPalette.mint,
                          onChanged: _thinking
                              ? null
                              : (enabled) =>
                                    setState(() => _onlineAnswers = enabled),
                        ),
                      ),

                    Container(
                      padding: const EdgeInsets.fromLTRB(6, 5, 5, 5),
                      decoration: BoxDecoration(
                        color: composerSurface,
                        border: Border.all(
                          color: MedPalette.subtleBorder(context),
                        ),
                        borderRadius: BorderRadius.circular(30),
                      ),
                      child: Row(
                        children: [
                          IconButton(
                            tooltip: te
                                ? 'మందును ఎంచుకోండి'
                                : 'Pick a medicine',
                            onPressed: () => _pickMedicineToAsk(s),
                            icon: Icon(
                              Icons.attach_file_rounded,
                              color: MedPalette.secondaryText(context),
                              size: 20,
                            ),
                          ),
                          Expanded(
                            child: TextField(
                              controller: _input,
                              textInputAction: TextInputAction.send,
                              onSubmitted: (v) => _ask(v, typed: true),
                              decoration: InputDecoration(
                                hintText: te
                                    ? 'ఏదైనా అడగండి...'
                                    : 'Ask about schedules or reminders',
                                hintStyle: TextStyle(
                                  color: MedPalette.secondaryText(context),
                                  fontSize: 14.5,
                                ),
                                border: InputBorder.none,
                                focusedBorder: InputBorder.none,
                                enabledBorder: InputBorder.none,
                                filled: false,
                                isDense: true,
                                contentPadding: const EdgeInsets.symmetric(
                                  vertical: 10,
                                ),
                              ),
                            ),
                          ),
                          Material(
                            color: dark ? MedPalette.mint : MedPalette.deepTeal,
                            shape: const CircleBorder(),
                            child: InkWell(
                              customBorder: const CircleBorder(),
                              onTap: () => _ask(_input.text, typed: true),
                              child: SizedBox(
                                width: 42,
                                height: 42,
                                child: Icon(
                                  Icons.send_rounded,
                                  size: 18,
                                  color: dark
                                      ? MedPalette.deepTeal
                                      : Colors.white,
                                ),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 10),
                    // Quick suggestion pills matching photo
                    SizedBox(
                      height: 36,
                      child: ListView(
                        scrollDirection: Axis.horizontal,
                        children: [
                          for (final prompt in [
                            te ? 'సారాంశం చూపు' : 'Generate summary',
                            te ? 'తర్వాతి మోతాదు' : 'Next dose due',
                            te ? 'తక్కువ నిల్వ' : 'Check low stock',
                          ]) ...[
                            Padding(
                              padding: const EdgeInsets.only(right: 8),
                              child: ActionChip(
                                backgroundColor: MedPalette.tileBg(context),
                                side: BorderSide.none,
                                shape: const StadiumBorder(),
                                label: Text(
                                  prompt,
                                  style: TextStyle(
                                    color: MedPalette.primaryText(context),
                                    fontSize: 12.5,
                                    fontWeight: FontWeight.w500,
                                  ),
                                ),
                                onPressed: () => _ask(prompt),
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
