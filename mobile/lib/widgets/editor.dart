import 'package:country_picker/country_picker.dart' show CountryService;
import 'package:material_ui/material_ui.dart';
import 'package:image_picker/image_picker.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:provider/provider.dart';

import '../services/api.dart';
import '../state/session.dart';
import '../models/dose.dart';

const labels = {
  'remember': 'Remember me',
  'confirm_password': 'Confirm password',
  'old_password': 'Current password',
  'current_password': 'Current password',
  'new_password1': 'New password',
  'new_password2': 'Confirm new password',
  'full_name': 'Full name',
  'consent': 'I agree to the Privacy Policy and Terms',
  'private_alerts': 'Hide alert details',
  'email_alerts': 'Email alerts',
  'times': 'Reminder times',
  'threshold': 'Low stock at',
  'quantity': 'Initial units',
  'units': 'Units',
  'mobile': 'Mobile with country code',
  'start': 'Start date',
  'end': 'End date (optional)',
  'timezone': 'Time zone (e.g. Asia/Kolkata)',
  'category': 'Medicine type',
  'frequency': 'Frequency as prescribed',
  'instructions': 'Notes (optional)',
  'doctor': 'Doctor (optional)',
};
const choices = {
  'food': ['none', 'before', 'after', 'with'],
  'recurrence': ['daily', 'weekly', 'custom', 'once'],
  'theme': ['light', 'dark'],
};
Future<bool> edit(
  BuildContext context,
  String title,
  RowData fields,
  Future<void> Function(Session, RowData, String?) save, {
  bool photo = false,
}) async {
  final s = context.read<Session>();
  final values = Map<String, dynamic>.from(fields);
  String? path;
  int step = 0;
  bool stockDetails = title != 'Add medicine';
  String tr(String en, String te) => s.telugu ? te : en;
  final selectionRevision = <String, int>{};
  const groups = [
    ['name', 'category', 'dosage', 'frequency'],
    [
      'food',
      'start',
      'end',
      'recurrence',
      'weekdays',
      'interval_days',
      'times',
    ],
    ['quantity', 'threshold', 'doctor', 'instructions', 'paused', 'archived'],
  ];
  bool saving = false;
  final shown = <String>{};
  String error = '';
  final done = await Navigator.of(context).push<bool>(
    MaterialPageRoute(
      builder: (context) => StatefulBuilder(
        builder: (context, set) {
          Future<void> submit() async {
            if (photo && step < 2) {
              if (step == 1 &&
                  values['recurrence'] == 'weekly' &&
                  values['weekdays'].isEmpty) {
                set(() => error = 'Select at least one weekday.');
                return;
              }
              final interval =
                  int.tryParse(values['interval_days'].toString()) ?? 0;
              if (step == 1 &&
                  values['recurrence'] == 'custom' &&
                  (interval < 1 || interval > 365)) {
                set(() => error = 'Enter an interval of 1 to 365 days.');
                return;
              }
              if ((step == 0 ? groups.first : ['times']).any(
                (k) => values[k].toString().trim().isEmpty,
              )) {
                set(
                  () => error = step == 1
                      ? 'Add at least one reminder time.'
                      : 'Fill in the fields marked *.',
                );
                return;
              }
              if (step == 0 || stockDetails) {
              set(() {
                step++;
                error = '';
              });
              return;
              }
            }
            if (photo && values['threshold'].toString().trim().isEmpty) {
              set(() => error = 'Enter the low-stock threshold, or 0.');
              return;
            }
            if (values['consent'] == false) {
              set(() => error = 'Read and accept the terms to register.');
              return;
            }
            set(() {
              shown.clear();
              saving = true;
            });
            final ok = await s.run(() async {
              await save(s, values, path);
            });
            if (!context.mounted) return;
            if (ok) {
              Navigator.pop(context, true);
              if (photo ||
                  title == 'Mark taken' ||
                  title == 'Add stock' ||
                  title == 'Save profile') {
                ScaffoldMessenger.of(context).showSnackBar(
                  SnackBar(
                    content: Text(
                      photo
                          ? 'Medicine saved'
                          : title == 'Mark taken'
                          ? 'Dose recorded'
                          : title == 'Add stock'
                          ? 'Stock updated'
                          : 'Profile saved',
                    ),
                  ),
                );
              }
            } else {
              set(() {
                error = s.error;
                s.error = '';
                saving = false;
              });
            }
          }

          Widget field(String k) {
            final value = values[k];
            final label =
                (s.telugu ? const {'name':'మందు పేరు','category':'మందు రకం','dosage':'మోతాదు','frequency':'ఎన్ని సార్లు','times':'గుర్తు చేసే సమయాలు','start':'ప్రారంభ తేదీ','end':'చివరి తేదీ','food':'ఆహారం','recurrence':'పునరావృతం'}[k] : null) ?? labels[k] ??
                (k[0].toUpperCase() + k.substring(1).replaceAll('_', ' '));
            final requiredField =
                photo &&
                (groups.first.contains(k) ||
                    {'times', 'start', 'recurrence', 'threshold'}.contains(k) ||
                    k == 'interval_days' && values['recurrence'] == 'custom');
            final name = requiredField ? '$label *' : label;
            const icons = {
              'name': Icons.medication_outlined,
              'category': Icons.category_outlined,
              'dosage': Icons.science_outlined,
              'frequency': Icons.repeat_rounded,
              'threshold': Icons.inventory_2_outlined,
              'doctor': Icons.person_outline,
              'instructions': Icons.notes_rounded,
              'quantity': Icons.add_box_outlined,
            };
            if (k == 'times') {
              final times = value
                  .toString()
                  .split(',')
                  .map((v) => v.trim())
                  .where((v) => v.isNotEmpty)
                  .toList();
              void saveTimes() => set(() {
                times.sort();
                values[k] = times.join(', ');
                error = '';
              });
              final slots = List.generate(
                48,
                (i) => [
                  (i ~/ 2),
                  i % 2 * 30,
                ].map((v) => v.toString().padLeft(2, '0')).join(':'),
              );
              void addTime(String time, String? old) {
                if (times.contains(time) && time != old) {
                  set(() => error = 'That time is already on the schedule.');
                  return;
                }
                times.remove(old);
                times.add(time);
                saveTimes();
              }

              Future<void> choose([String? old]) async {
                final parts = old?.split(':');
                final picked = await showTimePicker(
                  context: context,
                  initialTime: parts == null
                      ? TimeOfDay.now()
                      : TimeOfDay(
                          hour: int.parse(parts.first),
                          minute: int.parse(parts.last),
                        ),
                );
                if (picked == null || !context.mounted) return;
                final time = [
                  picked.hour,
                  picked.minute,
                ].map((v) => v.toString().padLeft(2, '0')).join(':');
                addTime(time, old);
              }

              return Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(name, style: Theme.of(context).textTheme.titleMedium),
                  Text(s.profile['timezone'] ?? 'Local time'),
                  for (final t in times)
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      leading: const Icon(Icons.schedule_rounded),
                      title: Text(t),
                      onTap: () => choose(t),
                      trailing: IconButton(
                        tooltip: 'Remove $t',
                        onPressed: () {
                          times.remove(t);
                          saveTimes();
                        },
                        icon: const Icon(Icons.remove_circle_outline),
                      ),
                    ),
                  if (times.length < 24)
                    Row(
                      children: [
                        Expanded(
                          child: OutlinedButton.icon(
                            onPressed: () => choose(),
                            icon: const Icon(Icons.more_time_rounded),
                            label: const Text('Add time'),
                          ),
                        ),
                        PopupMenuButton<String>(
                          tooltip: 'Choose a half-hour time',
                          icon: const Icon(Icons.expand_more_rounded),
                          onSelected: (v) => addTime(v, null),
                          itemBuilder: (_) => [
                            for (int i = 0; i < 48; i++)
                              PopupMenuItem(
                                value: slots[i],
                                child: Text(slots[i]),
                              ),
                          ],
                        ),
                      ],
                    ),
                ],
              );
            }
            if (photo && (k == 'category' || k == 'frequency')) {
              final options = k == 'category'
                  ? [
                      'Tablet',
                      'Capsule',
                      'Liquid',
                      'Injection',
                      'Drops',
                      'Inhaler',
                      'Cream',
                    ]
                  : [
                      'Once daily',
                      'Twice daily',
                      'Three times daily',
                      'Weekly',
                    ];
              return TextFormField(
                key: ValueKey('$k-${selectionRevision[k]}'),
                initialValue: value,
                decoration: InputDecoration(
                  labelText: name,
                  prefixIcon: Icon(icons[k]),
                  suffixIcon: PopupMenuButton<String>(
                    tooltip: 'Choose $label',
                    icon: const Icon(Icons.expand_more),
                    itemBuilder: (_) => [
                      for (final v in options)
                        PopupMenuItem(value: v, child: Text(v)),
                    ],
                    onSelected: (v) => set(() {
                      values[k] = v;
                      selectionRevision[k] = (selectionRevision[k] ?? 0) + 1;
                    }),
                  ),
                ),
                onChanged: (v) => values[k] = v.trim(),
              );
            }
            if (value is bool) {
              return SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(name),
                value: value,
                onChanged: (v) => set(() => values[k] = v),
              );
            }
            if (k == 'weekdays') {
              return Wrap(
                spacing: 6,
                children: [
                  for (int i = 0; i < 7; i++)
                    FilterChip(
                      label: Text(
                        ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][i],
                      ),
                      selected: value.contains(i),
                      onSelected: (v) => set(
                        () => values[k] = v
                            ? [...value, i]
                            : ([...value]..remove(i)),
                      ),
                    ),
                ],
              );
            }
            if (choices.containsKey(k)) {
              return DropdownButtonFormField<String>(
                isExpanded: true,
                initialValue: value,
                decoration: InputDecoration(labelText: name),
                items: [
                  for (final item in choices[k]!)
                    DropdownMenuItem(
                      value: item,
                      child: Text(
                        {
                              'none': 'No instruction',
                              'before': 'Before food',
                              'after': 'After food',
                              'with': 'With food',
                              'weekly': 'Selected weekdays',
                              'custom': 'Every N days',
                            }[item] ??
                            item,
                      ),
                    ),
                ],
                onChanged: (v) => set(() => values[k] = v),
              );
            }
            if (k == 'start' || k == 'end') {
              return ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.event),
                title: Text(name),
                subtitle: Text(value == '' ? 'Choose date' : value),
                trailing: k == 'end'
                    ? IconButton(
                        icon: const Icon(Icons.clear),
                        onPressed: () => set(() => values[k] = ''),
                      )
                    : null,
                onTap: () async {
                  final date = await showDatePicker(
                    context: context,
                    initialDate: DateTime.tryParse(value) ?? s.today,
                    firstDate: DateTime(1900),
                    lastDate: DateTime(2200),
                  );
                  if (date != null && context.mounted) {
                    set(() => values[k] = day(date));
                  }
                },
              );
            }
            if (k == 'mobile') {
              return _MobileField(
                initial: '$value',
                onChanged: (v) => values[k] = v,
              );
            }
            final secret = k.contains('password') || k == 'code';
            return TextFormField(
              key: ValueKey(k),
              initialValue: '$value',
              obscureText: secret && !shown.contains(k),
              enableSuggestions: !secret,
              autocorrect: false,
              keyboardType:
                  [
                    'units',
                    'threshold',
                    'quantity',
                    'interval_days',
                    'code',
                  ].contains(k)
                  ? TextInputType.number
                  : k == 'email'
                  ? TextInputType.emailAddress
                  : TextInputType.text,
              decoration: InputDecoration(
                labelText: name,
                prefixIcon: secret
                    ? const Icon(Icons.lock_outline_rounded)
                    : k == 'email'
                    ? const Icon(Icons.mail_outline)
                    : icons.containsKey(k)
                    ? Icon(icons[k])
                    : null,
                suffixIcon: k.contains('password')
                    ? IconButton(
                        tooltip: shown.contains(k)
                            ? 'Hide password'
                            : 'Show password',
                        icon: Icon(
                          shown.contains(k)
                              ? Icons.visibility_off_outlined
                              : Icons.visibility_outlined,
                        ),
                        onPressed: saving
                            ? null
                            : () => set(() {
                                if (!shown.add(k)) {
                                  shown.remove(k);
                                }
                              }),
                      )
                    : null,
                helperMaxLines: 3,
                helperText: k == 'current_password'
                    ? 'Required only when changing email or phone'
                    : null,
              ),
              onChanged: (v) => values[k] = secret ? v : v.trim(),
            );
          }

          return PopScope(
            canPop: !saving,
            child: Scaffold(
              appBar: AppBar(
                title: Text(title),
                backgroundColor: Theme.of(context).brightness == Brightness.dark
                    ? const Color(0xff091a1d)
                    : const Color(0xfff1f5f6),
              ),
              body: SafeArea(
                child: SingleChildScrollView(
                  padding: const EdgeInsets.all(18),
                  child: Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 560),
                      child: Container(
                        padding: const EdgeInsets.all(20),
                        decoration: BoxDecoration(
                          color: Theme.of(context).brightness == Brightness.dark
                              ? const Color(0xff112b30)
                              : Colors.white,
                          borderRadius: BorderRadius.circular(28),
                          boxShadow: const [
                            BoxShadow(
                              color: Color(0x140f3137),
                              blurRadius: 24,
                              offset: Offset(0, 10),
                            ),
                          ],
                        ),
                        child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          if (title == 'Sign in' ||
                              title == 'Create account') ...[
                            Center(
                              child: Image.asset(
                                'assets/brand.png',
                                width: 84,
                                height: 84,
                              ),
                            ),
                            const SizedBox(height: 16),
                            Text(
                              title == 'Sign in'
                                  ? 'Welcome back'
                                  : 'Create your profile',
                              textAlign: TextAlign.center,
                              style: Theme.of(context).textTheme.headlineSmall
                                  ?.copyWith(fontWeight: FontWeight.bold),
                            ),
                            const SizedBox(height: 6),
                            Text(
                              title == 'Sign in'
                                  ? 'Use your Medicine-Timing website account.'
                                  : 'Use the same account on your phone and the website.',
                              textAlign: TextAlign.center,
                              style: TextStyle(
                                color: Theme.of(context)
                                    .colorScheme
                                    .onSurfaceVariant,
                              ),
                            ),
                            const SizedBox(height: 26),
                          ],
                          if (photo) ...[
                            Text(
                              [
                                tr('Medicine details', 'మందు వివరాలు'),
                                tr('Reminder times', 'గుర్తు చేసే సమయాలు'),
                                tr('Stock & notes', 'నిల్వ మరియు సూచనలు'),
                              ][step],
                              style: Theme.of(context).textTheme.titleLarge,
                            ),
                            const SizedBox(height: 12),
                            Text(tr('* Required', '* తప్పనిసరి')),
                            LinearProgressIndicator(value: (step + 1) / (stockDetails ? 3 : 2)),
                            const SizedBox(height: 20),
                          ],
                          if (photo && step == 1 && title == 'Add medicine')
                            SwitchListTile(
                              title: Text(tr('Add stock and notes', 'నిల్వ మరియు సూచనలు చేర్చండి')),
                              value: stockDetails,
                              onChanged: saving ? null : (v) => set(() => stockDetails = v),
                            ),
                          for (final k in values.keys)
                            if (!photo || groups[step].contains(k))
                              if ((k != 'weekdays' ||
                                      values['recurrence'] == 'weekly') &&
                                  (k != 'interval_days' ||
                                      values['recurrence'] == 'custom'))
                                Padding(
                                  key: ValueKey(k),
                                  padding: const EdgeInsets.only(bottom: 16),
                                  child: field(k),
                                ),
                          if (values.containsKey('consent'))
                            Wrap(
                              children: [
                                for (final page in ['privacy', 'terms'])
                                  TextButton(
                                    onPressed: () => launchUrl(
                                      Uri.parse('$site/$page/'),
                                      mode: LaunchMode.externalApplication,
                                    ),
                                    child: Text(page),
                                  ),
                              ],
                            ),
                          if (photo && step == 0)
                            OutlinedButton.icon(
                              icon: const Icon(Icons.photo_outlined),
                              label: Text(
                                path == null
                                    ? 'Choose photo'
                                    : 'Replace selected photo',
                              ),
                              onPressed: () async {
                                final file = await ImagePicker().pickImage(
                                  source: ImageSource.gallery,
                                  maxWidth: 1000,
                                  maxHeight: 1000,
                                  imageQuality: 80,
                                );
                                if (file != null && context.mounted) {
                                  set(() => path = file.path);
                                }
                              },
                            ),
                          if (photo && path != null)
                            TextButton.icon(
                              onPressed: saving
                                  ? null
                                  : () => set(() {
                                      path = null;
                                      error = '';
                                    }),
                              icon: const Icon(Icons.close),
                              label: const Text('Remove selected photo'),
                            ),
                          if (error != '')
                            Text(
                              error,
                              style: TextStyle(
                                color: Theme.of(context).colorScheme.error,
                              ),
                            ),
                          FilledButton(
                            onPressed: saving ? null : submit,
                            child: Text(
                              saving
                                  ? 'Please wait…'
                                  : photo
                                  ? (step == 0 || (step == 1 && stockDetails) ? tr('Continue','కొనసాగించు') : tr('Save medicine','మందును సేవ్ చేయి'))
                                  : title,
                            ),
                          ),
                          if (photo)
                            TextButton(
                              onPressed: saving
                                  ? null
                                  : () {
                                      if (step > 0) {
                                        set(() => step--);
                                      } else {
                                        Navigator.pop(context);
                                      }
                                    },
                              child: Text(step > 0 ? 'Back' : 'Cancel'),
                            ),
                        ],
                      ),
                      ),
                    ),
                  ),
                ),
              ),
            ),
          );
        },
      ),
    ),
  );
  return done == true;
}

Future<bool> confirm(BuildContext context, String message) async =>
    await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text(message),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(c, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(c, true),
            child: const Text('Confirm'),
          ),
        ],
      ),
    ) ??
    false;

class _MobileField extends StatefulWidget {
  const _MobileField({required this.initial, required this.onChanged});
  final String initial;
  final ValueChanged<String> onChanged;
  @override
  State<_MobileField> createState() => _MobileFieldState();
}

class _MobileFieldState extends State<_MobileField> {
  late final controller = TextEditingController(text: widget.initial);
  final countries = CountryService().getAll();
  @override
  void dispose() {
    controller.dispose();
    super.dispose();
  }

  Future<void> pick() async {
    var query = '';
    final code = await showDialog<String>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, update) {
          final results = countries
              .where(
                (c) =>
                    c.name.toLowerCase().contains(query) ||
                    c.countryCode.toLowerCase() == query ||
                    ('+${c.phoneCode}').contains(query),
              )
              .toList();
          return Dialog(
            child: SizedBox(
              width: 420,
              height: 480,
              child: Column(
                children: [
                  Padding(
                    padding: const EdgeInsets.all(12),
                    child: TextField(
                      decoration: const InputDecoration(
                        labelText: 'Country or code',
                        prefixIcon: Icon(Icons.search),
                      ),
                      onChanged: (v) =>
                          update(() => query = v.trim().toLowerCase()),
                    ),
                  ),
                  Expanded(
                    child: results.isEmpty
                        ? const Center(child: Text('No country found'))
                        : ListView.builder(
                            itemCount: results.length,
                            itemBuilder: (_, i) {
                              final country = results[i];
                              return ListTile(
                                title: Text(country.name),
                                trailing: Text('+${country.phoneCode}'),
                                onTap: () =>
                                    Navigator.pop(ctx, country.phoneCode),
                              );
                            },
                          ),
                  ),
                  TextButton(
                    onPressed: () => Navigator.pop(ctx),
                    child: const Text('Cancel'),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
    if (code == null || !mounted) return;
    var number = controller.text.trim();
    if (number.startsWith('+')) {
      final codes =
          countries
              .map((c) => c.phoneCode)
              .where((v) => number.startsWith('+$v'))
              .toList()
            ..sort((a, b) => b.length.compareTo(a.length));
      if (codes.isNotEmpty) {
        number = number.substring(codes.first.length + 1).trim();
      }
    }
    controller.text = '+$code $number';
    controller.selection = TextSelection.collapsed(
      offset: controller.text.length,
    );
    widget.onChanged(controller.text.trim());
  }

  @override
  Widget build(BuildContext context) => TextFormField(
    controller: controller,
    keyboardType: TextInputType.phone,
    onChanged: (v) => widget.onChanged(v.trim()),
    decoration: InputDecoration(
      labelText: 'Mobile number',
      hintText: '+91 9876543210',
      prefixIcon: TextButton.icon(
        onPressed: pick,
        icon: const Icon(Icons.public),
        label: const Text('Code'),
      ),
    ),
  );
}
