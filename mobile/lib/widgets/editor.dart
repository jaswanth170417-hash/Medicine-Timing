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
  'times': 'Times (24-hour, comma separated)',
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
              if ((step == 0 ? groups.first : ['times']).any(
                (k) => values[k].toString().trim().isEmpty,
              )) {
                set(() => error = 'Complete the required fields.');
                return;
              }
              set(() {
                step++;
                error = '';
              });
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
            final name =
                labels[k] ??
                (k[0].toUpperCase() + k.substring(1).replaceAll('_', ' '));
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
                    : k == 'mobile'
                    ? const Icon(Icons.phone_outlined)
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
                    : k == 'times'
                    ? 'Example 08:00, 20:30 · ${s.profile["timezone"]}'
                    : null,
              ),
              onChanged: (v) => values[k] = secret ? v : v.trim(),
            );
          }

          return PopScope(
            canPop: !saving,
            child: Scaffold(
              appBar: AppBar(title: Text(title)),
              body: SafeArea(
                child: SingleChildScrollView(
                  padding: const EdgeInsets.all(20),
                  child: Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 560),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          if (photo) ...[
                            Text(
                              [
                                '1 of 3 · Medicine',
                                '2 of 3 · Schedule',
                                '3 of 3 · Stock & notes',
                              ][step],
                              style: Theme.of(context).textTheme.titleLarge,
                            ),
                            const SizedBox(height: 12),
                            LinearProgressIndicator(value: (step + 1) / 3),
                            const SizedBox(height: 20),
                          ],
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
                                  ? (step < 2 ? 'Continue' : 'Save medicine')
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
