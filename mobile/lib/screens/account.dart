import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:google_sign_in/google_sign_in.dart';

import '../state/session.dart';

import 'package:url_launcher/url_launcher.dart';

import '../services/api.dart';
import '../widgets/editor.dart';

Future<void> verify(BuildContext c, String kind) async {
  final s = c.read<Session>();
  final path = 'identity/$kind/';
  final login = !s.signed;
  final ok = login
      ? await edit(
          c,
          'Send SMS code',
          {'mobile': ''},
          (s, d, _) =>
              s.api.submit(path, d.cast<String, String>(), '/$path?check=1'),
        )
      : await s.run(() => s.api.submit(path, {}, '/$path?check=1'));
  if (ok && c.mounted) {
    final verified = await edit(c, 'Verify $kind', {'code': ''}, (
      s,
      d,
      _,
    ) async {
      if (!RegExp(r'^[0-9]{4,10}$').hasMatch(d['code'])) {
        throw 'Enter a valid code.';
      }
      await s.api.submit(
        path,
        d.cast<String, String>(),
        login ? '/dashboard/' : '/profile/',
      );
      if (login) await s.sync();
    });
    if (verified && c.mounted) {
      ScaffoldMessenger.of(c)
          .showSnackBar(const SnackBar(content: Text('Verified')));
    }
  }
}

class Welcome extends StatelessWidget {
  const Welcome({super.key});
  @override
  Widget build(BuildContext c) {
    final s = c.watch<Session>();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final register in [false, true])
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: FilledButton.icon(
              icon: Icon(register ? Icons.person_add_alt : Icons.login),
              style: register
                  ? FilledButton.styleFrom(
                      backgroundColor: Theme.of(c)
                          .colorScheme
                          .secondaryContainer,
                      foregroundColor: Theme.of(c)
                          .colorScheme
                          .onSecondaryContainer,
                    )
                  : null,
              onPressed: () => edit(
                c,
                register ? 'Create account' : 'Sign in',
                {
                  if (register) ...{'full_name': '', 'mobile': ''},
                  'email': '',
                  'password': '',
                  if (register) ...{
                    'confirm_password': '',
                    'consent': false,
                  } else
                    'remember': true,
                },
                (s, d, _) async {
                  {
                    if (d['email'].toString().trim().isEmpty ||
                        d['password'].toString().isEmpty) {
                      throw 'Enter your email and password.';
                    }
                    if (register && d['password'] != d['confirm_password']) {
                      throw 'Passwords must match.';
                    }
                    if (register && d['password'] != d['password'].toString().trim()) {
                      throw 'Remove spaces at the start or end of your new password.';
                    }
                    final payload = {...d}
                      ..remove('confirm_password')
                      ..remove('remember');
                    s.api.remember = register || d['remember'] == true;
                    await s.api.clear();
                    await s.api.init();
                    await s.api.post(
                      register ? 'auth/register/' : 'auth/login/',
                      payload,
                    );
                  }
                  try {
                    await s.sync();
                  } catch (_) {
                    if (!s.api.signed) rethrow;
                    throw register
                        ? 'Account created. Sync failed. Sign in with the same email and password.'
                        : 'Signed in, but sync failed. Check your connection and retry.';
                  }
                },
              ),
              label: Text(register ? 'Create account' : 'Sign in'),
            ),
          ),
        if ((s.api.options['google_id'] ?? '') != '')
          OutlinedButton(
            onPressed: () => s.run(() async {
              final google = GoogleSignIn.instance;
              await google.initialize(
                serverClientId: s.api.options['google_id'],
              );
              final account = await google.authenticate();
              await s.api.submit('identity/google/', {
                'credential': account.authentication.idToken ?? '',
              }, '/dashboard/');
              await s.sync();
            }),
            child: const Text('Sign in with Google'),
          ),
        if (s.api.options['sms_enabled'] == true)
          TextButton(
            onPressed: () => verify(c, 'mobile'),
            child: const Text('Use SMS code'),
          ),
        TextButton(
          onPressed: () async {
            final ok = await edit(c, 'Send reset link', {'email': ''}, (
              s,
              d,
              _,
            ) async {
              await s.api.init();
              await s.api.submit(
                'password/reset/',
                d.cast<String, String>(),
                '/password/reset/sent/',
              );
            });
            if (ok && c.mounted) {
              ScaffoldMessenger.of(c).showSnackBar(
                const SnackBar(
                  content: Text(
                    'If eligible, follow the link in your email to choose a new password.',
                  ),
                ),
              );
            }
          },
          child: const Text('Forgot password?'),
        ),
      ],
    );
  }
}

class Account extends StatelessWidget {
  const Account({super.key});
  @override
  Widget build(BuildContext c) {
    final s = c.watch<Session>();
    final p = s.profile;
    Widget item(IconData icon, String text, VoidCallback tap) => ListTile(
      leading: Container(
        width: 40,
        height: 40,
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(12),
          color: icon == Icons.delete_outline
              ? Theme.of(c).colorScheme.errorContainer
              : Theme.of(c).colorScheme.primaryContainer,
        ),
        child: Icon(
          icon,
          color: icon == Icons.delete_outline
              ? Theme.of(c).colorScheme.onErrorContainer
              : Theme.of(c).colorScheme.onPrimaryContainer,
        ),
      ),
      title: Text(text),
      onTap: tap,
      trailing: const Icon(Icons.chevron_right),
    );
    return Column(
      children: [
        ListTile(
          title: Text(p['full_name']),
          subtitle: Text("${p['email']}\n${p['timezone']}"),
          leading: const CircleAvatar(child: Icon(Icons.person_outline)),
        ),
        item(
          Icons.manage_accounts_outlined,
          'Edit profile & privacy',
          () => edit(
            c,
            'Save profile',
            {
              for (final k in [
                'full_name',
                'email',
                'mobile',
                'timezone',
                'private_alerts',
                'email_alerts',
                'theme',
              ])
                k: p[k],
              'current_password': '',
            },
            (s, d, _) async {
              if (d['current_password'] == '') d.remove('current_password');
              await s.api.call('profile/', method: 'PATCH', body: d);
              await s.sync();
            },
          ),
        ),
        SwitchListTile(
          title: const Text('Device reminders'),
          subtitle: Text(
            !s.enabled
                ? 'Enable notifications and allow Alarms & reminders when prompted.'
                : s.alerts.exact
                ? 'Exact scheduling allowed. Open regularly to refresh reminders.'
                : 'Alerts may be delayed. Check Alarms & reminders in Android settings.',
          ),
          value: s.enabled,
          onChanged: (v) => s.run(() async {
            await s.setReminders(v);
          }),
        ),
        if (s.enabled)
          item(Icons.alarm, 'Test reminder in 1 minute', () async {
            final ok = await s.run(s.alerts.testReminder);
            if (!ok || !c.mounted) return;
            ScaffoldMessenger.of(c).showSnackBar(
              SnackBar(
                content: Text(
                  s.alerts.exact
                      ? 'Test scheduled. Lock your phone and check in one minute.'
                      : 'Test scheduled. Android may delay it without alarm access.',
                ),
              ),
            );
          }),
        item(
          Icons.language,
          'Website sign-in',
          () => launchUrl(Uri.parse('$site/login/')),
        ),
        item(
          Icons.mark_email_read_outlined,
          'Verify email',
          () => verify(c, 'email'),
        ),
        if (s.api.options['sms_enabled'] == true)
          item(Icons.sms_outlined, 'Verify mobile', () => verify(c, 'mobile')),
        item(
          Icons.lock_outline,
          'Change password',
          () => edit(
            c,
            'Change password',
            {'old_password': '', 'new_password1': '', 'new_password2': ''},
            (s, d, _) => s.api.submit(
              'password/change/',
              d.cast<String, String>(),
              '/profile/',
            ),
          ),
        ),
        item(
          Icons.policy_outlined,
          'Privacy policy',
          () => launchUrl(Uri.parse('$site/privacy/')),
        ),
        item(
          Icons.help_outline,
          'Help & support',
          () => launchUrl(Uri.parse('$site/#contact')),
        ),
        item(
          Icons.logout,
          'Sign out',
          () => s.run(() async {
            try {
              await s.api.post('auth/logout/', {});
            } finally {
              await s.forget();
            }
          }),
        ),
        item(Icons.delete_outline, 'Delete account', () async {
          if (await confirm(
                c,
                'Permanently delete your website account and all records?',
              ) &&
              c.mounted) {
            await edit(c, 'Delete permanently', {'password': ''}, (
              s,
              d,
              _,
            ) async {
              await s.api.submit(
                'profile/delete/',
                d.cast<String, String>(),
                '/',
              );
              await s.forget();
            });
          }
        }),
      ],
    );
  }
}
